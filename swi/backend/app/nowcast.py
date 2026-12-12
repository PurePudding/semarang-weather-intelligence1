"""Peringatan dini cuaca BMKG (Nowcast, format RSS + CAP) per kecamatan, termasuk waktu mulai dan BERAKHIR.

Sumber (sesuai dokumentasi BMKG): https://www.bmkg.go.id/alerts/nowcast/id  (RSS per provinsi) dan
https://www.bmkg.go.id/alerts/nowcast/id/{kode_detail_cap}_alert.xml (CAP: event, effective, expires, headline,
description, web, area/polygon).

PENTING: parser ditulis dari dokumentasi + standar CAP 1.2 dan belum dicocokkan dengan keluaran BMKG asli
(tidak ada contoh respons). Jalankan `python -m app.nowcast` untuk memeriksa dengan data langsung.

Aturan pencocokan kecamatan (dari paling kuat):
  - "polygon": titik kecamatan berada di dalam poligon area peringatan (titik hanya perkiraan pusat kecamatan).
  - "teks": poligon tidak mencakup titik, tetapi teks menyebut nama kecamatan itu secara spesifik.
  - "teks_kota": peringatan TANPA poligon yang menyebut "Kota Semarang" (tingkat kota, tidak spesifik kecamatan).
Jika poligon ada dan kecamatan di luarnya, frasa umum "Kota Semarang" tidak dihitung (mencegah peringatan palsu).
Tidak adanya peringatan BUKAN jaminan tidak akan hujan.
"""
import logging
import re
import time
from datetime import datetime
from urllib.parse import urlparse

import pandas as pd
import requests

from ml.config import TIMEZONE
from ml.kecamatan import BY_SLUG, KECAMATAN

try:  # parser aman terhadap XML berbahaya bila tersedia
    from defusedxml import ElementTree as ET
except ImportError:  # pragma: no cover
    import xml.etree.ElementTree as ET

log = logging.getLogger("nowcast")
FEED_URL = "https://www.bmkg.go.id/alerts/nowcast/id"
REGION_KEYWORDS = ("jawa tengah", "jateng", "semarang")  # filter item RSS yang perlu diambil detail CAP-nya
CACHE_TTL_SECONDS = 300
HEADERS = {"User-Agent": "SemarangWeatherIntelligence/0.3 (proyek belajar)"}
_cache: dict = {}


class NowcastUnavailable(Exception):
    pass


# ---------------------------------------------------------------- jaringan
def _safe_url(url: str) -> bool:
    p = urlparse(url)
    return p.scheme == "https" and (p.hostname or "").endswith("bmkg.go.id")


def fetch_text(url: str) -> str:
    if not _safe_url(url):
        raise NowcastUnavailable(f"URL tidak diizinkan (harus https dan bmkg.go.id): {url}")
    try:
        resp = requests.get(url, headers=HEADERS, timeout=20)
        resp.raise_for_status()
        return resp.text
    except requests.RequestException as exc:
        raise NowcastUnavailable(f"Gagal mengambil {url}: {exc}") from exc


# ---------------------------------------------------------------- parsing
def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _text(el, name: str):
    for child in el.iter():
        if _local(child.tag) == name and child.text and child.text.strip():
            return child.text.strip()
    return None


def _children(el, name: str):
    return [c for c in el.iter() if _local(c.tag) == name]


def parse_feed(xml_text: str) -> dict:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise NowcastUnavailable(f"RSS BMKG bukan XML yang valid: {exc}") from exc
    items = []
    for it in _children(root, "item"):
        items.append({k: _text(it, k) for k in ("title", "link", "description", "author", "pubDate")})
    return {"last_build": _text(root, "lastBuildDate"), "items": items}


def parse_polygon(raw: str):
    """'lat,lon lat,lon ...' (CAP) -> [(lat, lon)]. Urutan dideteksi otomatis; None bila tidak valid."""
    pts = []
    for tok in raw.split():
        try:
            a, b = (float(x) for x in tok.split(","))
        except ValueError:
            return None
        pts.append((a, b))
    if len(pts) < 3:
        return None
    a, b = pts[0]
    if -11 <= a <= 6 and 95 <= b <= 141:
        return pts
    if -11 <= b <= 6 and 95 <= a <= 141:
        return [(y, x) for x, y in pts]
    return None


def _to_wib(s):
    if not s:
        return None
    ts = pd.Timestamp(s)
    ts = ts.tz_localize(TIMEZONE) if ts.tzinfo is None else ts.tz_convert(TIMEZONE)  # tanpa zona -> dianggap WIB
    return ts


def parse_cap(xml_text: str, source_url: str = "") -> list[dict]:
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise NowcastUnavailable(f"CAP BMKG bukan XML yang valid: {exc}") from exc
    if (_text(root, "msgType") or "").lower() == "cancel":
        return []
    alerts = []
    for info in _children(root, "info"):
        effective, expires = _to_wib(_text(info, "effective")), _to_wib(_text(info, "expires"))
        polygons, area_descs = [], []
        for area in _children(info, "area"):
            if _text(area, "areaDesc"):
                area_descs.append(_text(area, "areaDesc"))
            for poly in _children(area, "polygon"):
                parsed = parse_polygon(poly.text or "")
                if parsed:
                    polygons.append(parsed)
        alerts.append({
            "event": _text(info, "event"), "headline": _text(info, "headline"),
            "description": _text(info, "description"), "web": _text(info, "web"),
            "sender": _text(info, "senderName"), "effective": effective, "expires": expires,
            "area_desc": "; ".join(area_descs), "polygons": polygons, "source_url": source_url,
        })
    return alerts


# ---------------------------------------------------------------- geometri & pencocokan
def point_in_polygon(lat: float, lon: float, poly) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        y1, x1 = poly[i]
        y2, x2 = poly[(i + 1) % n]
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _match_kind(k, alert: dict):
    if any(point_in_polygon(k.latitude, k.longitude, p) for p in alert["polygons"]):
        return "polygon"
    hay = " ".join(filter(None, (alert["area_desc"], alert["headline"], alert["description"]))).lower()
    if re.search(rf"\b{re.escape(k.name.lower())}\b", hay):
        return "teks"
    if not alert["polygons"] and "kota semarang" in hay:
        return "teks_kota"
    return None


def _state(a: dict, now: pd.Timestamp):
    if a["expires"] is not None and now >= a["expires"]:
        return None  # sudah berakhir: tidak ditampilkan
    if a["effective"] is not None and now < a["effective"]:
        return "belum_berlaku"
    return "berlaku"


def alerts_for(slug: str, alerts: list[dict], now: pd.Timestamp) -> list[dict]:
    k = BY_SLUG[slug]
    out = []
    for a in alerts:
        state = _state(a, now)
        if state is None:
            continue
        match = _match_kind(k, a)
        if match is None:
            continue
        item = {
            "event": a["event"], "headline": a["headline"], "description": a["description"],
            "area_desc": a["area_desc"], "web": a["web"], "sender": a["sender"], "match": match, "state": state,
            "effective": a["effective"].isoformat() if a["effective"] is not None else None,
            "expires": a["expires"].isoformat() if a["expires"] is not None else None,
            "source_url": a["source_url"],
        }
        if state == "berlaku" and a["expires"] is not None:
            item["remaining_minutes"] = max(0, int((a["expires"] - now).total_seconds() // 60))
        if state == "belum_berlaku":
            item["starts_in_minutes"] = max(0, int((a["effective"] - now).total_seconds() // 60))
        out.append(item)
    out.sort(key=lambda x: (x["state"] != "berlaku", x["expires"] or ""))
    return out


# ---------------------------------------------------------------- orkestrasi
def load_alerts(force: bool = False) -> dict:
    hit = _cache.get("all")
    if hit and not force and time.time() - hit[0] < CACHE_TTL_SECONDS:
        return hit[1]
    feed = parse_feed(fetch_text(FEED_URL))
    alerts, skipped = [], []
    for it in feed["items"]:
        blob = f"{it.get('title') or ''} {it.get('description') or ''}".lower()
        if not any(w in blob for w in REGION_KEYWORDS) or not it.get("link"):
            continue
        try:
            alerts.extend(parse_cap(fetch_text(it["link"]), it["link"]))
        except NowcastUnavailable as exc:
            skipped.append(str(exc))
            log.warning("Lewati %s: %s", it["link"], exc)
    data = {"alerts": alerts, "feed_last_build": feed["last_build"], "n_items": len(feed["items"]), "skipped": skipped}
    _cache["all"] = (time.time(), data)
    return data


def _now() -> pd.Timestamp:
    return pd.Timestamp.now(tz=TIMEZONE)


def nowcast_for(slug: str) -> dict:
    try:
        data = load_alerts()
    except NowcastUnavailable as exc:
        return {"status": "nowcast_unavailable", "slug": slug, "message": str(exc)}
    now = _now()
    return {"status": "ok", "slug": slug, "kecamatan": BY_SLUG[slug].name, "checked_at": now.isoformat(),
            "feed_last_build": data["feed_last_build"], "alerts": alerts_for(slug, data["alerts"], now),
            "partial": bool(data["skipped"])}


def nowcast_all() -> dict:
    """Ringkasan untuk semua kecamatan (untuk lencana di daftar/peta)."""
    try:
        data = load_alerts()
    except NowcastUnavailable as exc:
        return {"status": "nowcast_unavailable", "message": str(exc)}
    now = _now()
    by_slug = {}
    for k in KECAMATAN:
        found = alerts_for(k.slug, data["alerts"], now)
        by_slug[k.slug] = [{"event": a["event"], "state": a["state"], "expires": a["expires"], "match": a["match"]}
                           for a in found]
    return {"status": "ok", "checked_at": now.isoformat(), "by_slug": by_slug}


if __name__ == "__main__":  # pemeriksaan manual: python -m app.nowcast
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    raw_feed = fetch_text(FEED_URL)
    open("nowcast_debug_feed.xml", "w", encoding="utf-8").write(raw_feed)
    feed = parse_feed(raw_feed)
    print(f"Feed: {len(feed['items'])} item. lastBuildDate={feed['last_build']}")
    for it in feed["items"]:
        blob = f"{it.get('title') or ''} {it.get('description') or ''}".lower()
        mark = "DIAMBIL" if any(w in blob for w in REGION_KEYWORDS) else "lewati "
        print(f"  [{mark}] {it.get('title')} -> {it.get('link')}")
    result = load_alerts(force=True)
    print(f"\nPeringatan yang terbaca: {len(result['alerts'])} (gagal dibaca: {len(result['skipped'])})")
    for a in result["alerts"]:
        print(f"  - {a['event']} | {a['effective']} s.d. {a['expires']} | poligon: {len(a['polygons'])}")
    now = _now()
    print(f"\nWaktu sekarang: {now:%Y-%m-%d %H:%M} WIB")
    hits = 0
    for k in KECAMATAN:
        for a in alerts_for(k.slug, result["alerts"], now):
            hits += 1
            print(f"  {k.name}: {a['event']} [{a['state']}] sampai {a['expires']} (cocok lewat {a['match']})")
    if not hits:
        print("  Tidak ada peringatan berlaku/akan berlaku untuk kecamatan di Kota Semarang saat ini.")
    print("\nFile mentah feed disimpan di nowcast_debug_feed.xml (kirim ke saya bila hasilnya aneh).")
