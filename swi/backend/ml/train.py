"""TAHAP 2b - Training & evaluasi.

Empat tugas, masing-masing dibandingkan antara Random Forest (baseline) dan XGBoost:
  category : kategori cuaca besok (multi-kelas)       -> macro-F1 untuk seleksi
  rain     : peluang hujan besok (biner + probabilitas) -> Brier score untuk seleksi
  temp     : suhu rata-rata besok                      -> MAE untuk seleksi
  humidity : kelembapan rata-rata besok                -> MAE untuk seleksi

Aturan: model dipilih memakai data VALIDASI; angka TEST hanya dilaporkan, tidak
dipakai memilih. Model dibandingkan juga dengan baseline naif (persistence).

Tiap tugas dilatih terpisah untuk setiap horizon H+1..H+3 (config.HORIZONS): 4 tugas x 3 horizon x 2 model.
Pelatihan data asli bisa memakan waktu belasan menit.

Jalankan: python -m ml.train
"""
import json
import logging
import time
from datetime import date, datetime, timedelta

import joblib
import pandas as pd
import sklearn
import xgboost
from sklearn.ensemble import (RandomForestClassifier, RandomForestRegressor)
from sklearn.metrics import (accuracy_score, brier_score_loss, classification_report,
                             confusion_matrix, f1_score, mean_absolute_error,
                             mean_squared_error, precision_score, recall_score,
                             roc_auc_score)
from sklearn.utils.class_weight import compute_sample_weight
from xgboost import XGBClassifier, XGBRegressor

from .calibration import calibrate_rain
from .config import (ARCHIVE_DELAY_DAYS, ARTIFACT_DIR, CATEGORY_BINS, CLASS_NAMES, HISTORY_START, HORIZONS,
                     RAIN_THRESHOLD_MM, RAW_DIR, TASKS, target_col)
from .kecamatan import KECAMATAN
from .preprocessing import build_dataset, time_split
from .progress import Progress

SEED = 42
SELECT = {  # metrik seleksi pada validasi: (nama, makin besar makin baik?)
    "category": ("f1_macro", True),
    "rain": ("brier", False),
    "temp": ("mae", False),
    "humidity": ("mae", False),
}
log = logging.getLogger("train")


def load_raw():
    raw, static = {}, {}
    for k in KECAMATAN:
        path = RAW_DIR / f"{k.slug}.csv"
        if not path.exists():
            raise SystemExit(f"Data mentah {path} tidak ada. Jalankan dulu: python -m ml.ingest")
        df = pd.read_csv(path)
        t = pd.to_datetime(df["time"])
        if t.min().date() > date.fromisoformat(HISTORY_START) or t.max().date() < date.today() - timedelta(days=ARCHIVE_DELAY_DAYS + 5):
            raise SystemExit(f"Data {k.slug} belum lengkap ({t.min().date()} s.d. {t.max().date()}). "
                             "Jalankan lagi sampai selesai tanpa 'GAGAL': python -m ml.ingest")
        raw[k.slug] = df
        static[k.slug] = {"latitude": k.latitude, "longitude": k.longitude,
                          "elevation": float(df["elevation"].iloc[0])}
    return raw, static


def make_model(kind: str, ttype: str):
    clf = ttype in ("multiclass", "binary")
    if kind == "random_forest":
        # Parameter dibuat hemat ukuran: RF regresi dengan daun kecil bisa menghasilkan file ratusan MB.
        kw = dict(n_estimators=200, min_samples_leaf=3 if clf else 20, max_samples=0.5,
                  max_features="sqrt" if clf else 0.5, n_jobs=-1, random_state=SEED)
        if ttype == "multiclass":
            kw["class_weight"] = "balanced_subsample"
        return (RandomForestClassifier if clf else RandomForestRegressor)(**kw)
    kw = dict(n_estimators=1000, learning_rate=0.03, max_depth=5, subsample=0.8,
              colsample_bytree=0.8, tree_method="hist", early_stopping_rounds=50,
              n_jobs=-1, random_state=SEED)
    if not clf:
        kw["eval_metric"] = "mae"
    return (XGBClassifier if clf else XGBRegressor)(**kw)


def fit_model(kind, ttype, Xtr, ytr, Xva, yva):
    model = make_model(kind, ttype)
    if kind == "random_forest":
        model.fit(Xtr, ytr)
    else:
        kw = {"eval_set": [(Xva, yva)], "verbose": False}
        if ttype == "multiclass":
            kw["sample_weight"] = compute_sample_weight("balanced", ytr)
        model.fit(Xtr, ytr, **kw)
    return model


def clf_metrics(y, pred, binary, proba=None):
    if binary:
        m = {"accuracy": accuracy_score(y, pred),
             "precision": precision_score(y, pred, zero_division=0),
             "recall": recall_score(y, pred, zero_division=0),
             "f1": f1_score(y, pred, zero_division=0)}
        if proba is not None:
            m["roc_auc"] = roc_auc_score(y, proba)
            m["brier"] = brier_score_loss(y, proba)
    else:
        m = {"accuracy": accuracy_score(y, pred),
             "precision_macro": precision_score(y, pred, average="macro", zero_division=0),
             "recall_macro": recall_score(y, pred, average="macro", zero_division=0),
             "f1_macro": f1_score(y, pred, average="macro", zero_division=0),
             "f1_weighted": f1_score(y, pred, average="weighted", zero_division=0)}
    return {k: float(v) for k, v in m.items()}


def reg_metrics(y, pred):
    return {"mae": float(mean_absolute_error(y, pred)),
            "rmse": float(mean_squared_error(y, pred) ** 0.5)}


def evaluate(ttype, model, X, y):
    pred = model.predict(X)
    if ttype == "regression":
        return reg_metrics(y, pred)
    if ttype == "binary":
        return clf_metrics(y, pred, True, model.predict_proba(X)[:, 1])
    return clf_metrics(y, pred, False)


def baseline(task, ttype, ytr, X, y):
    """Baseline naif: 'besok sama seperti hari ini' (+ klimatologi untuk probabilitas)."""
    if task == "category":
        pred = pd.cut(X["precip_sum"], CATEGORY_BINS, labels=False, right=False).astype(int)
        return clf_metrics(y, pred, False)
    if task == "rain":
        m = clf_metrics(y, (X["precip_sum"] >= RAIN_THRESHOLD_MM).astype(int), True)
        m["brier_climatology"] = float(((ytr.mean() - y) ** 2).mean())
        return m
    return reg_metrics(y, X["temp_mean"] if task == "temp" else X["rh_mean"])


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    raw, static = load_raw()
    df = build_dataset(raw, static, HORIZONS)
    feature_cols = [c for c in df.columns if c not in ("kecamatan", "date") and not c.startswith("y_")]
    train, val, test, split_info = time_split(df, gap_days=max(HORIZONS))
    if min(len(train), len(val), len(test)) == 0:
        raise SystemExit("Data tidak cukup untuk split train/val/test.")
    log.info("Split waktu: %s", split_info)

    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    trained_at = datetime.now()
    report = {task: {} for task in TASKS}
    kinds = ("random_forest", "xgboost")
    prog = Progress([(spec["type"], kind) for spec in TASKS.values() for _ in HORIZONS for kind in kinds])
    log.info("Akan melatih %d model. Perkiraan waktu muncul setelah model pertama selesai.", prog.total)

    for task, spec in TASKS.items():
        ttype = spec["type"]
        for h in HORIZONS:
            tgt = target_col(task, h)
            Xtr, ytr = train[feature_cols], train[tgt]
            Xva, yva = val[feature_cols], val[tgt]
            Xte, yte = test[feature_cols], test[tgt]
            if ttype == "multiclass":
                assert set(ytr.unique()) == set(range(len(CLASS_NAMES))), \
                    "Ada kelas yang tidak muncul di data train; sesuaikan CATEGORY_BINS."

            models, results = {}, {}
            for kind in kinds:
                log.info("Training %s H+%d / %s", task, h, kind)
                m = fit_model(kind, ttype, Xtr, ytr, Xva, yva)
                models[kind] = m
                results[kind] = {"val": evaluate(ttype, m, Xva, yva),
                                 "test": evaluate(ttype, m, Xte, yte)}
                log.info("  %s", prog.step(f"| {task} H+{h} {kind}"))

            metric, higher = SELECT[task]
            pick = max if higher else min
            best = pick(results, key=lambda k: results[k]["val"][metric])
            final, extra = models[best], {}
            if task == "rain":  # kalibrasi probabilitas (Tahap 5a)
                final, extra["calibration"] = calibrate_rain(models[best], val, test, feature_cols, tgt)
                extra["deployed_test"] = evaluate(ttype, final, Xte, yte)
            model_path = ARTIFACT_DIR / f"{task}_h{h}.joblib"
            joblib.dump(final, model_path)
            size_mb = model_path.stat().st_size / 1e6
            if size_mb > 80:
                log.warning("Model %s H+%d berukuran %.0f MB (terlalu besar untuk deploy/memori). Kurangi ukuran model.", task, h, size_mb)

            entry = {**extra, "best": best, "model_size_mb": round(size_mb, 1), "selection_metric": metric, "models": results,
                     "baseline_test": baseline(task, ttype, ytr, Xte, yte),
                     "top_features": pd.Series(models[best].feature_importances_, index=feature_cols)
                                       .nlargest(10).round(4).to_dict()}
            if ttype == "multiclass":
                pred = models[best].predict(Xte)
                entry["test_classification_report"] = classification_report(
                    yte, pred, labels=range(len(CLASS_NAMES)), target_names=CLASS_NAMES,
                    output_dict=True, zero_division=0)
                entry["test_confusion_matrix"] = confusion_matrix(
                    yte, pred, labels=range(len(CLASS_NAMES))).tolist()
            report[task][str(h)] = entry

    meta = {
        "model_version": trained_at.strftime("%Y%m%d-%H%M%S"),
        "trained_at": trained_at.isoformat(timespec="seconds"),
        "data_source": "Open-Meteo Historical Weather API (reanalisis), agregasi harian",
        "data_range": [str(df["date"].min().date()), str(df["date"].max().date())],
        "n_rows": int(len(df)),
        "horizons": list(HORIZONS),
        "split": split_info,
        "feature_columns": feature_cols,
        "class_names": CLASS_NAMES,
        "static": static,
        "libraries": {"scikit-learn": sklearn.__version__, "xgboost": xgboost.__version__,
                      "pandas": pd.__version__},
        "evaluation": report,
    }
    (ARTIFACT_DIR / "metadata.json").write_text(
        json.dumps(meta, indent=2, ensure_ascii=False,
                   default=lambda o: o.item() if hasattr(o, "item") else str(o)),
        encoding="utf-8")

    for task, by_h in report.items():
        for h, r in by_h.items():
            print(f"\n== {task} H+{h} (terpilih: {r['best']}, seleksi: {r['selection_metric']} pada validasi) ==")
            rows = {"baseline": r["baseline_test"], **{k: v["test"] for k, v in r["models"].items()}}
            if "deployed_test" in r:
                rows["dipakai (" + r["calibration"]["deployed"] + ")"] = r["deployed_test"]
            for name, m in rows.items():
                print(f"  TEST {name:>20}: " + ", ".join(f"{k}={v:.3f}" for k, v in m.items()))
    print(f"\nTersimpan di {ARTIFACT_DIR} (metadata.json berisi evaluasi lengkap).")


if __name__ == "__main__":
    main()
