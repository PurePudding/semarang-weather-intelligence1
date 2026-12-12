import { useEffect, useState } from "react";
import { api } from "./api";
import Detail from "./components/Detail";
import MapView from "./components/MapView";
import ModelPanel from "./components/ModelPanel";
import Notice from "./components/Notice";
import Overview from "./components/Overview";
import { useFetch } from "./useFetch";

export default function App() {
  const kec = useFetch(api.kecamatan, []);
  const all = useFetch(api.predictAll, []);
  const nowcast = useFetch(api.nowcastAll, []);
  const [slug, setSlug] = useState(null);

  useEffect(() => {
    if (!slug && kec.data?.length) setSlug(kec.data[0].slug);
  }, [kec.data, slug]);

  const selected = kec.data?.find((k) => k.slug === slug);
  const prediction = Array.isArray(all.data) ? all.data.find((r) => r.slug === slug) : undefined;

  return (
    <div className="mx-auto max-w-6xl px-4 py-6">
      <header className="mb-6 flex flex-wrap items-end justify-between gap-4 border-b border-line pb-4">
        <div>
          <h1 className="text-2xl font-semibold">Semarang Weather Intelligence</h1>
          <p className="text-muted">Prediksi cuaca berbasis machine learning untuk 16 kecamatan Kota Semarang</p>
        </div>
        <label className="text-sm">
          <span className="mb-1 block text-muted">Kecamatan</span>
          <select
            value={slug ?? ""}
            onChange={(e) => setSlug(e.target.value)}
            disabled={!kec.data}
            className="rounded-md border border-line bg-white px-3 py-2"
          >
            {kec.data?.map((k) => (
              <option key={k.slug} value={k.slug}>{k.name}</option>
            ))}
          </select>
        </label>
      </header>

      {!kec.error && (
        <section aria-labelledby="map-title" className="mb-8">
          <h2 id="map-title" className="mb-3 text-lg font-semibold">Peta persebaran cuaca</h2>
          <MapView kecamatan={kec.data} all={all} selected={slug} onSelect={setSlug} />
        </section>
      )}

      {kec.error ? (
        <Notice error={kec.error} />
      ) : (
        <main className="grid gap-8 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
          <section aria-labelledby="city-title">
            <h2 id="city-title" className="mb-3 text-lg font-semibold">Kota Semarang hari ini</h2>
            <Overview all={all} selected={slug} onSelect={setSlug} nowcast={nowcast} />
          </section>
          {slug && <Detail slug={slug} name={selected?.name ?? ""} prediction={prediction} />}
        </main>
      )}

      <section aria-labelledby="model-title" className="mt-12 border-t border-line pt-6">
        <h2 id="model-title" className="mb-3 text-lg font-semibold">Evaluasi model</h2>
        <ModelPanel />
      </section>

      <footer className="mt-10 text-xs text-muted">
        Data cuaca: Open-Meteo.com. Resolusi data kasar, sehingga perbedaan antar-kecamatan bisa kecil.
      </footer>
    </div>
  );
}
