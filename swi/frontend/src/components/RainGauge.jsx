/** Pengukur peluang hujan: tinggi isi = peluang (0-1). */
export default function RainGauge({ value }) {
  const h = 120;
  const fill = Math.max(0, Math.min(1, value)) * h;
  return (
    <svg width="44" height={h + 4} role="img" aria-label={`Peluang hujan ${Math.round(value * 100)} persen`}>
      <rect x="2" y="2" width="40" height={h} rx="6" fill="white" stroke="var(--color-line)" strokeWidth="2" />
      <clipPath id="gauge-clip"><rect x="2" y="2" width="40" height={h} rx="6" /></clipPath>
      <rect x="2" y={2 + h - fill} width="40" height={fill} fill="var(--color-sea)" clipPath="url(#gauge-clip)" />
    </svg>
  );
}
