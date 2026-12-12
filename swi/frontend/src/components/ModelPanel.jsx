import { useState } from "react";
import { api } from "../api";
import { num } from "../format";
import { useFetch } from "../useFetch";
import Notice from "./Notice";

// metrik, arah (true = makin besar makin baik), kunci baseline
const TASKS = [
  ["category", "Kategori cuaca", "f1_macro", true, "f1_macro"],
  ["rain", "Peluang hujan", "brier", false, "brier_climatology"],
  ["temp", "Suhu (°C)", "mae", false, "mae"],
  ["humidity", "Kelembapan (%)", "mae", false, "mae"],
];
const LABEL = { f1_macro: "F1 macro", brier: "Brier score", mae: "MAE" };
const KIND = { random_forest: "Random Forest", xgboost: "XGBoost" };

export default function ModelPanel() {
  const info = useFetch(api.modelInfo, []);
  const [hz, setHz] = useState(1);
  if (info.loading) return <p className="text-muted">Mengambil evaluasi model…</p>;
  if (info.error) return <Notice error={info.error} />;
  if (info.data.status !== "ok") return <Notice {...info.data} />;
  if (!info.data.horizons)
    return <Notice status="model_not_ready" message="Model versi lama (tanpa multi-hari). Jalankan ulang: python -m ml.train" />;

  const ev = info.data.evaluation;
  const cal = ev.rain[String(hz)].calibration;
  return (
    <div>
      <div className="mb-2 flex flex-wrap gap-2" role="group" aria-label="Pilih horizon">
        {info.data.horizons.map((h) => (
          <button
            key={h}
            onClick={() => setHz(h)}
            aria-pressed={hz === h}
            className={`rounded-full border px-3 py-1 text-sm ${
              hz === h ? "border-deep bg-deep text-white" : "border-line bg-white hover:bg-fog"
            }`}
          >
            Horizon H+{h}
          </button>
        ))}
      </div>
      <div className="overflow-x-auto rounded-md border border-line bg-white">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-line text-muted">
            <tr>
              <th className="px-3 py-2 font-medium">Tugas</th>
              <th className="px-3 py-2 font-medium">Model terpilih</th>
              <th className="px-3 py-2 font-medium">Metrik (data uji)</th>
              <th className="px-3 py-2 font-medium">Model</th>
              <th className="px-3 py-2 font-medium">Baseline</th>
              <th className="px-3 py-2 font-medium">Hasil</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {TASKS.map(([task, label, metric, higher, baseKey]) => {
              const r = ev[task][String(hz)];
              const model = (r.deployed_test ?? r.models[r.best].test)[metric];
              const base = r.baseline_test[baseKey];
              const better = higher ? model > base : model < base;
              return (
                <tr key={task}>
                  <td className="px-3 py-2">{label}</td>
                  <td className="px-3 py-2">{KIND[r.best]}</td>
                  <td className="px-3 py-2">{LABEL[metric]}</td>
                  <td className="px-3 py-2">{num(model, 3)}</td>
                  <td className="px-3 py-2">{num(base, 3)}</td>
                  <td className={`px-3 py-2 ${better ? "" : "text-warn font-medium"}`}>
                    {better ? "Lebih baik dari baseline" : "Belum mengalahkan baseline"}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      {cal && (
        <p className="mt-2 text-sm">
          Kalibrasi peluang hujan H+{hz} ({cal.method}):{" "}
          {cal.deployed === "calibrated" ? "dipakai" : "tidak dipakai (tidak memperbaiki Brier dan ECE di validasi)"}. ECE data uji{" "}
          {num(cal.test.raw.ece, 3)} sebelum, {num(cal.test.calibrated.ece, 3)} sesudah (makin rendah makin baik).
        </p>
      )}
      <p className="mt-2 text-xs text-muted">
        Data {info.data.data_range[0]} s.d. {info.data.data_range[1]}. Uji: {info.data.split.test[0]} s.d.{" "}
        {info.data.split.test[1]} ({info.data.split.test[2]} baris). Baseline: "hari target sama seperti hari ini"
        (klimatologi untuk Brier), yang makin lemah di horizon jauh, jadi mengalahkannya makin mudah; bandingkan juga
        nilai absolut antar-horizon. F1 makin tinggi makin baik; Brier dan MAE makin rendah makin baik.
        Detail lengkap ada di artifacts/metadata.json.
      </p>
    </div>
  );
}
