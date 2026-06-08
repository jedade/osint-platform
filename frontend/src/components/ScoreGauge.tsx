import type { ScoreGrade } from "@/types/api";

// Pure visual — a circular gauge with the score in the middle and the grade
// below. Used in 3 places: rapport IA header, dashboard tile, target detail.
//
// No animation deliberately — these are persisted scores, not live metrics.
// Re-rendering them with a transition would suggest they're changing in
// real-time, which they aren't (only a new scan moves them).

export interface ScoreGaugeProps {
  total: number; // 0..100
  grade: ScoreGrade;
  size?: number; // px diameter
  label?: string; // shown below the grade, e.g. "Score sécurité"
}

export function ScoreGauge({ total, grade, size = 110, label }: ScoreGaugeProps) {
  const stroke = Math.max(6, Math.round(size / 14));
  const r = (size - stroke) / 2;
  const cx = size / 2;
  const cy = size / 2;
  const circumference = 2 * Math.PI * r;
  const offset = circumference * (1 - Math.max(0, Math.min(100, total)) / 100);
  const color = scoreColor(total);

  return (
    <div style={{ display: "inline-flex", flexDirection: "column", alignItems: "center", gap: 4 }}>
      <div style={{ position: "relative", width: size, height: size }}>
        <svg width={size} height={size} style={{ transform: "rotate(-90deg)" }}>
          {/* track */}
          <circle
            cx={cx} cy={cy} r={r} fill="none"
            stroke="var(--border-subtle)" strokeWidth={stroke}
          />
          {/* fill */}
          <circle
            cx={cx} cy={cy} r={r} fill="none"
            stroke={color} strokeWidth={stroke}
            strokeDasharray={circumference} strokeDashoffset={offset}
            strokeLinecap="round"
          />
        </svg>
        <div
          style={{
            position: "absolute", inset: 0, display: "flex",
            flexDirection: "column", alignItems: "center", justifyContent: "center",
            lineHeight: 1,
          }}
        >
          <div className="tabular" style={{ fontSize: Math.round(size * 0.28), fontWeight: 600, color }}>
            {total}
          </div>
          <div className="faint" style={{ fontSize: 10, marginTop: 2 }}>/100</div>
        </div>
      </div>
      <div
        style={{
          fontSize: 12,
          fontWeight: 600,
          color,
          padding: "2px 8px",
          borderRadius: 4,
          border: `1px solid ${color}`,
          background: "transparent",
        }}
      >
        {grade}
      </div>
      {label && (
        <div className="faint" style={{ fontSize: 11, marginTop: 2, textAlign: "center" }}>
          {label}
        </div>
      )}
    </div>
  );
}

export function scoreColor(total: number): string {
  if (total >= 85) return "var(--success)";
  if (total >= 60) return "var(--info, var(--human))";
  if (total >= 40) return "var(--warning)";
  return "var(--danger)";
}

// Tiny inline trend chart — N points → polyline. No tooltips, no axes —
// keeps the dashboard tile honest about "this is a glance, not a chart".
export function ScoreTrend({
  values, width = 100, height = 28,
}: { values: number[]; width?: number; height?: number }) {
  if (values.length < 2) {
    return <div style={{ width, height, fontSize: 10 }} className="faint">historique trop court</div>;
  }
  const min = 0;
  const max = 100;
  const xStep = width / (values.length - 1);
  const points = values
    .map((v, i) => `${i * xStep},${height - ((v - min) / (max - min)) * height}`)
    .join(" ");
  const last = values[values.length - 1];
  const color = scoreColor(last);
  return (
    <svg width={width} height={height} style={{ display: "block" }}>
      <polyline
        fill="none"
        stroke={color}
        strokeWidth={1.5}
        strokeLinejoin="round"
        strokeLinecap="round"
        points={points}
      />
    </svg>
  );
}
