import { num, pct } from "../format";
import Notice from "./Notice";

export default function History({ hist }) {
  if (hist.loading) return <p className="text-muted">Mengambil riwayat…</p>;
  if (hist.error) return <Notice error={hist.error} />;
  if (hist.data.length === 0)
    return <p className="text-muted">Belum ada riwayat untuk kecamatan ini. Riwayat tersimpan setiap prediksi berhasil dibuat.</p>;
  return (
    <div className="overflow-x-auto rounded-md border border-line bg-white">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-line text-muted">
          <tr>
            <th className="px-3 py-2 font-medium">Tanggal target</th>
            <th className="px-3 py-2 font-medium">Horizon</th>
            <th className="px-3 py-2 font-medium">Kategori</th>
            <th className="px-3 py-2 font-medium">Peluang hujan</th>
            <th className="px-3 py-2 font-medium">Suhu</th>
            <th className="px-3 py-2 font-medium">Kelembapan</th>
            <th className="px-3 py-2 font-medium">Model</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {hist.data.map((h, i) => (
            <tr key={i}>
              <td className="px-3 py-2">{h.target_date}</td>
              <td className="px-3 py-2">{h.horizon ? `H+${h.horizon}` : "-"}</td>
              <td className="px-3 py-2">{h.category}</td>
              <td className="px-3 py-2">{pct(h.rain_probability)}</td>
              <td className="px-3 py-2">{num(h.temperature_c)} °C</td>
              <td className="px-3 py-2">{Math.round(h.humidity_pct)}%</td>
              <td className="px-3 py-2 text-muted">{h.model_version}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
