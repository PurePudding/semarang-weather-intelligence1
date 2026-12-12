"""Perkiraan JAM hujan: kapan hujan mulai dan kapan berhenti (resolusi per jam, 48 jam ke depan).

SUMBER: prakiraan per jam Open-Meteo (model cuaca numerik/NWP), BUKAN model ML harian kita. Keduanya bisa tidak sejalan
(misalnya ML bilang peluang hujan tinggi tetapi jam hujan tidak terdeteksi). Ketepatan jam hujan terbatas, terutama
untuk hujan lokal sore hari; anggap sebagai perkiraan kasar (+/- beberapa jam), bukan jadwal.

Konvensi Open-Meteo: nilai curah hujan pada jam T = total satu jam SEBELUM T. Karena itu awal episode = jam basah pertama - 1 jam.
Episode = jam berurutan dengan curah hujan >= WET_HOUR_MM; jeda kering <= MAX_GAP_HOURS jam digabung.
"""
import logging
import time

import pandas as pd
import requests

from ml.config import TIMEZONE
from ml.kecamatan import BY_SLUG

log = logging.getLogger("rain_timing")
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
CACHE_TTL_SECONDS = 900
WET_HOUR_MM = 0.2
MAX_GAP_HOURS = 1
HORIZON_HOURS = 48
CAVEAT = ("Jam hujan berasal dari model cuaca numerik Open-Meteo, bukan model ML harian kami, dan ketepatan jamnya terbatas "
          "(anggap perkiraan kasar beberapa jam). Keduanya bisa tidak sejalan.")
_cache: dict = {}


class RainTimingUnavailable(Exception):
    pass


def fetch_hourly(slug: str) -> pd.DataFrame:
    hit = _cache.get(slug)
    if hit and time.time() - hit[0] < CACHE_TTL_SECONDS:
        return hit[1]
    k = BY_SLUG[slug]
    params = {"latitude": k.latitude, "longitude": k.longitude, "hourly": "precipitation,precipitation_probability",
              "past_days": 1, "forecast_days": 3, "timezone": TIMEZONE}
    try:
        resp = requests.get(FORECAST_URL, params=params, timeout=20)
        resp.raise_for_status()
        h = resp.json()["hourly"]
        n = len(h["time"])
        df = pd.DataFrame({
            "time": pd.to_datetime(h["time"]),
            "precip": pd.to_numeric(pd.Series(h["precipitation"]), errors="coerce"),
            "prob": pd.to_numeric(pd.Series(h.get("precipitation_probability") or [None] * n), errors="coerce"),
        })
    except (requests.RequestException, KeyError, ValueError, TypeError) as exc:
        raise RainTimingUnavailable(f"Gagal mengambil prakiraan per jam Open-Meteo: {exc}") from exc
    if df.empty or df["precip"].isna().all():
        raise RainTimingUnavailable("Prakiraan per jam tidak berisi data curah hujan.")
    _cache[slug] = (time.time(), df)
    return df


def _intensity(peak_mm: float) -> str:
    # acuan umum laju hujan per jam (bukan klasifikasi BMKG)
    return "ringan" if peak_mm < 2.5 else "sedang" if peak_mm < 7.6 else "lebat"


def _iso(ts: pd.Timestamp) -> str:
    return ts.tz_localize(TIMEZONE).isoformat()


def find_episodes(df: pd.DataFrame, now: pd.Timestamp) -> list[dict]:
    """now = waktu lokal WIB tanpa zona (naive)."""
    df = df.reset_index(drop=True)
    wet_idx = list(df.index[df["precip"].fillna(0) >= WET_HOUR_MM])
    groups: list[list[int]] = []
    for i in wet_idx:
        if groups and i - groups[-1][-1] <= MAX_GAP_HOURS + 1:
            groups[-1].append(i)
        else:
            groups.append([i])
    out = []
    for g in groups:
        seg = df.loc[g[0]:g[-1]]
        start, end = df.loc[g[0], "time"] - pd.Timedelta(hours=1), df.loc[g[-1], "time"]
        if end <= now or start > now + pd.Timedelta(hours=HORIZON_HOURS):
            continue
        peak = float(seg["precip"].max())
        prob = seg["prob"].max()
        ongoing = start <= now
        ep = {"start": _iso(start), "end": _iso(end), "state": "sedang" if ongoing else "akan_datang",
              "duration_hours": int(round((end - start) / pd.Timedelta(hours=1))),
              "total_mm": round(float(seg["precip"].sum()), 1), "peak_mm_per_hour": round(peak, 1),
              "intensity": _intensity(peak), "max_probability": None if pd.isna(prob) else int(prob)}
        if ongoing:
            ep["minutes_to_end"] = int((end - now) / pd.Timedelta(minutes=1))
        else:
            ep["minutes_to_start"] = int((start - now) / pd.Timedelta(minutes=1))
        out.append((start, ep))
    return [e for _, e in sorted(out, key=lambda x: x[0])]


def _label(ts_iso: str, now: pd.Timestamp) -> str:
    ts = pd.Timestamp(ts_iso).tz_convert(TIMEZONE).tz_localize(None)
    day = (ts.normalize() - now.normalize()).days
    prefix = {0: "hari ini", 1: "besok"}.get(day, f"{ts:%d/%m}")
    return f"{prefix} pukul {ts:%H:%M}"


def summarize(episodes: list[dict], now: pd.Timestamp) -> str:
    cur = next((e for e in episodes if e["state"] == "sedang"), None)
    if cur:
        return f"Menurut prakiraan Open-Meteo, saat ini hujan dan diperkirakan berhenti sekitar {_label(cur['end'], now)}."
    if episodes:
        e = episodes[0]
        return (f"Hujan berikutnya diperkirakan mulai sekitar {_label(e['start'], now)} "
                f"dan berhenti sekitar {_label(e['end'], now)}.")
    return f"Tidak ada hujan signifikan diperkirakan dalam {HORIZON_HOURS} jam ke depan menurut Open-Meteo."


def rain_timing_for(slug: str) -> dict:
    try:
        df = fetch_hourly(slug)
    except RainTimingUnavailable as exc:
        return {"status": "rain_timing_unavailable", "slug": slug, "message": str(exc)}
    now = pd.Timestamp.now(tz=TIMEZONE).tz_localize(None)
    episodes = find_episodes(df, now)
    nxt = df[(df["time"] > now) & (df["time"] <= now + pd.Timedelta(hours=24))]
    return {
        "status": "ok", "slug": slug, "kecamatan": BY_SLUG[slug].name,
        "generated_at": _iso(now), "source": "Open-Meteo (prakiraan per jam)",
        "summary": summarize(episodes, now), "episodes": episodes, "caveat": CAVEAT,
        "hourly": [{"time": _iso(r.time), "precip_mm": round(float(r.precip or 0), 2),
                    "probability": None if pd.isna(r.prob) else int(r.prob)} for r in nxt.itertuples()],
    }


if __name__ == "__main__":  # pemeriksaan manual: python -m app.rain_timing
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    for s in ("tembalang", "semarang-utara"):
        r = rain_timing_for(s)
        print(s, "->", r.get("summary") or r.get("message"))
        for e in r.get("episodes", []):
            print("   ", e["start"], "s.d.", e["end"], e["intensity"], f"{e['total_mm']} mm", "prob", e["max_probability"])
