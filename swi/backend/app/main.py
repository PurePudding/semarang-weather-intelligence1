from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import asdict

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from ml.config import ARTIFACT_DIR
from ml.kecamatan import BY_SLUG, KECAMATAN

from .bmkg import compare_with_bmkg
from .config import settings
from .db import get_db
from .inference import ModelNotReady, get_model_info, recent_observations, safe_predict
from .nowcast import nowcast_all, nowcast_for
from .rain_timing import rain_timing_for
from .repository import init_db, list_history, save_prediction


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="Semarang Weather Intelligence API", version="0.2.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_methods=["GET"], allow_headers=["*"])


def _check(slug: str):
    if slug not in BY_SLUG:
        raise HTTPException(404, "Kecamatan tidak ditemukan")


@app.get("/health")
def health():
    return {"status": "ok", "model_ready": (ARTIFACT_DIR / "metadata.json").exists()}


@app.get("/kecamatan")
def list_kecamatan():
    return [asdict(k) for k in KECAMATAN]


@app.get("/model/info")
def model_info():
    """Metadata + evaluasi model (accuracy, precision, recall, F1, MAE, baseline)."""
    try:
        return {"status": "ok", **get_model_info()}
    except ModelNotReady as exc:
        return {"status": "model_not_ready", "message": str(exc)}


@app.get("/predict")
def predict_all(db: Session = Depends(get_db)):
    """Prediksi semua kecamatan (untuk dashboard & peta)."""
    with ThreadPoolExecutor(max_workers=6) as ex:
        results = list(ex.map(safe_predict, [k.slug for k in KECAMATAN]))
    for r in results:
        if r["status"] == "ok":
            save_prediction(db, r)
    return results


@app.get("/predict/{slug}")
def predict(slug: str, db: Session = Depends(get_db)):
    _check(slug)
    r = safe_predict(slug)
    if r["status"] == "ok":
        save_prediction(db, r)
    return r


@app.get("/weather/{slug}/recent")
def weather_recent(slug: str, days: int = 14):
    """Observasi harian terbaru untuk grafik perubahan cuaca."""
    _check(slug)
    return recent_observations(slug, max(1, min(days, 21)))


@app.get("/compare/{slug}")
def compare(slug: str):
    """Sandingkan prakiraan model dengan prakiraan BMKG (perlu kode adm4 di bmkg_adm4.json)."""
    _check(slug)
    return compare_with_bmkg(slug)


@app.get("/rain-timing/{slug}")
def rain_timing(slug: str):
    """Perkiraan jam hujan (mulai dan berhenti) 48 jam ke depan dari prakiraan per jam Open-Meteo."""
    _check(slug)
    return rain_timing_for(slug)


@app.get("/nowcast")
def nowcast_summary():
    """Ringkasan peringatan dini BMKG untuk semua kecamatan (lencana di daftar)."""
    return nowcast_all()


@app.get("/nowcast/{slug}")
def nowcast(slug: str):
    """Peringatan dini BMKG yang berlaku/akan berlaku untuk satu kecamatan, termasuk waktu berakhir."""
    _check(slug)
    return nowcast_for(slug)


@app.get("/predictions/history")
def history(slug: str | None = None, limit: int = 50, db: Session = Depends(get_db)):
    if slug:
        _check(slug)
    return list_history(db, slug, limit)
