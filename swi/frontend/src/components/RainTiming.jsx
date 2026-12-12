import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { api } from "../api";
import { duration, hourLabel, wib } from "../format";
import { useFetch } from "../useFetch";
import Notice from "./Notice";

export default function RainTiming({ slug }) {
  const rt = useFetch(() => api.rainTiming(slug), [slug]);
  if (rt.loading) return <p className="text-muted">Mengambil prakiraan jam hujan…</p>;
  if (rt.error) return <Notice error={rt.error} />;
  const d = rt.data;
  if (d.status !== "ok") return <Notice status={d.status} message={d.message} />;

  return (
    <div className="space-y-3">
      <p className="text-base font-medium">{d.summary}</p>

      {d.episodes.length > 0 && (
        <ul className="divide-y divide-line rounded-md border border-line bg-white">
          {d.episodes.map((e, i) => (
            <li key={i} className="px-3 py-2 text-sm">
              <p>
                <b>{wib(e.start)}</b> sampai <b>{wib(e.end)}</b> ({e.duration_hours} jam)
                <span className="ml-2 rounded bg-fog px-1.5 py-0.5 text-xs">
                  {e.state === "sedang" ? `sedang berlangsung, sisa ${duration(e.minutes_to_end)}` : `mulai dalam ${duration(e.minutes_to_start)}`}
                </span>
              </p>
              <p className="text-muted">
                Hujan {e.intensity}, total sekitar {e.total_mm} mm, puncak {e.peak_mm_per_hour} mm/jam
                {e.max_probability != null && <>, peluang tertinggi {e.max_probability}%</>}
              </p>
            </li>
          ))}
        </ul>
      )}

      <div className="h-44 rounded-md border border-line bg-white p-2">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={d.hourly} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
            <CartesianGrid stroke="var(--color-line)" vertical={false} />
            <XAxis dataKey="time" tickFormatter={hourLabel} tick={{ fontSize: 11 }} interval={2} />
            <YAxis tick={{ fontSize: 11 }} unit=" mm" />
            <Tooltip labelFormatter={(v) => wib(v)} formatter={(v) => [`${v} mm`, "Curah hujan"]} />
            <Bar dataKey="precip_mm" fill="var(--color-sea)" radius={[3, 3, 0, 0]} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <p className="text-xs text-muted">24 jam ke depan, per jam. {d.caveat} Sumber: {d.source}.</p>
    </div>
  );
}
