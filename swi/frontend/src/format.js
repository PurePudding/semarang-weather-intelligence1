export const num = (v, d = 1) => Number(v).toLocaleString("id-ID", { maximumFractionDigits: d, minimumFractionDigits: d });
export const pct = (v) => `${Math.round(v * 100)}%`;
export const longDate = (iso) =>
  new Date(iso + "T00:00:00").toLocaleDateString("id-ID", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
export const shortDate = (iso) => iso.slice(8, 10) + "/" + iso.slice(5, 7);
export const dayLabel = (iso) =>
  new Date(iso + "T00:00:00").toLocaleDateString("id-ID", { weekday: "short", day: "numeric", month: "short" });
export const wib = (iso) =>
  iso
    ? new Date(iso).toLocaleString("id-ID", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "Asia/Jakarta" }) + " WIB"
    : "-";
export const duration = (min) => (min >= 60 ? `${Math.floor(min / 60)} jam ${min % 60} mnt` : `${min} mnt`);
export const hourLabel = (iso) =>
  new Date(iso).toLocaleTimeString("id-ID", { hour: "2-digit", hour12: false, timeZone: "Asia/Jakarta" });
