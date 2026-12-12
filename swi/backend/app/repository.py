"""Akses database bersama (dipakai FastAPI dan, opsional, Streamlit)."""
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from ml.kecamatan import KECAMATAN

from .db import Base, SessionLocal, engine
from .models import KecamatanRow, PredictionRow


def init_db():
    Base.metadata.create_all(engine)
    with SessionLocal() as s:
        have = {r.slug for r in s.scalars(select(KecamatanRow))}
        for k in KECAMATAN:
            if k.slug not in have:
                s.add(KecamatanRow(slug=k.slug, name=k.name, latitude=k.latitude, longitude=k.longitude))
        s.commit()


def save_prediction(db: Session, r: dict):
    kec = db.scalar(select(KecamatanRow).where(KecamatanRow.slug == r["slug"]))
    last = date.fromisoformat(r["last_observed_date"])
    added = False
    for f in r["forecasts"]:
        target = date.fromisoformat(f["target_date"])
        exists = db.scalar(select(PredictionRow.id).where(
            PredictionRow.kecamatan_id == kec.id, PredictionRow.target_date == target,
            PredictionRow.horizon == f["horizon"], PredictionRow.model_version == r["model_version"]))
        if exists:
            continue
        db.add(PredictionRow(
            kecamatan_id=kec.id, target_date=target, horizon=f["horizon"], last_observed_date=last,
            category=f["category"], category_probabilities=f["category_probabilities"],
            rain_probability=f["rain_probability"], temperature_c=f["temperature_c"],
            humidity_pct=f["humidity_pct"], model_version=r["model_version"]))
        added = True
    if added:
        db.commit()


def list_history(db: Session, slug: str | None = None, limit: int = 50) -> list[dict]:
    q = (select(PredictionRow, KecamatanRow.slug, KecamatanRow.name)
         .join(KecamatanRow, KecamatanRow.id == PredictionRow.kecamatan_id)
         .order_by(PredictionRow.issued_at.desc(), PredictionRow.horizon).limit(max(1, min(limit, 200))))
    if slug:
        q = q.where(KecamatanRow.slug == slug)
    return [{
        "issued_at": p.issued_at.isoformat() if p.issued_at else None,
        "slug": s, "kecamatan": n, "target_date": p.target_date.isoformat(), "horizon": p.horizon,
        "category": p.category, "rain_probability": p.rain_probability,
        "temperature_c": p.temperature_c, "humidity_pct": p.humidity_pct,
        "model_version": p.model_version,
    } for p, s, n in db.execute(q)]
