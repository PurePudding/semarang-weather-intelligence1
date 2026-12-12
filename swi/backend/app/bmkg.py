"""TAHAP 7 - Pembanding BMKG Open Data (prakiraan cuaca per kelurahan/desa, kode adm4).

PENTING: ini membandingkan dua PRAKIRAAN, bukan observasi. Hasilnya menunjukkan seberapa sepakat
model kita dengan BMKG, BUKAN siapa yang lebih akurat. Menilai akurasi butuh perbandingan keduanya
dengan observasi di kemudian hari.

Skema diverifikasi dari contoh resmi BMKG (adm4 31.71.01.1001): data[0].cuaca = daftar hari, tiap hari
= daftar slot 3-jam berisi local_datetime, t (C), hu (%), weather_desc, tp, dll.
"""
import json
import logging
import re
import time

import pandas as pd
import requests

from ml.config import BACKEND_DIR
from ml.kecamatan import BY_SLUG

from .inference import safe_predict

log = logging.getLogger("bmkg")
BMKG_URL = "https://api.bmkg.go.id/publik/prakiraan-cuaca"
CONFIG_PATH = BACKEND_DIR / "bmkg_adm4.json"
ADM4_RE = re.compile(r"^\d{2}\.\d{2}\.\d{2}\.\d{4}$")
FULL_DAY_SLOTS = 8          # data 3-jaman -> 8 slot per hari penuh
CACHE_TTL_SECONDS = 1800
_cache: dict = {}


class BmkgNotConfigured(Exception):
    pass


class BmkgUnavailable(Exception):
    pass


def load_mapping() -> dict:
    if not CONFIG_PATH.exists():
        return {}
    try:
        raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except ValueError as exc:
        raise BmkgUnavailable(f"bmkg_adm4.json tidak valid: {exc}") from exc
    return {k: v for k, v in raw.items() if not k.startswith("_") and v}


def parse_payload(payload: dict):
    """Respons BMKG -> (meta lokasi, daftar ringkasan harian)."""
    try:
        block = payload["data"][0]
        slots = [slot for day in block["cuaca"] for slot in day]
        lokasi = {**payload.get("lokasi", {}), **block.get("lokasi", {})}
    except (KeyError, IndexError, TypeError, AttributeError) as exc:
        raise BmkgUnavailable("Struktur respons BMKG tidak dikenali.") from exc

    df = pd.DataFrame(slots)
    missing = {"local_datetime", "t", "hu", "weather_desc"} - set(df.columns)
    if df.empty or missing:
        raise BmkgUnavailable(f"Respons BMKG tidak lengkap (kolom hilang: {sorted(missing) or 'semua'}).")
    df["local_datetime"] = pd.to_datetime(df["local_datetime"], errors="coerce")
    df["t"] = pd.to_numeric(df["t"], errors="coerce")
    df["hu"] = pd.to_numeric(df["hu"], errors="coerce")
    df = df.dropna(subset=["local_datetime", "t", "hu"])
    if df.empty:
        raise BmkgUnavailable("Respons BMKG tidak berisi data yang bisa dibaca.")
    df["date"] = df["local_datetime"].dt.strftime("%Y-%m-%d")
    df["rain"] = df["weather_desc"].fillna("").str.lower().str.contains("hujan|petir")

    daily = []
    for date, g in df.groupby("date"):
        daily.append({
            "date": date, "n_slots": int(len(g)), "partial": bool(len(g) < FULL_DAY_SLOTS),
            "temp_mean": float(g["t"].mean()), "rh_mean": float(g["hu"].mean()),
            "rain_any": bool(g["rain"].any()),
            "descriptions": sorted(set(g["weather_desc"].dropna())),
        })
    meta = {k: lokasi.get(k) for k in ("adm4", "desa", "kecamatan", "kotkab", "provinsi")}
    meta["analysis_date"] = str(df["analysis_date"].iloc[0]) if "analysis_date" in df else None
    return meta, daily


def fetch(adm4: str) -> dict:
    try:
        resp = requests.get(BMKG_URL, params={"adm4": adm4}, timeout=20)
        resp.raise_for_status()
        return resp.json()
    except (requests.RequestException, ValueError) as exc:
        raise BmkgUnavailable(f"Gagal mengambil data BMKG: {exc}") from exc


def get_bmkg(slug: str):
    adm4 = load_mapping().get(slug)
    if not adm4:
        raise BmkgNotConfigured(f"Kode adm4 untuk {BY_SLUG[slug].name} belum diisi di backend/bmkg_adm4.json.")
    if not ADM4_RE.match(adm4):
        raise BmkgNotConfigured(f"Format kode adm4 '{adm4}' tidak valid (harus NN.NN.NN.NNNN).")
    hit = _cache.get(adm4)
    if hit and time.time() - hit[0] < CACHE_TTL_SECONDS:
        meta, daily = hit[1]
    else:
        meta, daily = parse_payload(fetch(adm4))
        _cache[adm4] = (time.time(), (meta, daily))

    warning = None
    if "semarang" not in str(meta.get("kotkab", "")).lower():
        warning = f"Kode {adm4} berada di {meta.get('kotkab')}, bukan Kota Semarang. Periksa bmkg_adm4.json."
    elif str(meta.get("kecamatan", "")).strip().lower() != BY_SLUG[slug].name.lower():
        warning = f"Kode {adm4} berada di Kecamatan {meta.get('kecamatan')}, bukan {BY_SLUG[slug].name}."
    return meta, daily, warning


def build_comparison(forecasts: list, daily: list) -> list:
    """Sandingkan prakiraan model (per tanggal target) dengan ringkasan harian BMKG."""
    by_date = {d["date"]: d for d in daily}
    if not forecasts:
        return [{"horizon": None, "date": d["date"], "ours": None, "bmkg": d} for d in daily]
    rows = []
    for f in forecasts:
        b = by_date.get(f["target_date"])
        row = {"horizon": f["horizon"], "date": f["target_date"],
               "ours": {k: f[k] for k in ("category", "rain_probability", "temperature_c", "humidity_pct")},
               "bmkg": None}
        if b:
            full = not b["partial"]  # hari sebagian tidak dibandingkan: rata-rata slot tidak setara 24 jam
            row["bmkg"] = {**b,
                           "temp_diff": f["temperature_c"] - b["temp_mean"] if full else None,
                           "rh_diff": f["humidity_pct"] - b["rh_mean"] if full else None,
                           "rain_agree": ((f["rain_probability"] >= 0.5) == b["rain_any"]) if full else None}
        rows.append(row)
    return rows


def compare_with_bmkg(slug: str) -> dict:
    try:
        meta, daily, warning = get_bmkg(slug)
    except BmkgNotConfigured as exc:
        return {"status": "bmkg_not_configured", "slug": slug, "message": str(exc)}
    except BmkgUnavailable as exc:
        return {"status": "bmkg_unavailable", "slug": slug, "message": str(exc)}
    ours = safe_predict(slug)
    forecasts = ours["forecasts"] if ours["status"] == "ok" else []
    return {"status": "ok", "slug": slug, "bmkg": meta, "location_warning": warning,
            "rows": build_comparison(forecasts, daily),
            "ours_status": ours["status"], "ours_message": ours.get("message")}
