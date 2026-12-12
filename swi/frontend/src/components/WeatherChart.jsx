import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { shortDate } from "../format";
import Notice from "./Notice";

const METRICS = {
  temp_mean: { label: "Suhu (°C)", bar: false },
  rh_mean: { label: "Kelembapan (%)", bar: false },
  precip_sum: { label: "Curah hujan (mm)", bar: true },
};

export default function WeatherChart({ recent }) {
  const [metric, setMetric] = useState("temp_mean");
  if (recent.loading) return <p className="text-muted">Mengambil data cuaca…</p>;
  if (recent.error) return <Notice error={recent.error} />;
  if (recent.data.status !== "ok") return <Notice {...recent.data} />;

  const m = METRICS[metric];
  const common = { data: recent.data.observations, margin: { top: 8, right: 8, bottom: 0, left: -12 } };
  const axes = [
    <CartesianGrid key="g" stroke="var(--color-line)" vertical={false} />,
    <XAxis key="x" dataKey="date" tickFormatter={shortDate} tick={{ fontSize: 12 }} />,
    <YAxis key="y" tick={{ fontSize: 12 }} domain={m.bar ? [0, "auto"] : ["auto", "auto"]} />,
    <Tooltip key="t" labelFormatter={shortDate} formatter={(v) => [v, m.label]} />,
  ];

  return (
    <div>
      <div className="mb-2 flex flex-wrap gap-2" role="group" aria-label="Pilih data grafik">
        {Object.entries(METRICS).map(([key, v]) => (
          <button
            key={key}
            onClick={() => setMetric(key)}
            aria-pressed={metric === key}
            className={`rounded-full border px-3 py-1 text-sm ${
              metric === key ? "border-deep bg-deep text-white" : "border-line bg-white hover:bg-fog"
            }`}
          >
            {v.label}
          </button>
        ))}
      </div>
      <div className="h-60 rounded-md border border-line bg-white p-2">
        <ResponsiveContainer width="100%" height="100%">
          {m.bar ? (
            <BarChart {...common}>{axes}<Bar dataKey={metric} fill="var(--color-sea)" radius={[3, 3, 0, 0]} /></BarChart>
          ) : (
            <LineChart {...common}>{axes}<Line dataKey={metric} stroke="var(--color-deep)" strokeWidth={2} dot={false} /></LineChart>
          )}
        </ResponsiveContainer>
      </div>
      <p className="mt-1 text-xs text-muted">14 hari terakhir. Sumber: {recent.data.source}.</p>
    </div>
  );
}
