import { api } from "../api";
import { dayLabel, num, pct } from "../format";
import { useFetch } from "../useFetch";
import Notice from "./Notice";

const diff = (v) => (v == null ? "-" : `${v > 0 ? "+" : ""}${num(v)}`);

export default function BmkgCompare({ slug }) {
  const cmp = useFetch(() => api.compare(slug), [slug]);
  if (cmp.loading) return <p className="text-muted">Mengambil prakiraan BMKG…</p>;
  if (cmp.error) return <Notice error={cmp.error} />;
  const d = cmp.data;
  if (d.status !== "ok") {
    return <Notice status={d.status} message={d.message} />;
  }

  return (
    <div className="space-y-2">
      {d.location_warning && <Notice status="warn" message={d.location_warning} />}
      <p className="text-sm text-muted">
        BMKG: Desa/Kelurahan {d.bmkg.desa}, Kec. {d.bmkg.kecamatan}, {d.bmkg.kotkab}. Analisis {d.bmkg.analysis_date}.
      </p>
      {d.ours_status !== "ok" && (
        <Notice status={d.ours_status} message={`Prakiraan model kami: ${d.ours_message ?? "tidak tersedia"}. Hanya BMKG yang ditampilkan.`} />
      )}
      <div className="overflow-x-auto rounded-md border border-line bg-white">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              <th className="px-3 py-2 font-medium">Tanggal</th>
              <th className="px-3 py-2 font-medium">Suhu kami / BMKG</th>
              <th className="px-3 py-2 font-medium">Kelembapan kami / BMKG</th>
              <th className="px-3 py-2 font-medium">Hujan kami / BMKG</th>
              <th className="px-3 py-2 font-medium">Cuaca BMKG</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {d.rows.map((r) => (
              <tr key={r.date}>
                <td className="px-3 py-2">{dayLabel(r.date)}</td>
                {r.bmkg ? (
                  <>
                    <td className="px-3 py-2">
                      {r.ours ? `${num(r.ours.temperature_c)} / ` : ""}{num(r.bmkg.temp_mean)} °C
                      {r.bmkg.temp_diff != null && <span className="text-muted"> ({diff(r.bmkg.temp_diff)})</span>}
                    </td>
                    <td className="px-3 py-2">
                      {r.ours ? `${Math.round(r.ours.humidity_pct)} / ` : ""}{Math.round(r.bmkg.rh_mean)}%
                    </td>
                    <td className="px-3 py-2">
                      {r.ours ? `${pct(r.ours.rain_probability)} / ` : ""}{r.bmkg.rain_any ? "ada hujan" : "tidak ada"}
                      {r.bmkg.rain_agree != null && (
                        <span className={r.bmkg.rain_agree ? "text-muted" : "font-medium text-warn"}>
                          {r.bmkg.rain_agree ? " (sepakat)" : " (beda)"}
                        </span>
                      )}
                    </td>
                    <td className="px-3 py-2 text-muted">
                      {r.bmkg.descriptions.join(", ")}
                      {r.bmkg.partial && " (hari sebagian)"}
                    </td>
                  </>
                ) : (
                  <td className="px-3 py-2 text-muted" colSpan={4}>BMKG tidak punya prakiraan untuk tanggal ini.</td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="text-xs text-muted">
        Ini perbandingan dua prakiraan, bukan uji akurasi. BMKG per kelurahan/desa dan berupa rata-rata 8 slot 3-jam;
        "ada hujan" BMKG berarti ada slot bertuliskan hujan/petir, sedangkan "hujan" kami berarti peluang &ge; 50%
        untuk curah hujan harian &ge; 1 mm. Hari sebagian tidak dibandingkan. Sumber: BMKG (data.bmkg.go.id).
      </p>
    </div>
  );
}
