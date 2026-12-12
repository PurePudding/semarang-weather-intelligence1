"""Penampil kemajuan + perkiraan waktu selesai (ETA) untuk proses panjang (ingest, training).

ETA dihitung dari durasi langkah yang sudah selesai. Langkah sejenis (kunci sama) dianggap butuh waktu mirip,
jadi perkiraan makin akurat setelah tiap jenis langkah pernah selesai sekali. Ini PERKIRAAN: bisa meleset
bila koneksi putus (ingest) atau komputer sedang dipakai aplikasi lain (training).
"""
import time
from collections import defaultdict
from datetime import datetime, timedelta


def fmt_duration(seconds: float) -> str:
    s = int(round(max(0.0, seconds)))
    h, rem = divmod(s, 3600)
    m, sec = divmod(rem, 60)
    if h:
        return f"{h} jam {m} mnt"
    if m:
        return f"{m} mnt {sec} dtk"
    return f"{sec} dtk"


class Progress:
    def __init__(self, plan):
        """plan = daftar kunci untuk tiap langkah, sesuai urutan pengerjaan."""
        self.plan = list(plan)
        self.total = len(self.plan)
        self.done = 0
        self.t0 = self.last = time.perf_counter()
        self.by_key = defaultdict(list)
        self.all = []

    def _avg(self, key) -> float:
        xs = self.by_key.get(key)
        if xs:
            xs = xs[-3:]
            return sum(xs) / len(xs)
        recent = self.all[-10:]
        return sum(recent) / len(recent) if recent else 0.0

    def eta_seconds(self) -> float:
        return sum(self._avg(k) for k in self.plan[self.done:])

    def step(self, note: str = "") -> str:
        """Panggil SETELAH satu langkah selesai. Mengembalikan teks status."""
        now = time.perf_counter()
        d, self.last = now - self.last, now
        key = self.plan[self.done]
        self.by_key[key].append(d)
        self.all.append(d)
        self.done += 1
        return self.line(note)

    def skip(self, n: int):
        """Lewati n langkah berikutnya (misalnya karena gagal) tanpa memengaruhi rata-rata durasi."""
        self.done = min(self.total, self.done + n)
        self.last = time.perf_counter()

    def line(self, note: str = "") -> str:
        elapsed = time.perf_counter() - self.t0
        head = f"[{self.done}/{self.total}] {self.done / self.total:.0%}"
        if self.done >= self.total:
            return f"{head} | selesai dalam {fmt_duration(elapsed)} {note}".strip()
        eta = self.eta_seconds()
        finish = datetime.now() + timedelta(seconds=eta)
        when = f"{finish:%H:%M}" if finish.date() == datetime.now().date() else f"{finish:%d/%m %H:%M}"
        return (f"{head} | berjalan {fmt_duration(elapsed)} | sisa ~{fmt_duration(eta)} "
                f"| perkiraan selesai {when} {note}").strip()
