"""Semarang Weather Intelligence versi Streamlit (streamlit.io / Streamlit Community Cloud).

Mandiri: memakai modul inference langsung (tanpa FastAPI). Riwayat prediksi hanya aktif jika
DATABASE_URL (PostgreSQL) diset lewat environment atau st.secrets.

Jalankan lokal:  streamlit run streamlit_app.py   (dari folder backend/)
"""
import os
from concurrent.futures import ThreadPoolExecutor

import pandas as pd
import streamlit as st

from app.bmkg import compare_with_bmkg
from app.inference import get_model_info, ModelNotReady, recent_observations, safe_predict
from app.nowcast import nowcast_all, nowcast_for
from app.rain_timing import rain_timing_for
from ml.kecamatan import BY_SLUG, KECAMATAN

st.set_page_config(page_title="Semarang Weather Intelligence", layout="wide")

TITLES = {
    "data_unavailable": "Data belum tersedia",
    "model_not_ready": "Model belum dilatih",
    "bmkg_not_configured": "Pembanding BMKG belum dikonfigurasi",
    "bmkg_unavailable": "Data BMKG belum tersedia",
    "nowcast_unavailable": "Peringatan dini BMKG belum tersedia",
    "rain_timing_unavailable": "Prakiraan jam hujan belum tersedia",
}
# Domain warna TETAP agar perbedaan kecil tidak tampak dilebih-lebihkan (sama seperti versi React).
METRICS = {
    "Peluang hujan": ("rain_probability", (0.0, 1.0), (219, 233, 238), (29, 78, 107), lambda v: f"{v:.0%}"),
    "Suhu": ("temperature_c", (24.0, 34.0), (251, 241, 217), (183, 121, 31), lambda v: f"{v:.1f} °C"),
    "Kelembapan": ("humidity_pct", (50.0, 100.0), (219, 233, 238), (29, 78, 107), lambda v: f"{v:.0f}%"),
}


def notice(status, message=None):
    st.warning(f"**{TITLES.get(status, 'Terjadi masalah')}**" + (f"\n\n{message}" if message else ""))


@st.cache_data(ttl=1800, show_spinner="Mengambil prediksi 16 kecamatan…")
def predict_all():
    with ThreadPoolExecutor(max_workers=6) as ex:
        return list(ex.map(safe_predict, [k.slug for k in KECAMATAN]))


@st.cache_data(ttl=1800)
def cached_recent(slug):
    return recent_observations(slug, 14)


@st.cache_data(ttl=1800)
def cached_compare(slug):
    return compare_with_bmkg(slug)


@st.cache_data(ttl=900)
def cached_rain_timing(slug):
    return rain_timing_for(slug)


@st.cache_data(ttl=300)
def cached_nowcast(slug):
    return nowcast_for(slug)


@st.cache_data(ttl=300)
def cached_nowcast_all():
    return nowcast_all()


MATCH_NOTE = {
    "polygon": "Titik kecamatan berada di dalam area peringatan.",
    "teks": "Nama kecamatan disebut dalam teks peringatan.",
    "teks_kota": "Peringatan tingkat Kota Semarang tanpa poligon, belum tentu mencakup kecamatan ini.",
}


def wib(iso):
    return pd.Timestamp(iso).tz_convert("Asia/Jakarta").strftime("%d/%m %H:%M") + " WIB" if iso else "-"


def duration(minutes):
    return f"{minutes // 60} jam {minutes % 60} mnt" if minutes >= 60 else f"{minutes} mnt"


def hex_color(value, domain, lo, hi):
    t = max(0.0, min(1.0, (value - domain[0]) / (domain[1] - domain[0])))
    return "#" + "".join(f"{round(a + (b - a) * t):02x}" for a, b in zip(lo, hi))


def save_and_load_history(results, slug):
    """Riwayat opsional: aktif hanya jika DATABASE_URL tersedia."""
    if not os.environ.get("DATABASE_URL"):
        return None, "Riwayat prediksi butuh PostgreSQL. Set DATABASE_URL (environment atau st.secrets) untuk mengaktifkan."
    try:
        from app.db import SessionLocal
        from app.repository import init_db, list_history, save_prediction
        init_db()
        with SessionLocal() as db:
            for r in results:
                if r["status"] == "ok":
                    save_prediction(db, r)
            return list_history(db, slug, 30), None
    except Exception as exc:  # noqa: BLE001
        return None, f"Database tidak bisa dihubungi: {exc}"


st.title("Semarang Weather Intelligence")
st.caption("Prediksi cuaca berbasis machine learning untuk 16 kecamatan Kota Semarang. Data cuaca: Open-Meteo.com.")

names = {k.slug: k.name for k in KECAMATAN}
slug = st.sidebar.selectbox("Kecamatan", list(names), format_func=names.get)
st.sidebar.caption("Resolusi data sumber kasar, sehingga perbedaan antar-kecamatan bisa kecil.")

results = predict_all()
by_slug = {r["slug"]: r for r in results}
tab_city, tab_detail, tab_model = st.tabs(["Kota Semarang", "Detail kecamatan", "Evaluasi model"])

# ---------------- Kota
with tab_city:
    ok = [r for r in results if r["status"] == "ok"]
    if not ok:
        notice(results[0]["status"], results[0].get("message"))
    else:
        st.write(f"{len(ok)} dari {len(results)} kecamatan punya prediksi. "
                 f"Rata-rata peluang hujan **{sum(r['rain_probability'] for r in ok) / len(ok):.0%}**, "
                 f"suhu **{sum(r['temperature_c'] for r in ok) / len(ok):.1f} °C**.")
    label = st.radio("Warna peta", list(METRICS), horizontal=True)
    key, domain, lo, hi, fmt = METRICS[label]
    rows = []
    for k in KECAMATAN:
        r = by_slug[k.slug]
        good = r["status"] == "ok"
        rows.append({"latitude": k.latitude, "longitude": k.longitude,
                     "color": hex_color(r[key], domain, lo, hi) if good else "#cbd5d5"})
    st.map(pd.DataFrame(rows), latitude="latitude", longitude="longitude", color="color", size=900)
    st.caption(f"Skala tetap {fmt(domain[0])} sampai {fmt(domain[1])}. Abu-abu = data belum tersedia. "
               "Titik memakai koordinat perkiraan.")
    nc_all = cached_nowcast_all()
    flags = nc_all.get("by_slug", {}) if nc_all["status"] == "ok" else None
    st.dataframe(pd.DataFrame([{
        "Kecamatan": r["kecamatan"],
        "Peringatan dini": "tidak tersedia" if flags is None else (f"ada ({len(flags.get(r['slug'], []))})" if flags.get(r["slug"]) else "-"),
        "Kategori": r.get("category", "Data belum tersedia"),
        "Peluang hujan": f"{r['rain_probability']:.0%}" if r["status"] == "ok" else "-",
        "Suhu (°C)": round(r["temperature_c"], 1) if r["status"] == "ok" else None,
        "Kelembapan (%)": round(r["humidity_pct"]) if r["status"] == "ok" else None,
    } for r in results]), hide_index=True, width="stretch")

# ---------------- Detail
with tab_detail:
    st.subheader(f"Prediksi {names[slug]}")
    r = by_slug[slug]
    if r["status"] != "ok":
        notice(r["status"], r.get("message"))
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Kategori (H+1)", r["category"])
        c2.metric("Peluang hujan", f"{r['rain_probability']:.0%}")
        c3.metric("Suhu rata-rata", f"{r['temperature_c']:.1f} °C")
        c4.metric("Kelembapan", f"{r['humidity_pct']:.0f}%")
        st.caption(f"Untuk {r['target_date']}, berdasarkan data sampai {r['last_observed_date']}. "
                   f"Model {r['model_version']}. Lihat tab Evaluasi model sebelum mengandalkan angka ini.")
        st.bar_chart(pd.Series(r["category_probabilities"], name="Probabilitas"))
        st.markdown("**Prakiraan 3 hari**")
        st.dataframe(pd.DataFrame([{
            "Tanggal": f["target_date"], "Kategori": f["category"],
            "Peluang hujan": f"{f['rain_probability']:.0%}", "Suhu (°C)": round(f["temperature_c"], 1),
            "Kelembapan (%)": round(f["humidity_pct"]),
        } for f in r["forecasts"]]), hide_index=True, width="stretch")
        st.caption("Akurasi umumnya menurun untuk hari yang lebih jauh. Kategori Hujan Sedang/Lebat jarang terjadi dan kurang andal, jadi andalkan peluang hujan.")

    st.markdown("**Perkiraan jam hujan (kapan mulai dan berhenti)**")
    rt = cached_rain_timing(slug)
    if rt["status"] != "ok":
        notice(rt["status"], rt.get("message"))
    else:
        st.write(rt["summary"])
        if rt["episodes"]:
            st.dataframe(pd.DataFrame([{
                "Mulai": wib(e["start"]), "Berhenti": wib(e["end"]), "Durasi (jam)": e["duration_hours"],
                "Status": (f"sedang berlangsung, sisa {duration(e['minutes_to_end'])}" if e["state"] == "sedang"
                           else f"mulai dalam {duration(e['minutes_to_start'])}"),
                "Intensitas": e["intensity"], "Total (mm)": e["total_mm"],
                "Peluang tertinggi": f"{e['max_probability']}%" if e["max_probability"] is not None else "-",
            } for e in rt["episodes"]]), hide_index=True, width="stretch")
        hourly = pd.DataFrame(rt["hourly"])
        if not hourly.empty:
            hourly["jam"] = pd.to_datetime(hourly["time"], utc=True).dt.tz_convert("Asia/Jakarta").dt.strftime("%H:%M")
            st.bar_chart(hourly.set_index("jam")["precip_mm"], y_label="mm per jam")
        st.caption(f"24 jam ke depan, per jam. {rt['caveat']} Sumber: {rt['source']}.")

    st.markdown("**Peringatan dini BMKG (nowcast)**")
    nc = cached_nowcast(slug)
    if nc["status"] != "ok":
        notice(nc["status"], nc.get("message"))
    elif not nc["alerts"]:
        st.info(f"Tidak ada peringatan dini BMKG yang berlaku atau akan berlaku untuk {names[slug]} per {wib(nc['checked_at'])}. "
                "Ini bukan jaminan tidak akan hujan.")
    else:
        for a in nc["alerts"]:
            if a["state"] == "berlaku":
                when = "**Sedang berlaku**" + (f", berakhir **{wib(a['expires'])}** (sisa {duration(a.get('remaining_minutes', 0))})"
                                               if a["expires"] else ", waktu berakhir tidak dicantumkan")
            else:
                when = (f"**Belum berlaku**, mulai **{wib(a['effective'])}** (dalam {duration(a.get('starts_in_minutes', 0))})"
                        + (f", berakhir **{wib(a['expires'])}**" if a["expires"] else ""))
            st.warning(f"**{a['event'] or a['headline']}**\n\n{when}\n\n{a.get('description') or ''}\n\n_{MATCH_NOTE[a['match']]}_")
        st.caption(f"Diperiksa {wib(nc['checked_at'])}, diperbarui tiap 5 menit. Sumber: BMKG Nowcast.")

    st.markdown("**Perubahan cuaca (14 hari terakhir)**")
    rec = cached_recent(slug)
    if rec["status"] != "ok":
        notice(rec["status"], rec.get("message"))
    else:
        obs = pd.DataFrame(rec["observations"]).set_index("date")
        pick = st.radio("Data grafik", ["Suhu (°C)", "Kelembapan (%)", "Curah hujan (mm)"], horizontal=True)
        col = {"Suhu (°C)": "temp_mean", "Kelembapan (%)": "rh_mean", "Curah hujan (mm)": "precip_sum"}[pick]
        (st.bar_chart if col == "precip_sum" else st.line_chart)(obs[col])

    st.markdown("**Pembanding BMKG**")
    cmp = cached_compare(slug)
    if cmp["status"] != "ok":
        notice(cmp["status"], cmp.get("message"))
    else:
        if cmp.get("location_warning"):
            st.warning(cmp["location_warning"])
        b = cmp["bmkg"]
        st.caption(f"BMKG: Desa/Kelurahan {b['desa']}, Kec. {b['kecamatan']}, {b['kotkab']}. Analisis {b['analysis_date']}.")
        if cmp["ours_status"] != "ok":
            notice(cmp["ours_status"], f"Prakiraan model kami tidak tersedia ({cmp.get('ours_message')}). Hanya BMKG ditampilkan.")
        table = []
        for row in cmp["rows"]:
            bm, ours = row["bmkg"], row["ours"]
            if not bm:
                table.append({"Tanggal": row["date"], "Catatan": "BMKG tidak punya prakiraan"})
                continue
            table.append({
                "Tanggal": row["date"],
                "Suhu kami (°C)": round(ours["temperature_c"], 1) if ours else None,
                "Suhu BMKG (°C)": round(bm["temp_mean"], 1),
                "Kelembapan kami (%)": round(ours["humidity_pct"]) if ours else None,
                "Kelembapan BMKG (%)": round(bm["rh_mean"]),
                "Peluang hujan kami": f"{ours['rain_probability']:.0%}" if ours else None,
                "Hujan BMKG": "ada" if bm["rain_any"] else "tidak ada",
                "Sepakat": {True: "ya", False: "beda", None: "-"}[bm["rain_agree"]],
                "Cuaca BMKG": ", ".join(bm["descriptions"]) + (" (hari sebagian)" if bm["partial"] else ""),
            })
        st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
        st.caption("Ini perbandingan dua prakiraan, bukan uji akurasi. BMKG per kelurahan/desa (rata-rata 8 slot 3-jam). "
                   "Hari sebagian tidak dibandingkan. Sumber: BMKG (data.bmkg.go.id).")

    st.markdown("**Riwayat prediksi**")
    hist, reason = save_and_load_history(results, slug)
    if reason:
        st.info(reason)
    elif not hist:
        st.write("Belum ada riwayat untuk kecamatan ini.")
    else:
        st.dataframe(pd.DataFrame(hist)[["target_date", "horizon", "category", "rain_probability",
                                         "temperature_c", "humidity_pct", "model_version"]],
                     hide_index=True, width="stretch")

# ---------------- Model
with tab_model:
    try:
        info = get_model_info()
    except ModelNotReady as exc:
        notice("model_not_ready", str(exc))
        info = None
    if info:
        if not info.get("horizons"):
            notice("model_not_ready", "Model versi lama. Jalankan ulang: python -m ml.train")
        else:
            hz = st.radio("Horizon", info["horizons"], horizontal=True, format_func=lambda h: f"H+{h}")
            spec = [("category", "Kategori cuaca", "f1_macro", True, "f1_macro"),
                    ("rain", "Peluang hujan", "brier", False, "brier_climatology"),
                    ("temp", "Suhu (°C)", "mae", False, "mae"),
                    ("humidity", "Kelembapan (%)", "mae", False, "mae")]
            table = []
            for task, label, metric, higher, base_key in spec:
                e = info["evaluation"][task][str(hz)]
                model = (e.get("deployed_test") or e["models"][e["best"]]["test"])[metric]
                base = e["baseline_test"][base_key]
                better = model > base if higher else model < base
                table.append({"Tugas": label, "Model terpilih": e["best"], "Metrik (data uji)": metric,
                              "Model": round(model, 3), "Baseline": round(base, 3),
                              "Hasil": "Lebih baik dari baseline" if better else "Belum mengalahkan baseline"})
            st.dataframe(pd.DataFrame(table), hide_index=True, width="stretch")
            cal = info["evaluation"]["rain"][str(hz)].get("calibration")
            if cal:
                st.write(f"Kalibrasi peluang hujan ({cal['method']}): "
                         f"{'dipakai' if cal['deployed'] == 'calibrated' else 'tidak dipakai'}. "
                         f"ECE data uji {cal['test']['raw']['ece']:.3f} sebelum, {cal['test']['calibrated']['ece']:.3f} sesudah.")
            st.caption(f"Data {info['data_range'][0]} s.d. {info['data_range'][1]}. Uji: {info['split']['test'][0]} s.d. "
                       f"{info['split']['test'][1]}. Baseline 'hari target sama seperti hari ini' makin lemah di horizon jauh. "
                       "F1 makin tinggi makin baik; Brier dan MAE makin rendah makin baik.")
