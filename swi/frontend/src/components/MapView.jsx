import { useState } from "react";
import { CircleMarker, MapContainer, TileLayer, Tooltip } from "react-leaflet";
import "leaflet/dist/leaflet.css";
import { num, pct } from "../format";
import Notice from "./Notice";

// Domain warna TETAP (bukan min-max data) agar perbedaan kecil tidak tampak dilebih-lebihkan.
const METRICS = {
  rain: { label: "Peluang hujan", get: (r) => r.rain_probability, domain: [0, 1], fmt: pct, lo: [219, 233, 238], hi: [29, 78, 107] },
  temp: { label: "Suhu", get: (r) => r.temperature_c, domain: [24, 34], fmt: (v) => `${num(v)} °C`, lo: [251, 241, 217], hi: [183, 121, 31] },
  rh: { label: "Kelembapan", get: (r) => r.humidity_pct, domain: [50, 100], fmt: (v) => `${Math.round(v)}%`, lo: [219, 233, 238], hi: [29, 78, 107] },
};

const mix = (m, v) => {
  const t = Math.max(0, Math.min(1, (v - m.domain[0]) / (m.domain[1] - m.domain[0])));
  return `rgb(${m.lo.map((a, i) => Math.round(a + (m.hi[i] - a) * t)).join(",")})`;
};

export default function MapView({ kecamatan, all, selected, onSelect }) {
  const [metric, setMetric] = useState("rain");
  if (!kecamatan) return null;
  if (all.error) return <Notice error={all.error} />;

  const m = METRICS[metric];
  const bySlug = Object.fromEntries((Array.isArray(all.data) ? all.data : []).map((r) => [r.slug, r]));
  const gradient = `linear-gradient(to right, rgb(${m.lo}), rgb(${m.hi}))`;

  return (
    <div>
      <div className="mb-2 flex flex-wrap items-center gap-2" role="group" aria-label="Pilih data peta">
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
        <span className="ml-auto flex items-center gap-2 text-xs text-muted">
          {m.fmt(m.domain[0])}
          <span className="h-2 w-28 rounded" style={{ background: gradient }} />
          {m.fmt(m.domain[1])}
        </span>
      </div>
      <div className="h-[420px] overflow-hidden rounded-md border border-line">
        <MapContainer center={[-7.0, 110.41]} zoom={11} scrollWheelZoom={false} className="h-full w-full">
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          {kecamatan.map((k) => {
            const r = bySlug[k.slug];
            const ok = r?.status === "ok";
            return (
              <CircleMarker
                key={k.slug}
                center={[k.latitude, k.longitude]}
                radius={16}
                pathOptions={{
                  fillColor: ok ? mix(m, m.get(r)) : "#cbd5d5",
                  fillOpacity: 0.85,
                  color: selected === k.slug ? "#14262b" : "#ffffff",
                  weight: selected === k.slug ? 3 : 1.5,
                  dashArray: ok ? undefined : "3",
                }}
                eventHandlers={{ click: () => onSelect(k.slug) }}
              >
                <Tooltip>
                  <b>{k.name}</b>
                  <br />
                  {ok ? `${r.category}, ${m.label.toLowerCase()} ${m.fmt(m.get(r))}` : all.loading ? "Mengambil prediksi…" : "Data belum tersedia"}
                </Tooltip>
              </CircleMarker>
            );
          })}
        </MapContainer>
      </div>
      <p className="mt-1 text-xs text-muted">
        Lingkaran abu-abu putus-putus berarti data belum tersedia. Titik memakai koordinat perkiraan, dan data sumber
        beresolusi kasar sehingga warna antar-kecamatan bisa hampir sama.
      </p>
    </div>
  );
}
