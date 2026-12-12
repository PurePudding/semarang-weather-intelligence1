"""TAHAP 5a - Kalibrasi probabilitas hujan.

Probabilitas mentah model pohon sering terlalu yakin atau kurang yakin. Di sini dipasang
kalibrasi Platt (sigmoid pada logit probabilitas) dengan aturan anti-leakage:
  - kalibrator dilatih pada paruh PERTAMA data validasi (kronologis),
  - dipakai hanya jika Brier score DAN ECE sama-sama membaik pada paruh KEDUA validasi,
  - data uji (test) hanya untuk pelaporan, tidak ikut menentukan keputusan.
"""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss

EPS = 1e-6


def _logit(p):
    p = np.clip(p, EPS, 1 - EPS)
    return np.log(p / (1 - p)).reshape(-1, 1)


class PlattCalibrated:
    """Pembungkus model biner: predict_proba terkalibrasi. Kompatibel dengan inference.py."""
    classes_ = np.array([0, 1])

    def __init__(self, base, lr):
        self.base, self.lr = base, lr

    def predict_proba(self, X):
        q = self.lr.predict_proba(_logit(self.base.predict_proba(X)[:, 1]))[:, 1]
        return np.column_stack([1 - q, q])

    def predict(self, X):
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)


def reliability(y, p, bins=10):
    """Tabel reliabilitas + ECE (expected calibration error)."""
    y, p = np.asarray(y), np.asarray(p)
    idx = np.minimum((p * bins).astype(int), bins - 1)
    rows, ece = [], 0.0
    for b in range(bins):
        m = idx == b
        if not m.any():
            continue
        rows.append({"bin": f"{b / bins:.1f}-{(b + 1) / bins:.1f}", "n": int(m.sum()),
                     "mean_pred": float(p[m].mean()), "observed": float(y[m].mean())})
        ece += m.mean() * abs(p[m].mean() - y[m].mean())
    return rows, float(ece)


def _scores(y, p):
    return {"brier": float(brier_score_loss(y, p)), "ece": reliability(y, p)[1]}


def calibrate_rain(base, val: pd.DataFrame, test: pd.DataFrame, feats, target):
    dates = np.sort(val["date"].unique())
    mid = pd.Timestamp(dates[len(dates) // 2])
    fit = val[val["date"] <= mid]
    chk = val[val["date"] > mid + pd.Timedelta(days=1)]

    raw = lambda df: base.predict_proba(df[feats])[:, 1]  # noqa: E731
    lr = LogisticRegression(C=1e6, max_iter=1000).fit(_logit(raw(fit)), fit[target])
    cal = PlattCalibrated(base, lr)
    cal_p = lambda df: cal.predict_proba(df[feats])[:, 1]  # noqa: E731

    check = {"raw": _scores(chk[target], raw(chk)), "calibrated": _scores(chk[target], cal_p(chk))}
    use_cal = (check["calibrated"]["brier"] < check["raw"]["brier"]
               and check["calibrated"]["ece"] < check["raw"]["ece"])
    final = cal if use_cal else base

    test_raw, test_cal = raw(test), cal_p(test)
    report = {
        "method": "platt_sigmoid",
        "fit_period": [str(fit["date"].min().date()), str(mid.date())],
        "check_period": [str(chk["date"].min().date()), str(chk["date"].max().date())],
        "check": check,
        "test": {"raw": _scores(test[target], test_raw), "calibrated": _scores(test[target], test_cal)},
        "deployed": "calibrated" if use_cal else "raw",
        "reliability_test_deployed": reliability(test[target], test_cal if use_cal else test_raw)[0],
        "note": "Baris antar-kecamatan sangat mirip (grid data sama), sehingga ukuran sampel efektif lebih kecil dari jumlah baris.",
    }
    return final, report
