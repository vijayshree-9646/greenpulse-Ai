import os
from pathlib import Path


PROJECT_NAME = "GreenPulse AI"
API_VERSION = "0.3.0"
BASE_DIR = Path(__file__).resolve().parents[1]
RAW_DATA_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DATA_DIR = BASE_DIR / "data" / "processed"

# The provider URL can be overridden (for example to an unreachable host) to
# demonstrate offline behaviour without touching code.
OPEN_METEO_URL = os.getenv("GREENPULSE_OPEN_METEO_URL", "https://air-quality-api.open-meteo.com/v1/air-quality")
THAPAR_LATITUDE = 30.356
THAPAR_LONGITUDE = 76.367
THAPAR_TIMEZONE = "Asia/Kolkata"
THAPAR_UTC_OFFSET_MINUTES = 330
DEFAULT_OPEN_METEO_START_DATE = "2026-05-18"
DEFAULT_OPEN_METEO_END_DATE = "2026-05-30"
OPEN_METEO_CACHE_TTL_MINUTES = 10
OPEN_METEO_CONNECT_TIMEOUT_SECONDS = 5
OPEN_METEO_READ_TIMEOUT_SECONDS = 12
OPEN_METEO_MAX_RANGE_DAYS = 31
AIR_QUALITY_LABEL = "Modelled air-quality estimates near TIET campus, not readings from campus sensors."
# The 24-hour mean shown on the Air Quality page uses the latest 24 complete hourly records.
PM_AVERAGING_RECORDS = 24


# Local development origins only. Override with a comma-separated list when
# serving the frontend from another local port.
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "GREENPULSE_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
    ).split(",")
    if origin.strip()
]

# Host names the API answers to (any port). The API is bound to 127.0.0.1 for the capstone demonstration; a request
# naming another host (for example a DNS-rebinding page) is refused. This is not authentication: see app/security.py.
ALLOWED_HOSTS = {
    host.strip().lower().strip("[]")
    for host in os.getenv("GREENPULSE_ALLOWED_HOSTS", "localhost,127.0.0.1,::1").split(",")
    if host.strip()
}

# --- AI Copilot (Gemini). Secrets live only in backend/.env or the process environment. ---
ENV_FILE = BASE_DIR / ".env"
AI_DEFAULT_MODEL = "gemini-3.5-flash-lite"
# Optional second model (GEMINI_FALLBACK_MODEL), tried once when the primary is rate-limited,
# out of quota, unavailable or overloaded. Empty means no fallback.
AI_DEFAULT_FALLBACK_MODEL = ""
AI_DEFAULT_MAX_TOOL_CALLS = 4
AI_TOOL_CALL_CEILING = 4
AI_DEFAULT_MAX_HISTORY_MESSAGES = 12
AI_HISTORY_CEILING = 20
AI_DEFAULT_TIMEOUT_SECONDS = 30
AI_TIMEOUT_RANGE_SECONDS = (5, 120)
AI_MAX_MESSAGE_CHARS = 2000
AI_MAX_HISTORY_MESSAGE_CHARS = 4000
AI_MAX_REQUEST_BYTES = 64_000
AI_MAX_ANSWER_CHARS = 8000
# Per-client throttling for the unauthenticated local API.
AI_RATE_LIMIT_REQUESTS = 12
AI_RATE_LIMIT_WINDOW_SECONDS = 60
AI_MAX_CONCURRENT_PER_CLIENT = 2
AI_MAX_CONCURRENT_TOTAL = 6
AI_STATUS_VERIFY_TTL_SECONDS = 120

REQUIRED_FILES = {
    "summary": "thapar_campus_summary.csv",
    "zone_ndvi": "thapar_zone_ndvi_green_cover.csv",
    "land_cover": "thapar_zone_land_cover.csv",
    "historical_ndvi": "thapar_historical_zone_ndvi_2018_2025.csv",
}

OPTIONAL_FILES = {
    "landsat_history": "thapar_landsat_historical_zone_ndvi_2014_2025.csv",
    "openaq": "openaq_location_5544_measurments.csv",
    "cell_current": "thapar_50m_master_current_2025.csv",
    "cell_history": "thapar_50m_historical_ndvi_2018_2025.csv",
}

OPTIONAL_FILE_ALIASES = {
    "openaq": ["openaq_location_5544_measurements.csv"],
}

PROCESSED_OPEN_METEO_FILE = PROCESSED_DATA_DIR / "open_meteo_recent_hourly.csv"
PROCESSED_OPEN_METEO_CACHE_FILE = PROCESSED_DATA_DIR / "open_meteo_last_good.json"
PROCESSED_DASHBOARD_FILE = PROCESSED_DATA_DIR / "dashboard_summary.json"

DASHBOARD_NOTES = [
    "NDVI, land-cover and land surface temperature data were generated from Google Earth Engine.",
    "Priority comes from the AHP-weighted decision engine: 403 scored 50 m cells (fragments under 1,000 m² are excluded), zones ranked by the area-weighted mean of their cells.",
    "Planting plans are decision support for ground review; expected cooling is an association from satellite data.",
    "Open-Meteo PM2.5 / PM10 values are modelled regional estimates near the campus coordinates, not campus sensor readings. They do not affect priority.",
    "ESP32 sensing, drone validation and plant species recommendation are future-scope modules.",
]
