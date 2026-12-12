"""TAHAP 2a - Preprocessing & feature engineering.

Modul ini dipakai OLEH training DAN inference agar fitur identik (menghindari
training-serving skew).

Desain anti-leakage:
- Satu baris = satu hari t. Fitur hanya memakai data hari <= t.
- Target = kondisi hari t+1 (shift(-1)). Tidak ada fitur yang memakai hari > t.
- Rolling/lag dihitung per kecamatan pada deret harian yang kontinu (asfreq("D")).
- Tidak ada scaler/imputer yang di-fit pada seluruh data (model pohon, tanpa scaling).
- Split data berdasarkan waktu, bukan acak (lihat time_split).
"""
import numpy as np
import pandas as pd

from .config import CATEGORY_BINS, HOURLY_VARS, RAIN_THRESHOLD_MM

DAILY_BASE = [
    "temp_mean", "temp_min", "temp_max", "rh_mean", "precip_sum",
    "pressure_mean", "cloud_mean", "wind_mean", "dew_mean",
]


def hourly_to_daily(hourly: pd.DataFrame) -> pd.DataFrame:
    """Agregasi per jam -> harian. Hanya hari lengkap (24 jam, tanpa nilai kosong) yang dipakai."""
    df = hourly.dropna(subset=HOURLY_VARS).copy()
    df["time"] = pd.to_datetime(df["time"])
    df["date"] = df["time"].dt.normalize()
    daily = df.groupby("date").agg(
        temp_mean=("temperature_2m", "mean"),
        temp_min=("temperature_2m", "min"),
        temp_max=("temperature_2m", "max"),
        rh_mean=("relative_humidity_2m", "mean"),
        precip_sum=("precipitation", "sum"),
        pressure_mean=("pressure_msl", "mean"),
        cloud_mean=("cloud_cover", "mean"),
        wind_mean=("wind_speed_10m", "mean"),
        dew_mean=("dew_point_2m", "mean"),
        n_hours=("time", "count"),
    )
    daily = daily[daily["n_hours"] == 24].drop(columns="n_hours")
    daily.index.name = "date"
    return daily


def add_features(daily: pd.DataFrame) -> pd.DataFrame:
    """Fitur untuk memprediksi hari berikutnya dari data harian satu kecamatan."""
    d = daily.asfreq("D")  # hari hilang -> NaN, sehingga lag/rolling tidak salah geser
    f = d[DAILY_BASE].copy()

    for lag in (1, 2, 3, 7):
        for c in ("precip_sum", "temp_mean", "rh_mean", "pressure_mean"):
            f[f"{c}_lag{lag}"] = d[c].shift(lag)

    for w in (3, 7, 14):
        f[f"precip_sum_roll{w}"] = d["precip_sum"].rolling(w, min_periods=w).sum()
        f[f"temp_mean_roll{w}"] = d["temp_mean"].rolling(w, min_periods=w).mean()
        f[f"rh_mean_roll{w}"] = d["rh_mean"].rolling(w, min_periods=w).mean()

    wet = (d["precip_sum"] >= RAIN_THRESHOLD_MM).astype(float).where(d["precip_sum"].notna())
    f["wet_days_7"] = wet.rolling(7, min_periods=7).sum()
    f["pressure_delta_1"] = d["pressure_mean"] - d["pressure_mean"].shift(1)

    # Musiman dari tanggal hari t (kalender diketahui sebelumnya, bukan leakage);
    # model per-horizon mempelajari offset harinya sendiri.
    f["doy_sin"] = np.sin(2 * np.pi * f.index.dayofyear / 365.25)
    f["doy_cos"] = np.cos(2 * np.pi * f.index.dayofyear / 365.25)
    f["month"] = f.index.month
    return f


def add_targets(daily: pd.DataFrame, feats: pd.DataFrame, horizons=(1,)) -> pd.DataFrame:
    """Target tiap horizon h = kondisi hari t+h (kolom y_*_h{h})."""
    base = daily.asfreq("D")
    out = feats.copy()
    for h in horizons:
        nxt = base.shift(-h)
        p = nxt["precip_sum"]
        out[f"y_temp_h{h}"] = nxt["temp_mean"]
        out[f"y_rh_h{h}"] = nxt["rh_mean"]
        out[f"y_rain_h{h}"] = (p >= RAIN_THRESHOLD_MM).astype(float).where(p.notna())
        out[f"y_category_h{h}"] = pd.cut(p, bins=CATEGORY_BINS, labels=False, right=False)
    return out


def build_dataset(raw_by_slug: dict, static: dict, horizons=(1,)) -> pd.DataFrame:
    parts = []
    for slug, hourly in raw_by_slug.items():
        daily = hourly_to_daily(hourly)
        f = add_targets(daily, add_features(daily), horizons)
        f["latitude"] = static[slug]["latitude"]
        f["longitude"] = static[slug]["longitude"]
        f["elevation"] = static[slug]["elevation"]
        f["kecamatan"] = slug
        parts.append(f.reset_index())
    df = pd.concat(parts, ignore_index=True).dropna()
    for c in df.columns:
        if c.startswith(("y_rain_h", "y_category_h")):
            df[c] = df[c].astype(int)
    return df.sort_values(["date", "kecamatan"]).reset_index(drop=True)


def time_split(df: pd.DataFrame, train_frac=0.70, val_frac=0.15, gap_days=1):
    """Split kronologis: train < val < test. Batas yang sama untuk semua kecamatan.

    gap_days menyisakan jeda agar hari target baris train terakhir tidak jatuh di
    periode val/test. Untuk multi-hari, isi dengan horizon terbesar (purging).
    """
    dates = np.sort(df["date"].unique())
    n = len(dates)
    train_end = pd.Timestamp(dates[int(n * train_frac) - 1])
    val_end = pd.Timestamp(dates[int(n * (train_frac + val_frac)) - 1])
    gap = pd.Timedelta(days=gap_days)
    train = df[df["date"] <= train_end]
    val = df[(df["date"] > train_end + gap) & (df["date"] <= val_end)]
    test = df[df["date"] > val_end + gap]
    info = {
        "train": [str(train["date"].min().date()), str(train_end.date()), int(len(train))],
        "val": [str(val["date"].min().date()), str(val_end.date()), int(len(val))],
        "test": [str(test["date"].min().date()), str(test["date"].max().date()), int(len(test))],
        "format": "[tanggal_awal, tanggal_akhir, jumlah_baris]",
        "gap_days": gap_days,
    }
    return train, val, test, info
