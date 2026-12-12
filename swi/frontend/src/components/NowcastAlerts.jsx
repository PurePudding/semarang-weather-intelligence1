import { api } from "../api";
import { duration, wib } from "../format";
import { useFetch } from "../useFetch";
import Notice from "./Notice";

const MATCH = {
  polygon: "Titik kecamatan berada di dalam area peringatan.",
  teks: "Nama kecamatan disebut dalam teks peringatan.",
  teks_kota: "Peringatan tingkat Kota Semarang tanpa poligon, belum tentu mencakup kecamatan ini.",
};

export default function NowcastAlerts({ slug, name }) {
  const nc = useFetch(() => api.nowcast(slug), [slug]);
  if (nc.loading) return <p className="text-muted">Mengambil peringatan dini BMKG…</p>;
  if (nc.error) return <Notice error={nc.error} />;
  const d = nc.data;
  if (d.status !== "ok") return <Notice status={d.status} message={d.message} />;

  if (d.alerts.length === 0)
    return (
      <p className="text-sm text-muted">
        Tidak ada peringatan dini BMKG yang berlaku atau akan berlaku untuk {name} per {wib(d.checked_at)}. Ini bukan
        jaminan tidak akan hujan.
      </p>
    );

  return (
    <div className="space-y-3">
      <ul className="space-y-3">
        {d.alerts.map((a, i) => (
          <li key={i} className="rounded-md border border-warn/30 bg-warnbg p-4">
            <p className="font-medium text-warn">{a.event ?? a.headline}</p>
            <p className="mt-1 text-sm text-ink">
              {a.state === "berlaku" ? (
                <>
                  <b>Sedang berlaku</b>
                  {a.expires ? <>, berakhir <b>{wib(a.expires)}</b> (sisa {duration(a.remaining_minutes ?? 0)})</> : ", waktu berakhir tidak dicantumkan"}
                </>
              ) : (
                <>
                  <b>Belum berlaku</b>, mulai <b>{wib(a.effective)}</b> (dalam {duration(a.starts_in_minutes ?? 0)})
                  {a.expires && <>, berakhir <b>{wib(a.expires)}</b></>}
                </>
              )}
            </p>
            {a.description && <p className="mt-2 text-sm text-ink">{a.description}</p>}
            <p className="mt-2 text-xs text-muted">
              {MATCH[a.match]} {a.web && <a className="underline" href={a.web} target="_blank" rel="noreferrer">Infografik BMKG</a>}
            </p>
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted">
        Sisa waktu dihitung saat data diambil ({wib(d.checked_at)}) dan diperbarui tiap 5 menit. Sumber: BMKG Nowcast
        (peringatan dini cuaca).{d.partial && " Sebagian detail peringatan gagal dibaca."}
      </p>
    </div>
  );
}
