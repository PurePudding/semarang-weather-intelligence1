const TITLES = {
  data_unavailable: "Data belum tersedia",
  model_not_ready: "Model belum dilatih",
  bmkg_not_configured: "Pembanding BMKG belum dikonfigurasi",
  bmkg_unavailable: "Data BMKG belum tersedia",
  nowcast_unavailable: "Peringatan dini BMKG belum tersedia",
  rain_timing_unavailable: "Prakiraan jam hujan belum tersedia",
  warn: "Periksa konfigurasi",
};

/** Menampilkan status dari API sebagai pengganti angka. Tidak pernah menampilkan angka perkiraan. */
export default function Notice({ status, message, error }) {
  const title = error ? "Server tidak bisa dihubungi" : TITLES[status] ?? "Terjadi masalah";
  const body = error ?? message;
  return (
    <div role="status" className="rounded-md border border-warn/30 bg-warnbg px-4 py-3 text-warn">
      <p className="font-medium">{title}</p>
      {body && <p className="mt-1 text-sm">{body}</p>}
    </div>
  );
}
