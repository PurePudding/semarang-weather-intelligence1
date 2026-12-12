const BASE = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

async function get(path) {
  const res = await fetch(BASE + path);
  if (!res.ok) throw new Error(`Server mengembalikan HTTP ${res.status}`);
  return res.json();
}

export const api = {
  kecamatan: () => get("/kecamatan"),
  predictAll: () => get("/predict"),
  recent: (slug) => get(`/weather/${slug}/recent?days=14`),
  history: (slug) => get(`/predictions/history?slug=${slug}&limit=30`),
  modelInfo: () => get("/model/info"),
  compare: (slug) => get(`/compare/${slug}`),
  nowcast: (slug) => get(`/nowcast/${slug}`),
  rainTiming: (slug) => get(`/rain-timing/${slug}`),
  nowcastAll: () => get("/nowcast"),
};
