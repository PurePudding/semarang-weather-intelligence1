import { pct, num } from "../format";
import Notice from "./Notice";

export default function Overview({ all, selected, onSelect, nowcast }) {
  const flags = nowcast?.data?.by_slug ?? {};
  if (all.loading) return <p className="text-muted">Mengambil prediksi 16 kecamatan…</p>;
  if (all.error) return <Notice error={all.error} />;

  const ok = all.data.filter((r) => r.status === "ok");
  const avg = (key) => ok.reduce((s, r) => s + r[key], 0) / ok.length;

  return (
    <div>
      {ok.length === 0 ? (
        <Notice status={all.data[0]?.status} message={all.data[0]?.message} />
      ) : (
        <p className="mb-3 text-sm text-muted">
          {ok.length} dari {all.data.length} kecamatan punya prediksi. Rata-rata peluang hujan{" "}
          <b className="text-ink">{pct(avg("rain_probability"))}</b>, suhu{" "}
          <b className="text-ink">{num(avg("temperature_c"))} °C</b>.
        </p>
      )}
      <ul className="divide-y divide-line rounded-md border border-line bg-white">
        {all.data.map((r) => (
          <li key={r.slug}>
            <button
              onClick={() => onSelect(r.slug)}
              aria-current={selected === r.slug}
              className={`flex w-full items-center justify-between gap-3 px-3 py-2 text-left text-sm hover:bg-fog ${
                selected === r.slug ? "bg-fog font-medium" : ""
              }`}
            >
              <span className="flex items-center gap-2">
                {r.kecamatan}
                {flags[r.slug]?.length > 0 && (
                  <span className="rounded bg-warnbg px-1.5 py-0.5 text-xs font-medium text-warn">Peringatan dini</span>
                )}
              </span>
              {r.status === "ok" ? (
                <span className="flex gap-3 text-muted">
                  <span>{r.category}</span>
                  <span className="w-10 text-right">{pct(r.rain_probability)}</span>
                  <span className="w-10 text-right">{num(r.temperature_c)}°</span>
                </span>
              ) : (
                <span className="text-warn">Data belum tersedia</span>
              )}
            </button>
          </li>
        ))}
      </ul>
    </div>
  );
}
