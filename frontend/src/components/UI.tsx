// Small UI primitives shared by every screen.
import type { CSSProperties, ReactNode } from "react";

export interface CardProps {
  title?: ReactNode;
  subtitle?: ReactNode;
  actions?: ReactNode;
  children?: ReactNode;
  className?: string;
  style?: CSSProperties;
}

export function Card({ title, subtitle, actions, children, className = "", style }: CardProps) {
  return (
    <div className={`card ${className}`} style={style}>
      {(title || actions) && (
        <div className="card-header">
          {title && (
            <div>
              <div className="card-title">{title}</div>
              {subtitle && <div className="card-subtitle">{subtitle}</div>}
            </div>
          )}
          {actions && <div className="card-actions">{actions}</div>}
        </div>
      )}
      {children}
    </div>
  );
}

export type PillVariant = "default" | "ai" | "human" | "critical" | "warning" | "success";

export interface PillProps {
  children: ReactNode;
  variant?: PillVariant;
  dot?: boolean;
  className?: string;
}

export function Pill({ children, variant = "default", dot = false, className = "" }: PillProps) {
  return <span className={`pill ${variant} ${dot ? "dot" : ""} ${className}`}>{children}</span>;
}

export interface SparklineProps {
  values?: number[];
  color?: string;
  w?: number;
  h?: number;
}

export function Sparkline({
  values = [3, 5, 4, 6, 5, 8, 7, 9, 8, 10, 9, 11],
  color = "var(--text-faint)",
  w = 70,
  h = 28,
}: SparklineProps) {
  const max = Math.max(...values);
  const min = Math.min(...values);
  const range = max - min || 1;
  const step = w / (values.length - 1);
  const path = values
    .map((v, i) => {
      const x = i * step;
      const y = h - ((v - min) / range) * (h - 4) - 2;
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    })
    .join(" ");
  return (
    <svg className="spark" width={w} height={h} style={{ color }}>
      <path d={path} />
    </svg>
  );
}

export interface AiBadgeProps {
  children?: ReactNode;
  active?: boolean;
  style?: CSSProperties;
}

export function AiBadge({ children = "IA", active = false, style }: AiBadgeProps) {
  return (
    <span className="pill ai" style={style}>
      <span
        className={`ai-avatar sm ${active ? "active" : ""}`}
        style={{ width: 14, height: 14, fontSize: 8, marginRight: 2 }}
      >
        AI
      </span>
      {children}
    </span>
  );
}

export function Cite({ src }: { src: string }) {
  return (
    <span className="cite" title={`Source: ${src}`}>
      {src}
    </span>
  );
}

export type Severity = "critical" | "warning" | "info" | "success" | "neutral";

export function SevDot({ sev }: { sev: Severity }) {
  return <span className={`sev ${sev}`} />;
}

export function sevLabel(sev: Severity): string {
  const map: Record<Severity, string> = {
    critical: "Critique",
    warning: "Avert.",
    info: "Info",
    success: "OK",
    neutral: "–",
  };
  return map[sev] ?? sev;
}