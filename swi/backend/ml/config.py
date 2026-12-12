"""Konstanta bersama untuk ingestion, preprocessing, training, dan inference."""
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
RAW_DIR = BACKEND_DIR / "data" / "raw"
ARTIFACT_DIR = BACKEND_DIR / "artifacts"

HISTORY_START = "2015-01-01"
ARCHIVE_DELAY_DAYS = 6          # Open-Meteo archive tertinggal beberapa hari
TIMEZONE = "Asia/Jakarta"

HOURLY_VARS = [
    "temperature_2m", "relative_humidity_2m", "dew_point_2m", "precipitation",
    "pressure_msl", "cloud_cover", "wind_speed_10m",
]

# Hari dianggap hujan jika curah hujan harian >= 1 mm.
RAIN_THRESHOLD_MM = 1.0
# Kategori dari curah hujan harian (mm): [-inf,1) [1,20) [20,50) [50,inf)
# Ambang mengacu pada pola klasifikasi intensitas hujan harian BMKG, disederhanakan.
CATEGORY_BINS = [float("-inf"), 1.0, 20.0, 50.0, float("inf")]
CLASS_NAMES = ["Cerah/Berawan", "Hujan Ringan", "Hujan Sedang", "Hujan Lebat"]

HORIZONS = (1, 2, 3)  # prediksi H+1..H+3 hari dari hari lengkap terakhir

TASKS = {
    "category": {"target": "y_category", "type": "multiclass"},
    "rain": {"target": "y_rain", "type": "binary"},
    "temp": {"target": "y_temp", "type": "regression"},
    "humidity": {"target": "y_rh", "type": "regression"},
}


def target_col(task: str, horizon: int) -> str:
    return f"{TASKS[task]['target']}_h{horizon}"
