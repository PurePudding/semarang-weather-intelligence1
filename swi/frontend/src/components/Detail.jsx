import { api } from "../api";
import { longDate, num, pct } from "../format";
import { useFetch } from "../useFetch";
import BmkgCompare from "./BmkgCompare";
import Forecast from "./Forecast";
import NowcastAlerts from "./NowcastAlerts";
import RainTiming from "./RainTiming";
import History from "./History";
import Notice from "./Notice";
import RainGauge from "./RainGauge";
import WeatherChart from "./WeatherChart";

export default function Detail({ slug, name, prediction }) {
  const recent = useFetch(() => api.recent(slug), [slug]);
  const hist = useFetch(() => api.history(slug), [slug, prediction]);

  return (
    <div className="space-y-8">
      <section aria-labelledby="pred-title">
        <h2 id="pred-title" className="mb-3 text-lg font-semibold">Prediksi {name}</h2>
        {!prediction ? (
          <p className="text-muted">Menunggu prediksi…</p>
        ) : prediction.status !== "ok" ? (
          <Notice {...prediction} />
        ) : (
          <>
          <div className="rounded-md border border-line bg-white p-5">
            <div className="flex items-start justify-between gap-6">
              <div>
                <p className="text-sm text-muted">{longDate(prediction.target_date)}</p>
                <p className="mt-1 text-3xl font-semibold">{prediction.category}</p>
                <dl className="mt-4 flex gap-8">
                  <div>
                    <dt className="text-sm text-muted">Suhu rata-rata</dt>
                    <dd className="text-2xl font-medium">{num(prediction.temperature_c)} °C</dd>
                  </div>
                  <div>
                    <dt className="text-sm text-muted">Kelembapan</dt>
                    <dd className="text-2xl font-medium">{Math.round(prediction.humidity_pct)}%</dd>
                  </div>
                </dl>
              </div>
              <div className="flex items-end gap-3">
                <div className="text-right">
                  <p className="text-4xl font-semibold text-deep">{pct(prediction.rain_probability)}</p>
                  <p className="text-sm text-muted">peluang hujan</p>
                </div>
                <RainGauge value={prediction.rain_probability} />
              </div>
            </div>
            <ul className="mt-5 space-y-1">
              {Object.entries(prediction.category_probabilities).map(([k, v]) => (
                <li key={k} className="flex items-center gap-3 text-sm">
                  <span className="w-28 text-muted">{k}</span>
                  <span className="h-2 flex-1 rounded bg-fog">
                    <span className="block h-2 rounded bg-sea" style={{ width: pct(v) }} />
                  </span>
                  <span className="w-10 text-right">{pct(v)}</span>
                </li>
              ))}
            </ul>
            <p className="mt-4 text-xs text-muted">
              Berdasarkan data sampai {prediction.last_observed_date}. Model {prediction.model_version}. Lihat
              evaluasi model di bagian bawah sebelum mengandalkan angka ini.
            </p>
          </div>
          <Forecast items={prediction.forecasts} />
          </>
        )}
      </section>

      <section aria-labelledby="timing-title">
        <h2 id="timing-title" className="mb-3 text-lg font-semibold">Perkiraan jam hujan</h2>
        <RainTiming slug={slug} />
      </section>

      <section aria-labelledby="nowcast-title">
        <h2 id="nowcast-title" className="mb-3 text-lg font-semibold">Peringatan dini BMKG</h2>
        <NowcastAlerts slug={slug} name={name} />
      </section>

      <section aria-labelledby="bmkg-title">
        <h2 id="bmkg-title" className="mb-3 text-lg font-semibold">Pembanding BMKG</h2>
        <BmkgCompare slug={slug} />
      </section>

      <section aria-labelledby="chart-title">
        <h2 id="chart-title" className="mb-3 text-lg font-semibold">Perubahan cuaca</h2>
        <WeatherChart recent={recent} />
      </section>

      <section aria-labelledby="hist-title">
        <h2 id="hist-title" className="mb-3 text-lg font-semibold">Riwayat prediksi</h2>
        <History hist={hist} />
      </section>
    </div>
  );
}
