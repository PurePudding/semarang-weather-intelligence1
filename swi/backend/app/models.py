from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class KecamatanRow(Base):
    __tablename__ = "kecamatan"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128))
    latitude: Mapped[float] = mapped_column(Float)
    longitude: Mapped[float] = mapped_column(Float)


class PredictionRow(Base):
    """Riwayat prediksi. Satu prediksi unik per (kecamatan, tanggal target, horizon, versi model)."""
    __tablename__ = "predictions"
    __table_args__ = (UniqueConstraint("kecamatan_id", "target_date", "horizon", "model_version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    kecamatan_id: Mapped[int] = mapped_column(ForeignKey("kecamatan.id"), index=True)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    target_date: Mapped[date] = mapped_column(Date)
    horizon: Mapped[int] = mapped_column(Integer, default=1)
    last_observed_date: Mapped[date] = mapped_column(Date)
    category: Mapped[str] = mapped_column(String(32))
    category_probabilities: Mapped[dict] = mapped_column(JSON)
    rain_probability: Mapped[float] = mapped_column(Float)
    temperature_c: Mapped[float] = mapped_column(Float)
    humidity_pct: Mapped[float] = mapped_column(Float)
    model_version: Mapped[str] = mapped_column(String(32))
