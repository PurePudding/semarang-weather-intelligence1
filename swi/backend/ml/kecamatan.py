"""16 kecamatan Kota Semarang.

PERHATIAN: koordinat adalah perkiraan titik pusat kecamatan. Verifikasi dengan
data batas administrasi resmi (BIG/BPS) bila butuh presisi.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Kecamatan:
    slug: str
    name: str
    latitude: float
    longitude: float


KECAMATAN = [
    Kecamatan("banyumanik", "Banyumanik", -7.0800, 110.4200),
    Kecamatan("candisari", "Candisari", -7.0150, 110.4300),
    Kecamatan("gajahmungkur", "Gajahmungkur", -7.0200, 110.4000),
    Kecamatan("gayamsari", "Gayamsari", -6.9900, 110.4500),
    Kecamatan("genuk", "Genuk", -6.9500, 110.4900),
    Kecamatan("gunungpati", "Gunungpati", -7.0900, 110.3700),
    Kecamatan("mijen", "Mijen", -7.0600, 110.3400),
    Kecamatan("ngaliyan", "Ngaliyan", -7.0050, 110.3500),
    Kecamatan("pedurungan", "Pedurungan", -7.0000, 110.4800),
    Kecamatan("semarang-barat", "Semarang Barat", -6.9900, 110.3900),
    Kecamatan("semarang-selatan", "Semarang Selatan", -7.0000, 110.4200),
    Kecamatan("semarang-tengah", "Semarang Tengah", -6.9800, 110.4150),
    Kecamatan("semarang-timur", "Semarang Timur", -6.9800, 110.4400),
    Kecamatan("semarang-utara", "Semarang Utara", -6.9500, 110.4200),
    Kecamatan("tembalang", "Tembalang", -7.0600, 110.4700),
    Kecamatan("tugu", "Tugu", -6.9800, 110.3400),
]
BY_SLUG = {k.slug: k for k in KECAMATAN}
