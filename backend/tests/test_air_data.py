"""Tests for the Part B air-quality data layer (no network)."""

import numpy as np
import pandas as pd
import pytest

from ml import air_data as ad


def test_geometry_helpers():
    # Patiala -> Ludhiana is roughly 90 km to the west-north-west.
    d = ad.haversine_km(30.34, 76.39, 30.90, 75.85)
    assert 75 < d < 90
    assert ad.bearing_deg(30.0, 76.0, 31.0, 76.0) == pytest.approx(0, abs=0.5)      # north
    assert ad.bearing_deg(30.0, 76.0, 30.0, 75.0) == pytest.approx(270, abs=0.5)    # west
    assert ad.angle_diff(350, 10) == pytest.approx(20)


def test_daily_weather_vector_mean_wind():
    hours = pd.date_range("2024-11-01", periods=24, freq="h")
    hourly = {
        "time": hours.strftime("%Y-%m-%dT%H:%M"),
        "temperature_2m": np.linspace(10, 25, 24), "relative_humidity_2m": [60] * 24,
        "wind_speed_10m": [10] * 24,
        "wind_direction_10m": [350] * 12 + [10] * 12,   # all from the north
        "precipitation": [0.1] * 24, "boundary_layer_height": [200] * 12 + [800] * 12,
    }
    day = ad.daily_weather_from_hourly(hourly).iloc[0]
    assert ad.angle_diff(day.wind_from_deg, 0) < 1  # from the north, not averaged to 180
    assert day.precip_mm == pytest.approx(2.4)
    assert day.temp_range_c == pytest.approx(15)
    assert day.blh_night_m < day.blh_mean_m


def test_parse_openaq_payloads():
    locs = {"results": [{"id": 1, "name": "Model Town, Patiala - PPCB", "locality": "Patiala",
                         "coordinates": {"latitude": 30.35, "longitude": 76.37}, "isMonitor": True,
                         "provider": {"name": "CPCB"}, "owner": {"name": "PPCB"},
                         "datetimeFirst": {"utc": "2019-01-01"}, "datetimeLast": {"utc": "2026-11-30"},
                         "sensors": [{"id": 11, "parameter": {"id": 2, "name": "pm25"}},
                                     {"id": 12, "parameter": {"id": 1, "name": "pm10"}}]}]}
    rows = ad.parse_locations(locs)
    assert len(rows) == 1 and rows[0]["sensor_id"] == 11 and rows[0]["lat"] == 30.35
    days = {"results": [{"value": 182.5, "period": {"datetimeFrom": {"local": "2024-11-05T00:00:00+05:30"}},
                         "coverage": {"percentComplete": 95.8}}]}
    assert ad.parse_days(days) == [{"date": "2024-11-05", "pm25": 182.5, "coverage_pct": 95.8}]


def test_fire_features_rings_upwind_and_lag():
    stations = pd.DataFrame({"location_id": [1], "lat": [30.35], "lon": [76.37], "name": ["Patiala"]})
    fires = pd.DataFrame({
        "date": ["2022-01-02"] * 3,
        # ~30 km north-west, ~150 km west, ~40 km south-east
        "lat": [30.55, 30.35, 30.10], "lon": [76.15, 74.80, 76.65], "T21": [320] * 3, "confidence": [80, 80, 80],
    })
    weather = pd.DataFrame({"location_id": [1, 1], "date": ["2022-01-02", "2022-01-03"], "wind_from_deg": [300.0, 300.0]})
    feats = ad.fire_features(fires, stations, weather).set_index("date")
    day = feats.loc["2022-01-02"]
    assert day.fires_50km == 2 and day.fires_100km == 2 and day.fires_200km == 3
    assert day.fires_upwind_200km == 2           # NW and W fires, not the SE one
    assert feats.loc["2022-01-03"].fires_200km_prev == 3
    # A day before the export starts is unknown, not "no fires".
    assert np.isnan(feats.loc["2022-01-01"].fires_200km)
    assert np.isnan(feats.loc["2022-01-04"].fires_200km)
    # With the export's stated coverage, a covered day without detections is a genuine zero.
    covered = ad.fire_features(fires, stations, weather, coverage=("2022-01-01", "2022-01-03")).set_index("date")
    assert covered.loc["2022-01-01"].fires_200km == 0 and covered.loc["2022-01-03"].fires_200km == 0
    assert np.isnan(covered.loc["2022-01-04"].fires_200km)


def test_build_dataset_filters_coverage_and_adds_calendar():
    stations = pd.DataFrame({"sensor_id": [11], "location_id": [1], "name": ["P"], "lat": [30.35], "lon": [76.37]})
    pm = pd.DataFrame({"sensor_id": [11, 11, 11], "date": ["2024-10-30", "2024-10-31", "2024-11-01"],
                       "pm25": [100.0, 150.0, 210.0], "coverage_pct": [90, 40, 100], "station": ["P"] * 3})
    weather = pd.DataFrame({"location_id": [1] * 3, "date": ["2024-10-30", "2024-10-31", "2024-11-01"], "wind_from_deg": [300.0] * 3})
    fires = pd.DataFrame({"location_id": [1] * 3, "date": ["2024-10-30", "2024-10-31", "2024-11-01"], "fires_200km": [5, 9, 20]})
    df = ad.build_dataset(pm, stations, weather, fires)
    assert list(df["date"]) == ["2024-10-30", "2024-11-01"]   # 40 % coverage day dropped
    assert df["diwali_window"].tolist() == [1, 1]
    assert pd.isna(df.iloc[1]["pm25_prev"])   # yesterday (31 Oct) was dropped, so no lag across the gap


def test_build_dataset_prefers_cpcb_for_its_monitors_and_flags_lockdown():
    stations = pd.DataFrame({"sensor_id": [11, 22], "location_id": [1, 2], "name": ["P", "Q"],
                             "lat": [30.35, 30.9], "lon": [76.37, 75.8]})
    pm = pd.DataFrame({"sensor_id": [11, 22], "date": ["2020-04-01", "2020-04-01"], "pm25": [99.0, 50.0],
                       "coverage_pct": [100, 100], "station": ["P", "Q"]})
    cpcb = pd.DataFrame({"location_id": [1, 1, 1], "date": ["2017-12-31", "2020-04-01", "2020-06-15"],
                         "pm25": [80.0, 40.0, 30.0], "coverage_pct": [100.0] * 3})
    days = ["2020-04-01", "2020-06-15"]
    weather = pd.DataFrame({"location_id": [1, 1, 2, 2], "date": days * 2, "wind_from_deg": [300.0] * 4})
    fires = pd.DataFrame({"location_id": [1, 1, 2, 2], "date": days * 2, "fires_200km": [0] * 4})
    df = ad.build_dataset(pm, stations, weather, fires, cpcb=cpcb).set_index(["location_id", "date"])
    assert df.loc[(1, "2020-04-01"), "pm25"] == 40.0 and df.loc[(1, "2020-04-01"), "pm_source"] == "cpcb"
    assert df.loc[(2, "2020-04-01"), "pm_source"] == "openaq"     # other monitors keep OpenAQ
    assert (1, "2017-12-31") not in df.index                     # outside the study period
    assert df.loc[(1, "2020-04-01"), "covid_lockdown"] == 1 and df.loc[(1, "2020-06-15"), "covid_lockdown"] == 0
