import { dayLabel, num, pct } from "../format";

export default function Forecast({ items }) {
  if (!items || items.length < 2) return null;
  return (
    <div className="mt-4">
      <h3 className="mb-2 text-sm font-medium">Prakiraan {items.length} hari</h3>
      <div className="overflow-x-auto rounded-md border border-line bg-white">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              <th className="px-3 py-2 font-medium">Tanggal</th>
              <th className="px-3 py-2 font-medium">Kategori</th>
              <th className="px-3 py-2 font-medium">Peluang hujan</th>
              <th className="px-3 py-2 font-medium">Suhu</th>
              <th className="px-3 py-2 font-medium">Kelembapan</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {items.map((f) => (
              <tr key={f.horizon}>
                <td className="px-3 py-2">{dayLabel(f.target_date)}</td>
                <td className="px-3 py-2">{f.category}</td>
                <td className="px-3 py-2">{pct(f.rain_probability)}</td>
                <td className="px-3 py-2">{num(f.temperature_c)} °C</td>
                <td className="px-3 py-2">{Math.round(f.humidity_pct)}%</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="mt-1 text-xs text-muted">
        Akurasi umumnya menurun untuk hari yang lebih jauh. Kategori Hujan Sedang/Lebat jarang terjadi dan kurang andal, jadi andalkan peluang hujan. Lihat evaluasi per horizon di bagian bawah.
      </p>
    </div>
  );
}
