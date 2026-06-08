// Splash loader + top transition progress bar. Replays the design prototype's
// loader.jsx 1:1 — only the global registration was dropped (now exported).
import { useEffect, useState } from "react";

export function SplashLoader({ onDone }: { onDone: () => void }) {
  const [phase, setPhase] = useState(0); // 0=in, 1=progress, 2=out

  useEffect(() => {
    const t1 = setTimeout(() => setPhase(1), 80);
    const t2 = setTimeout(() => setPhase(2), 1400);
    const t3 = setTimeout(() => onDone(), 1900);
    return () => {
      clearTimeout(t1);
      clearTimeout(t2);
      clearTimeout(t3);
    };
  }, [onDone]);

  return (
    <div className={`splash splash-${phase}`}>
      <div className="splash-bg" />
      <div className="splash-inner">
        <div className="splash-logo">
          <div className="splash-mark-wrap">
            <div className="brand-mark splash-brand-mark" />
            <svg className="splash-ring" viewBox="0 0 100 100">
              <circle cx="50" cy="50" r="44" fill="none" stroke="var(--border-subtle)" strokeWidth="1.5" />
              <circle
                cx="50" cy="50" r="44" fill="none"
                stroke="url(#splashRing)" strokeWidth="2.5"
                strokeDasharray="276" strokeDashoffset="276"
                strokeLinecap="round" pathLength={276}
                className="splash-arc"
                transform="rotate(-90 50 50)"
              />
              <defs>
                <linearGradient id="splashRing" x1="0" y1="0" x2="1" y2="1">
                  <stop offset="0%" stopColor="oklch(0.68 0.16 245)" />
                  <stop offset="100%" stopColor="oklch(0.78 0.13 195)" />
                </linearGradient>
              </defs>
            </svg>
          </div>
          <div className="splash-name">
            OSINT<span className="splash-ai">IA</span>
          </div>
        </div>
        <div className="splash-tag">Investigation OSINT · Coéquipier IA</div>
        <div className="splash-bar">
          <div className="splash-bar-fill" />
        </div>
      </div>
    </div>
  );
}

export function TopProgress({ active }: { active: boolean }) {
  return (
    <div className={`top-prog ${active ? "on" : ""}`}>
      <div className="top-prog-bar" />
    </div>
  );
}