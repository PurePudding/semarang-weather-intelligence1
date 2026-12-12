"""TAHAP 3 - Inference.

Mengambil data terbaru (Open-Meteo Forecast API, parameter past_days = hari-hari
yang sudah lewat), membangun fitur dengan fungsi yang SAMA seperti training, lalu
memanggil model tersimpan. Model TIDAK dilatih ulang di sini.

Prediksi untuk H+1..H+3 dihitung dari hari lengkap terakhir (H+1 = hari lengkap terakhir + 1). Jika data tidak lengkap/terbaru
atau model belum dilatih, hasilnya status "data_unavailable"/"model_not_ready",
BUKAN angka tebakan.
"""
import json
import logging
import time

import joblib
import pandas as pd
import requests

from ml.config import ARTIFACT_DIR, CLASS_NAMES, HOURLY_VARS, TASKS, TIMEZONE
from ml.kecamatan import BY_SLUG
from ml.preprocessing import add_features, hourly_to_daily

log = logging.getLogger("inference")
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
CACHE_TTL_SECONDS = 1800
PAST_DAYS = 21

_bundle = None
_daily_cache: dict = {}


class ModelNotReady(Exception):
    pass


class DataUnavailable(Exception):
    pass


def get_bundle():
    global _bundle
    if _bundle is None:
        meta_path = ARTIFACT_DIR / "metadata.json"
        if not meta_path.exists():
            raise ModelNotReady("Model belum dilatih. Jalankan: python -m ml.ingest lalu python -m ml.train")
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        horizons = meta.get("horizons")
        if not horizons:
            raise ModelNotReady("Model dibuat dengan versi lama (tanpa multi-hari). Latih ulang: python -m ml.train")
        try:
            models = {(t, h): joblib.load(ARTIFACT_DIR / f"{t}_h{h}.joblib") for t in TASKS for h in horizons}
        except FileNotFoundError as exc:
            raise ModelNotReady(f"File model hilang: {exc}") from exc
        _bundle = {"meta": meta, "models": models}
    return _bundle


def get_model_info() -> dict:
    return get_bundle()["meta"]


def _today() -> pd.Timestamp:
    return pd.Timestamp.now(tz=TIMEZONE).tz_localize(None).normalize()


def get_recent_daily(slug: str) -> pd.DataFrame:
    hit = _daily_cache.get(slug)
    if hit and time.time() - hit[0] < CACHE_TTL_SECONDS:
        return hit[1]
    k = BY_SLUG[slug]
    params = {"latitude": k.latitude, "longitude": k.longitude, "hourly": ",".join(HOURLY_VARS),
              "past_days": PAST_DAYS, "forecast_days": 1, "timezone": TIMEZONE}
    try:
        resp = requests.get(FORECAST_URL, params=params, timeout=30)
        resp.raise_for_status()
        hourly = pd.DataFrame(resp.json()["hourly"])
    except (requests.RequestException, KeyError, ValueError) as exc:
        raise DataUnavailable(f"Gagal mengambil data dari Open-Meteo: {exc}") from exc
    hourly["time"] = pd.to_datetime(hourly["time"])
    hourly = hourly[hourly["time"] < _today()]  # buang hari ini (belum lengkap / berisi prakiraan)
    daily = hourly_to_daily(hourly)
    if daily.empty:
        raise DataUnavailable("Tidak ada hari lengkap pada data yang diterima.")
    _daily_cache[slug] = (time.time(), daily)
    return daily


def predict_one(slug: str) -> dict:
    bundle = get_bundle()
    meta, models = bundle["meta"], bundle["models"]
    daily = get_recent_daily(slug)
    last_day = daily.index.max()
    if last_day != _today() - pd.Timedelta(days=1):
        raise DataUnavailable(f"Data hari kemarin belum tersedia (data terakhir: {last_day.date()}).")

    row = add_features(daily).loc[[last_day]].copy()
    static = meta["static"].get(slug)
    if static is None:
        raise ModelNotReady(f"Kecamatan {BY_SLUG[slug].name} tidak ada pada data latih model. Latih ulang: python -m ml.train")
    for key, val in static.items():
        row[key] = val
    X = row.reindex(columns=meta["feature_columns"])
    if X.isna().any().any():
        raise DataUnavailable("Riwayat 14 hari terakhir tidak lengkap sehingga fitur tidak bisa dihitung.")

    forecasts = []
    for h in meta["horizons"]:
        cat_model = models[("category", h)]
        proba = cat_model.predict_proba(X)[0]
        classes = [int(c) for c in cat_model.classes_]
        rain_model = models[("rain", h)]
        rain_p = float(rain_model.predict_proba(X)[0][list(rain_model.classes_).index(1)])
        rh = float(models[("humidity", h)].predict(X)[0])
        forecasts.append({
            "horizon": h,
            "target_date": str((last_day + pd.Timedelta(days=h)).date()),
            "category": CLASS_NAMES[classes[int(proba.argmax())]],
            "category_probabilities": {CLASS_NAMES[c]: float(p) for c, p in zip(classes, proba)},
            "rain_probability": rain_p,
            "temperature_c": float(models[("temp", h)].predict(X)[0]),
            "humidity_pct": min(100.0, max(0.0, rh)),
        })

    first = forecasts[0]  # kolom tingkat-atas = H+1 (kompatibel dengan klien lama)
    return {
        "status": "ok",
        "slug": slug,
        "kecamatan": BY_SLUG[slug].name,
        "last_observed_date": str(last_day.date()),
        **{k: first[k] for k in ("target_date", "category", "category_probabilities",
                                 "rain_probability", "temperature_c", "humidity_pct")},
        "forecasts": forecasts,
        "model_version": meta["model_version"],
        "data_source": "Open-Meteo",
    }


def safe_predict(slug: str) -> dict:
    base = {"slug": slug, "kecamatan": BY_SLUG[slug].name}
    try:
        return predict_one(slug)
    except ModelNotReady as exc:
        return {**base, "status": "model_not_ready", "message": str(exc)}
    except DataUnavailable as exc:
        return {**base, "status": "data_unavailable", "message": str(exc)}


def recent_observations(slug: str, days: int = 14) -> dict:
    try:
        daily = get_recent_daily(slug)
    except DataUnavailable as exc:
        return {"status": "data_unavailable", "slug": slug, "message": str(exc)}
    tail = daily.tail(days).reset_index()
    tail["date"] = tail["date"].dt.strftime("%Y-%m-%d")
    return {"status": "ok", "slug": slug, "source": "Open-Meteo",
            "observations": tail.round(2).to_dict("records")}
