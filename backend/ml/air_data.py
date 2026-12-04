"""Part B (air quality) - data layer.

Builds one table, one row per station per day, for the PM2.5 drivers model:

  * daily PM2.5 at reference monitoring stations: CPCB CAAQMS hourly files (Data Repository,
    2017-2026) for Patiala, Ludhiana, Khanna and Mandi Gobindgarh, and the OpenAQ v3 API for the
    other monitors (OpenAQ has almost no Indian data from Nov 2022 to Feb 2025)
  * daily weather from ERA5 via the Open-Meteo historical API (incl. boundary-layer height)
  * active-fire counts around each station from NASA FIRMS (gee/04_firms_fires_punjab.js):
    within 50 / 100 / 200 km, same day and previous day, and "upwind" fires using the
    day's wind direction

Usage (from backend/):
    set OPENAQ_API_KEY=...            (or put OPENAQ_API_KEY=... in backend/.env)
    python -m ml.air_data stations    # find PM2.5 monitors in the study box
    python -m ml.air_data pm25        # daily PM2.5 from OpenAQ (other monitors)
    python -m ml.air_data weather     # ERA5 daily weather per station (no key needed)
    python -m ml.air_data cams        # CAMS PM2.5 per station (available from Aug 2022)
    python -m ml.air_data features    # needs data/raw/air/gp_firms_fires_*.csv and cpcb/*daily-qc*.csv
    python -m ml.air_data all
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import config

AIR_DIR = config.RAW_DIR / "air"
OPENAQ_URL = "https://api.openaq.org/v3"
OPEN_METEO_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"
# Indian Punjab, Chandigarh and nearby Haryana (lon_min, lat_min, lon_max, lat_max).
STATION_BBOX = (73.8, 29.4, 77.4, 32.6)
START, END = "2018-01-01", "2026-12-31"
CAMS_START = "2022-08-01"        # first date the Open-Meteo CAMS archive covers
PM25_PARAMETER_ID = 2
CPCB_DIR = AIR_DIR / "cpcb"      # combined CAAQMS files (see cpcb/*summary*.json)
MIN_DAY_COVERAGE = 75.0          # % of hours present for a usable daily mean
RINGS_KM = (50, 100, 200)
UPWIND_HALF_ANGLE = 45.0         # degrees either side of the wind's origin
MIN_FIRE_CONFIDENCE = 30
# Diwali (fireworks spike), +/- 1 day is flagged.
DIWALI = ["2018-11-07", "2019-10-27", "2020-11-14", "2021-11-04", "2022-10-24", "2023-11-12",
          "2024-10-31", "2025-10-20", "2026-11-08"]
# National COVID-19 lockdown (phases 1-4): traffic and industry largely stopped.
COVID_LOCKDOWN = ("2020-03-25", "2020-05-31")
ERA5_LAG_DAYS = 6                # the ERA5 archive trails real time by about 5 days


def _weather_end() -> str:
    from datetime import date, timedelta

    return min(END, (date.today() - timedelta(days=ERA5_LAG_DAYS)).isoformat())


# ---------------------------------------------------------------- helpers
def _api_key() -> str:
    key = os.getenv("OPENAQ_API_KEY")
    env = config.BACKEND_DIR / ".env"
    if not key and env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("OPENAQ_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        raise SystemExit("OPENAQ_API_KEY is not set (environment variable or backend/.env).")
    return key


def _get(url: str, params: dict | None = None, headers: dict | None = None, retries: int = 5) -> dict:
    import requests

    for attempt in range(retries):
        response = requests.get(url, params=params, headers=headers, timeout=60)
        if response.status_code == 429 or response.status_code >= 500:
            time.sleep(min(60, 2 ** attempt * 2))
            continue
        if response.status_code == 401:
            raise SystemExit("OpenAQ rejected the API key (401).")
        response.raise_for_status()
        return response.json()
    raise RuntimeError(f"Gave up after {retries} attempts: {url}")


def haversine_km(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def bearing_deg(lat1, lon1, lat2, lon2):
    """Initial bearing from point 1 to point 2, degrees clockwise from north."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    x = np.sin(lon2 - lon1) * np.cos(lat2)
    y = np.cos(lat1) * np.sin(lat2) - np.sin(lat1) * np.cos(lat2) * np.cos(lon2 - lon1)
    return (np.degrees(np.arctan2(x, y)) + 360) % 360


def angle_diff(a, b):
    return np.abs((np.asarray(a) - np.asarray(b) + 180) % 360 - 180)


# ---------------------------------------------------------------- OpenAQ
def parse_locations(payload: dict) -> list[dict]:
    rows = []
    for loc in payload.get("results", []):
        coords = loc.get("coordinates") or {}
        for sensor in loc.get("sensors", []):
            parameter = sensor.get("parameter") or {}
            if parameter.get("id") != PM25_PARAMETER_ID and parameter.get("name") != "pm25":
                continue
            rows.append({
                "location_id": loc.get("id"), "name": loc.get("name"),
                "locality": loc.get("locality"),
                "lat": coords.get("latitude"), "lon": coords.get("longitude"),
                "sensor_id": sensor.get("id"),
                "is_monitor": loc.get("isMonitor"),
                "provider": (loc.get("provider") or {}).get("name"),
                "owner": (loc.get("owner") or {}).get("name"),
                "first_utc": ((loc.get("datetimeFirst") or {}) or {}).get("utc"),
                "last_utc": ((loc.get("datetimeLast") or {}) or {}).get("utc"),
            })
    return rows


def find_stations(key: str) -> pd.DataFrame:
    headers = {"X-API-Key": key}
    rows, page = [], 1
    while True:
        payload = _get(f"{OPENAQ_URL}/locations", {
            "bbox": ",".join(str(v) for v in STATION_BBOX), "parameters_id": PM25_PARAMETER_ID,
            "limit": 1000, "page": page}, headers)
        batch = parse_locations(payload)
        rows.extend(batch)
        if len(payload.get("results", [])) < 1000:
            break
        page += 1
    frame = pd.DataFrame(rows).drop_duplicates("sensor_id")
    if frame.empty:
        return frame
    # Reference monitors only (no low-cost sensors), active during the study period.
    frame = frame[frame["is_monitor"].fillna(False).astype(bool)]
    frame = frame[frame["last_utc"].fillna("") >= START]
    return frame.sort_values("name").reset_index(drop=True)


def parse_days(payload: dict) -> list[dict]:
    rows = []
    for item in payload.get("results", []):
        period = item.get("period") or {}
        start = ((period.get("datetimeFrom") or {}).get("local") or (period.get("datetimeFrom") or {}).get("utc") or "")
        coverage = (item.get("coverage") or {}).get("percentComplete")
        rows.append({"date": start[:10], "pm25": item.get("value"), "coverage_pct": coverage})
    return rows


def download_pm25(key: str, stations: pd.DataFrame, partial_path: Path | None = None) -> pd.DataFrame:
    """Daily PM2.5 per sensor. With `partial_path`, each sensor is appended as it finishes and
    sensors already present are skipped, so an interrupted download resumes where it stopped."""
    headers = {"X-API-Key": key}
    frames = []
    done: set[int] = set()
    if partial_path is not None and partial_path.exists():
        previous = pd.read_csv(partial_path)
        frames.append(previous)
        done = set(previous["sensor_id"].astype(int))
    for _, st in stations.iterrows():
        if int(st.sensor_id) in done:
            continue
        rows, page = [], 1
        while True:
            payload = _get(f"{OPENAQ_URL}/sensors/{int(st.sensor_id)}/days", {
                "date_from": START, "date_to": END, "datetime_from": START, "datetime_to": f"{END}T23:59:59Z",
                "limit": 1000, "page": page}, headers)
            batch = parse_days(payload)
            rows.extend(batch)
            if len(payload.get("results", [])) < 1000:
                break
            page += 1
            time.sleep(1.1)  # stay under the free-tier rate limit
        df = pd.DataFrame(rows, columns=["date", "pm25", "coverage_pct"])
        df["sensor_id"], df["station"] = int(st.sensor_id), st["name"]
        frames.append(df)
        if partial_path is not None:
            df.to_csv(partial_path, mode="a", header=not partial_path.exists(), index=False)
        print(f"  {st['name']} (sensor {int(st.sensor_id)}): {len(df)} days")
        time.sleep(1.1)
    out = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if not out.empty:
        out = out[(out["date"] >= START) & (out["date"] <= END)]
        out = out.drop_duplicates(["sensor_id", "date"])
    return out


# ---------------------------------------------------------------- weather (ERA5 via Open-Meteo)
def daily_weather_from_hourly(hourly: dict) -> pd.DataFrame:
    h = pd.DataFrame(hourly)
    h["time"] = pd.to_datetime(h["time"])
    h["date"] = h["time"].dt.strftime("%Y-%m-%d")
    rad = np.radians(h["wind_direction_10m"])
    # Vector mean of the direction the wind comes FROM (meteorological convention).
    h["u"] = -h["wind_speed_10m"] * np.sin(rad)
    h["v"] = -h["wind_speed_10m"] * np.cos(rad)
    night = h["time"].dt.hour.isin([0, 1, 2, 3, 4, 5, 21, 22, 23])
    g = h.groupby("date")
    daily = pd.DataFrame({
        "temp_c": g["temperature_2m"].mean(),
        "temp_range_c": g["temperature_2m"].max() - g["temperature_2m"].min(),
        "rh_pct": g["relative_humidity_2m"].mean(),
        "wind_kmh": g["wind_speed_10m"].mean(),
        "precip_mm": g["precipitation"].sum(),
        "blh_mean_m": g["boundary_layer_height"].mean(),
        "blh_night_m": h[night].groupby("date")["boundary_layer_height"].mean(),
    })
    # Open-Meteo's ERA5 boundary-layer height has a gap (Jan-Jun 2024 at Patiala); keep NaN and
    # let the models handle it (gradient boosting treats missing values natively).
    daily["blh_missing"] = daily["blh_mean_m"].isna().astype(int)
    u, v = g["u"].mean(), g["v"].mean()
    daily["wind_from_deg"] = (np.degrees(np.arctan2(-u, -v)) + 360) % 360
    daily["wind_vector_kmh"] = np.sqrt(u ** 2 + v ** 2)
    return daily.reset_index()


def download_weather(stations: pd.DataFrame) -> pd.DataFrame:
    frames = []
    for _, st in stations.drop_duplicates("location_id").iterrows():
        payload = _get(OPEN_METEO_ARCHIVE, {
            "latitude": st.lat, "longitude": st.lon, "start_date": START, "end_date": _weather_end(),
            "hourly": "temperature_2m,relative_humidity_2m,wind_speed_10m,wind_direction_10m,precipitation,boundary_layer_height",
            "models": "era5", "timezone": "Asia/Kolkata"})  # one consistent reanalysis (incl. boundary layer)
        daily = daily_weather_from_hourly(payload["hourly"])
        daily["location_id"] = st.location_id
        frames.append(daily)
        print(f"  {st['name']}: {len(daily)} days of weather")
        time.sleep(2.0)  # long multi-year requests count as many calls on the free tier
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------- CAMS (global model) baseline
OPEN_METEO_AIR = "https://air-quality-api.open-meteo.com/v1/air-quality"


def download_cams(stations: pd.DataFrame) -> pd.DataFrame:
    """Daily mean PM2.5 from the CAMS global atmospheric model (via Open-Meteo) at each station:
    the 'physics model' baseline our station models are compared with."""
    frames = []
    for _, st in stations.drop_duplicates("location_id").iterrows():
        payload = _get(OPEN_METEO_AIR, {"latitude": st.lat, "longitude": st.lon, "start_date": CAMS_START,
                                         "end_date": _weather_end(), "hourly": "pm2_5", "timezone": "Asia/Kolkata"})
        h = pd.DataFrame(payload["hourly"])
        h["date"] = h["time"].str[:10]
        daily = h.groupby("date")["pm2_5"].agg(["mean", "count"]).reset_index()
        daily = daily[daily["count"] >= 18].rename(columns={"mean": "pm25_cams"})[["date", "pm25_cams"]]
        daily["location_id"] = st.location_id
        frames.append(daily)
        print(f"  {st['name']}: {len(daily)} days of CAMS PM2.5")
        time.sleep(0.5)
    return pd.concat(frames, ignore_index=True)


# ---------------------------------------------------------------- fire features
def fire_features(fires: pd.DataFrame, stations: pd.DataFrame, weather: pd.DataFrame,
                  coverage: tuple[str, str] | None = None) -> pd.DataFrame:
    """Daily fire counts per station: rings (same day and day before) and upwind sector.

    ``coverage`` is the first and last day the fire export covers (default: its first and last detection).
    Outside it the counts are unknown (NaN), never zero; inside it a day without detections counts as zero.
    """
    fires = fires[fires["confidence"] >= MIN_FIRE_CONFIDENCE].copy()
    fires["date"] = fires["date"].astype(str).str[:10]
    if coverage is None:
        coverage = (fires["date"].min(), fires["date"].max()) if len(fires) else (None, None)
    first, last = coverage
    by_day = {d: g for d, g in fires.groupby("date")}
    wind = weather.set_index(["location_id", "date"])["wind_from_deg"].to_dict()
    days = pd.date_range(START, END).strftime("%Y-%m-%d")
    rows = []
    for _, st in stations.drop_duplicates("location_id").iterrows():
        prev = None
        for day in days:
            g = by_day.get(day)
            rec = {"location_id": st.location_id, "date": day}
            if first is None or day < first or day > last:   # the export does not cover this day
                for r in RINGS_KM:
                    rec[f"fires_{r}km"] = np.nan
                rec["fires_upwind_200km"] = np.nan
                rec["fires_upwind_weighted"] = np.nan
            elif g is None or g.empty:
                for r in RINGS_KM:
                    rec[f"fires_{r}km"] = 0
                rec["fires_upwind_200km"] = 0
                rec["fires_upwind_weighted"] = 0.0
            else:
                d = haversine_km(st.lat, st.lon, g["lat"].to_numpy(), g["lon"].to_numpy())
                for r in RINGS_KM:
                    rec[f"fires_{r}km"] = int((d <= r).sum())
                w = wind.get((st.location_id, day))
                if w is None or (isinstance(w, float) and math.isnan(w)):
                    rec["fires_upwind_200km"], rec["fires_upwind_weighted"] = np.nan, np.nan
                else:
                    b = bearing_deg(st.lat, st.lon, g["lat"].to_numpy(), g["lon"].to_numpy())
                    up = (angle_diff(b, w) <= UPWIND_HALF_ANGLE) & (d <= 200)
                    rec["fires_upwind_200km"] = int(up.sum())
                    rec["fires_upwind_weighted"] = float((1.0 / (1.0 + d[up] / 50.0)).sum())
            for r in RINGS_KM:
                rec[f"fires_{r}km_prev"] = prev[f"fires_{r}km"] if prev else np.nan
            rec["fires_upwind_prev"] = prev["fires_upwind_200km"] if prev else np.nan
            rows.append(rec)
            prev = rec
    return pd.DataFrame(rows)


def load_cpcb(path: Path | None = None) -> pd.DataFrame:
    """Daily PM2.5 from the combined, quality-checked CPCB CAAQMS file (one row per station-day).
    The file already applies the QC rules (<= 0 / >= 999 and stuck-sensor runs removed, day kept
    with >= 18 valid hours, i.e. the same 75 % rule used for OpenAQ)."""
    if path is None:
        files = sorted(CPCB_DIR.glob("*cpcb-daily-qc-*.csv"))
        if not files:
            return pd.DataFrame(columns=["location_id", "date", "pm25", "coverage_pct"])
        path = files[-1]
    c = pd.read_csv(path)
    c = c.dropna(subset=["pm25"])
    c["coverage_pct"] = (c["pm25_hours"] / 24 * 100).round(1)
    return c[["location_id", "date", "pm25", "coverage_pct"]].copy()


def build_dataset(pm: pd.DataFrame, stations: pd.DataFrame, weather: pd.DataFrame, fires_feat: pd.DataFrame,
                  cpcb: pd.DataFrame | None = None) -> pd.DataFrame:
    pm = pm.merge(stations[["sensor_id", "location_id", "name", "lat", "lon"]], on="sensor_id", how="left")
    pm = pm[pm["coverage_pct"].fillna(100) >= MIN_DAY_COVERAGE]
    pm = pm[(pm["pm25"] > 0) & (pm["pm25"] < 1000)]  # drop impossible values
    # Several OpenAQ sensors can belong to one monitor (instrument changes): one value per monitor-day.
    pm = (pm.groupby(["location_id", "date"], as_index=False)
            .agg(pm25=("pm25", "mean"), coverage_pct=("coverage_pct", "max"), station=("name", "first"),
                 lat=("lat", "first"), lon=("lon", "first")))
    pm["pm_source"] = "openaq"
    if cpcb is not None and len(cpcb):
        # The CPCB files are the primary record for their monitors (complete 2018-2026); OpenAQ
        # serves the same CPCB feed, so those monitors' OpenAQ rows are replaced, not mixed.
        meta = stations.drop_duplicates("location_id").set_index("location_id")
        c = cpcb[cpcb["location_id"].isin(meta.index) & (cpcb["date"] >= START) & (cpcb["date"] <= END)].copy()
        c["station"] = c["location_id"].map(meta["name"])
        c["lat"], c["lon"] = c["location_id"].map(meta["lat"]), c["location_id"].map(meta["lon"])
        c["pm_source"] = "cpcb"
        pm = pd.concat([pm[~pm["location_id"].isin(c["location_id"].unique())], c], ignore_index=True)
    df = pm.merge(weather, on=["location_id", "date"], how="left").merge(fires_feat, on=["location_id", "date"], how="left")
    dt = pd.to_datetime(df["date"])
    doy = dt.dt.dayofyear
    df["doy_sin"], df["doy_cos"] = np.sin(2 * np.pi * doy / 365.25), np.cos(2 * np.pi * doy / 365.25)
    df["month"], df["year"], df["weekend"] = dt.dt.month, dt.dt.year, (dt.dt.dayofweek >= 5).astype(int)
    diwali = pd.to_datetime(DIWALI)
    df["diwali_window"] = dt.apply(lambda d: int(any(abs((d - x).days) <= 1 for x in diwali)))
    df["covid_lockdown"] = dt.between(*pd.to_datetime(COVID_LOCKDOWN)).astype(int)
    df = df.sort_values(["location_id", "date"])
    prev_date = pd.to_datetime(df.groupby("location_id")["date"].shift(1))
    df["pm25_prev"] = df.groupby("location_id")["pm25"].shift(1).where((dt.loc[df.index] - prev_date).dt.days == 1)
    return df.reset_index(drop=True)


# ---------------------------------------------------------------- CLI
def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m ml.air_data")
    parser.add_argument("step", choices=["stations", "pm25", "weather", "cams", "features", "all"])
    args = parser.parse_args(argv)
    AIR_DIR.mkdir(parents=True, exist_ok=True)
    st_path, pm_path, w_path = AIR_DIR / "stations.csv", AIR_DIR / "pm25_daily.csv", AIR_DIR / "weather_daily.csv"

    if args.step in ("stations", "all"):
        stations = find_stations(_api_key())
        stations.to_csv(st_path, index=False)
        print(f"{len(stations)} PM2.5 reference monitors -> {st_path}")
        print(stations[["name", "locality", "lat", "lon", "owner", "first_utc", "last_utc"]].to_string(index=False))
    stations = pd.read_csv(st_path) if st_path.exists() else None

    if args.step in ("pm25", "all"):
        pm = download_pm25(_api_key(), stations, partial_path=AIR_DIR / "pm25_daily.partial.csv")
        pm.to_csv(pm_path, index=False)
        print(f"{len(pm)} station-days -> {pm_path}")
    if args.step in ("weather", "all"):
        weather = download_weather(stations)
        weather.to_csv(w_path, index=False)
        print(f"{len(weather)} station-days of weather -> {w_path}")
    if args.step in ("cams", "all"):
        cams = download_cams(stations)
        cams.to_csv(AIR_DIR / "cams_daily.csv", index=False)
        print(f"{len(cams)} station-days of CAMS PM2.5 -> {AIR_DIR / 'cams_daily.csv'}")
    if args.step in ("features", "all"):
        # Newest export wins: highest end year, then earliest start (gp_firms_fires_<start>_<end>.csv[.gz]).
        def _span(p: Path) -> tuple[int, int]:
            import re

            m = re.search(r"gp_firms_fires_(\d{4})_(\d{4})", p.name)
            return (int(m.group(2)), -int(m.group(1))) if m else (0, 0)

        fire_files = sorted(list(AIR_DIR.glob("gp_firms_fires_*.csv")) + list(AIR_DIR.glob("gp_firms_fires_*.csv.gz")),
                            key=_span)
        if not fire_files:
            raise SystemExit(f"Fire export not found in {AIR_DIR} (run gee/04_firms_fires_punjab.js).")
        fires = pd.read_csv(fire_files[-1])
        print(f"fires: {fire_files[-1].name} ({len(fires)} detections)")
        weather = pd.read_csv(w_path)
        feats = fire_features(fires, stations, weather)
        cpcb = load_cpcb()
        data = build_dataset(pd.read_csv(pm_path), stations, weather, feats, cpcb=cpcb)
        cams_path = AIR_DIR / "cams_daily.csv"
        if cams_path.exists():
            data = data.merge(pd.read_csv(cams_path), on=["location_id", "date"], how="left")
        feats.to_csv(AIR_DIR / "fire_features_daily.csv", index=False)  # all days, for the forecast
        out = AIR_DIR / "air_dataset.csv"
        data.to_csv(out, index=False)
        summary = {"rows": int(len(data)), "stations": int(data["location_id"].nunique()),
                   "date_range": [data["date"].min(), data["date"].max()],
                   "pm25_median": float(data["pm25"].median()),
                   "rows_by_source": {k: int(v) for k, v in data["pm_source"].value_counts().items()},
                   "fire_file": fire_files[-1].name,
                   "fires_total_in_region": int(len(fires))}
        (AIR_DIR / "air_dataset_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
