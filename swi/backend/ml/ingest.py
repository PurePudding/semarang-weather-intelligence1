"""TAHAP 1 - Ingestion.

Mengunduh data cuaca per jam dari Open-Meteo Historical Weather API untuk tiap
kecamatan dan menyimpannya apa adanya (data mentah) ke data/raw/<slug>.csv.
Tidak ada data sintetis. Jika unduhan gagal, kecamatan tersebut tidak punya
file dan training akan berhenti dengan pesan jelas.

Jalankan: python -m ml.ingest   (aman diulang; hanya mengunduh bagian yang belum ada)
"""
import logging
import sys
import time
from datetime import date, timedelta

import pandas as pd
import requests

from .config import ARCHIVE_DELAY_DAYS, HISTORY_START, HOURLY_VARS, RAW_DIR, TIMEZONE
from .kecamatan import KECAMATAN
from .progress import Progress

log = logging.getLogger("ingest")
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
# Jeda antar permintaan. Open-Meteo membatasi laju, dan permintaan 1 tahun x 7 variabel cukup "berat".
REQUEST_PAUSE = 5


def fetch_chunk(lat: float, lon: float, start: date, end: date, retries: int = 5) -> pd.DataFrame:
    params = {
        "latitude": lat, "longitude": lon,
        "start_date": start.isoformat(), "end_date": end.isoformat(),
        "hourly": ",".join(HOURLY_VARS), "timezone": TIMEZONE,
    }
    for attempt in range(retries):
        try:
            resp = requests.get(ARCHIVE_URL, params=params, timeout=120)
        except (requests.ConnectionError, requests.Timeout) as exc:
            wait = 30 * (attempt + 1)
            log.warning("Koneksi terputus (%s). Coba lagi dalam %ss (percobaan %d/%d)",
                        type(exc).__name__, wait, attempt + 1, retries)
            time.sleep(wait)
            continue
        if resp.status_code == 429:
            wait = 20 * (attempt + 1)
            log.warning("Rate limit Open-Meteo, menunggu %ss", wait)
            time.sleep(wait)
            continue
        resp.raise_for_status()
        data = resp.json()
        df = pd.DataFrame(data["hourly"])
        df["elevation"] = data.get("elevation")
        return df
    raise RuntimeError("Gagal setelah beberapa percobaan (batas laju Open-Meteo atau koneksi terputus). Jalankan ulang nanti.")


def year_chunks(start: date, end: date):
    cur = start
    while cur <= end:
        stop = min(date(cur.year, 12, 31), end)
        yield cur, stop
        cur = stop + timedelta(days=1)


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    end = date.today() - timedelta(days=ARCHIVE_DELAY_DAYS)
    first = date.fromisoformat(HISTORY_START)

    # Rencana kerja dihitung di awal supaya bisa menampilkan kemajuan dan perkiraan waktu selesai.
    jobs = []
    for k in KECAMATAN:
        path = RAW_DIR / f"{k.slug}.csv"
        existing = pd.read_csv(path) if path.exists() else None
        start = first
        if existing is not None and len(existing):
            start = pd.to_datetime(existing["time"]).max().date() + timedelta(days=1)
        chunks = list(year_chunks(start, end)) if start <= end else []
        jobs.append((k, path, existing, chunks))

    plan = [k.slug for k, _, _, chunks in jobs for _ in chunks]
    if not plan:
        log.info("Semua data sudah terbaru.")
        return 0
    prog = Progress(plan)
    log.info("Akan mengunduh %d potongan data. Perkiraan waktu muncul setelah potongan pertama selesai.", len(plan))

    failures = []
    for k, path, existing, chunks in jobs:
        if not chunks:
            log.info("%s: sudah terbaru", k.slug)
            continue
        parts = [existing] if existing is not None else []
        got = 0
        try:
            for s, e in chunks:
                parts.append(fetch_chunk(k.latitude, k.longitude, s, e))
                got += 1
                log.info("%s %s..%s | %s", k.slug, s, e, prog.step())
                time.sleep(REQUEST_PAUSE)
        except Exception as exc:  # noqa: BLE001
            log.error("%s: GAGAL (%s)", k.slug, exc)
            failures.append(k.slug)
            prog.skip(len(chunks) - got)
        if got == 0:
            continue
        df = pd.concat(parts, ignore_index=True).drop_duplicates("time").sort_values("time")
        df.to_csv(path, index=False)
        log.info("%s: %d baris tersimpan", k.slug, len(df))

    if failures:
        log.error("Gagal untuk: %s. Jalankan ulang untuk melanjutkan.", ", ".join(failures))
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
