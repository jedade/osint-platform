import { useEffect, useState, type CSSProperties } from "react";
import { useNavigate } from "react-router-dom";
import { Icon } from "@/components/Icon";
import { useApp } from "@/lib/AppContext";
import { useAuthStore } from "@/lib/auth";

interface TourStep {
  title: string;
  body: string;
  bullets?: string[];
  selector?: string;
  placement?: "left" | "right" | "center" | "bottom";
}

interface Spotlight {
  x: number; y: number; w: number; h: number;
}

export type TourExit = "completed" | "skipped" | "never_again";

export interface OnboardingTourProps {
  // Called when the user reaches the last step and clicks "Let's go", OR
  // clicks "Don't show again", OR closes the tour. The exit reason lets the
  // host decide whether to POST /onboarding/complete-step (persistent dismiss)
  // or just close the overlay (session-only dismiss).
  onDone?: (exit: TourExit) => void;
}

export function OnboardingTour({ onDone }: OnboardingTourProps) {
  const app = useApp();
  const nav = useNavigate();
  const isEn = app.lang === "en";
  const [step, setStep] = useState(0);
  const [spot, setSpot] = useState<Spotlight | null>(null);

  // Greet the actual signed-in user, not "Léa" forever. Falls back to a
  // generic name when `me` hasn't landed yet (rare — tour fires post-login).
  const me = useAuthStore((s) => s.me);
  const firstName = (me?.user?.full_name?.split(/\s+/).filter(Boolean)[0])
    ?? (isEn ? "there" : "à toi");

  // Inject the first name into the welcome step. Mutating an outer array
  // would corrupt subsequent renders, so we map to a fresh list each render.
  const baseSteps = isEn ? STEPS_EN : STEPS_FR;
  const steps = baseSteps.map((s, i) =>
    i === 0
      ? {
          ...s,
          title: isEn
            ? `Welcome to OSINTIA, ${firstName}.`
            : `Bienvenue chez OSINTIA, ${firstName}.`,
        }
      : s,
  );
  const current = steps[step];

  useEffect(() => {
    if (!current?.selector) {
      setSpot(null);
      return;
    }
    function update() {
      const el = current.selector ? document.querySelector(current.selector) : null;
      if (el) {
        const r = el.getBoundingClientRect();
        setSpot({ x: r.left, y: r.top, w: r.width, h: r.height });
      } else {
        setSpot(null);
      }
    }
    update();
    window.addEventListener("resize", update);
    const t = setInterval(update, 200);
    return () => {
      window.removeEventListener("resize", update);
      clearInterval(t);
    };
  }, [step, current?.selector]);

  function exit(reason: TourExit) {
    if (onDone) onDone(reason);
    else nav("/dashboard", { replace: true });
  }
  function next() {
    if (step < steps.length - 1) setStep(step + 1);
    else exit("completed");
  }
  function prev() { if (step > 0) setStep(step - 1); }

  const tipPos: CSSProperties = spot
    ? computeTipPosition(spot, current?.placement)
    : { left: "50%", top: "50%", transform: "translate(-50%, -50%)" };

  return (
    <div className="onb-overlay" role="dialog">
      <svg className="onb-backdrop" width="100%" height="100%">
        <defs>
          <mask id="onb-mask">
            <rect width="100%" height="100%" fill="white" />
            {spot && (
              <rect x={spot.x - 8} y={spot.y - 8} width={spot.w + 16} height={spot.h + 16} rx="10" fill="black" />
            )}
          </mask>
        </defs>
        <rect width="100%" height="100%" fill="rgba(0,0,0,0.62)" mask={spot ? "url(#onb-mask)" : undefined} />
        {spot && (
          <rect
            x={spot.x - 8} y={spot.y - 8}
            width={spot.w + 16} height={spot.h + 16}
            rx="10" fill="none" stroke="var(--ai)" strokeWidth="2" strokeDasharray="6 4"
            className="onb-spot-stroke"
          />
        )}
      </svg>

      <div className="onb-tip" style={tipPos}>
        <div className="onb-step">
          <Icon name="sparkles" size={11} style={{ color: "var(--ai)" }} />
          {isEn ? "Tour" : "Visite guidée"} ·{" "}
          <span className="mono">{step + 1}/{steps.length}</span>
        </div>
        <h3 className="onb-title">{current.title}</h3>
        <p className="onb-body">{current.body}</p>

        {current.bullets && (
          <ul className="onb-bullets">
            {current.bullets.map((b, i) => (
              <li key={i}>{b}</li>
            ))}
          </ul>
        )}

        <div className="onb-progress">
          {steps.map((_, i) => (
            <span key={i} className={`onb-dot ${i === step ? "on" : ""} ${i < step ? "past" : ""}`} />
          ))}
        </div>

        <div className="onb-actions">
          <div style={{ display: "flex", gap: 6 }}>
            <button className="btn ghost sm" onClick={() => exit("skipped")}>
              {isEn ? "Skip this time" : "Plus tard"}
            </button>
            <button
              className="btn ghost sm"
              onClick={() => exit("never_again")}
              title={isEn ? "Mark as done so it never reappears" : "Marquer comme terminé"}
            >
              {isEn ? "Don't show again" : "Ne plus afficher"}
            </button>
          </div>
          <div style={{ display: "flex", gap: 6 }}>
            {step > 0 && (
              <button className="btn sm" onClick={prev}>
                {isEn ? "Back" : "Retour"}
              </button>
            )}
            <button className="btn primary sm" onClick={next}>
              {step === steps.length - 1
                ? isEn ? "Let's go" : "C'est parti"
                : isEn ? "Next" : "Suivant"}
              <Icon name="chev-right" size={11} />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

function computeTipPosition(spot: Spotlight, placement: TourStep["placement"] = undefined): CSSProperties {
  const tipW = 360;
  const tipH = 240;
  const margin = 16;
  const center = spot.x + spot.w / 2;
  const isLeftHalf = spot.x + spot.w / 2 < window.innerWidth / 2;
  const verticalSpace = window.innerHeight - (spot.y + spot.h);

  if (placement === "center" || (!spot.x && !spot.y)) {
    return { left: "50%", top: "50%", transform: "translate(-50%, -50%)" };
  }
  if (placement === "right" || (isLeftHalf && spot.x + spot.w + tipW + margin < window.innerWidth)) {
    return { left: spot.x + spot.w + margin, top: Math.max(20, spot.y) };
  }
  if (placement === "left" || spot.x - tipW - margin > 0) {
    return { left: spot.x - tipW - margin, top: Math.max(20, spot.y) };
  }
  if (verticalSpace > tipH + margin) {
    return {
      left: Math.max(20, Math.min(window.innerWidth - tipW - 20, center - tipW / 2)),
      top: spot.y + spot.h + margin,
    };
  }
  return {
    left: Math.max(20, Math.min(window.innerWidth - tipW - 20, center - tipW / 2)),
    top: Math.max(20, spot.y - tipH - margin),
  };
}

const STEPS_FR: TourStep[] = [
  {
    title: "Bienvenue chez OSINTIA.",
    body: "Une visite express en 6 étapes pour t'orienter. L'IA est ta coéquipière — elle bosse en arrière-plan et t'assiste à chaque écran.",
    bullets: ["Moteurs OSINT 100% passifs", "Rapports narratifs ancrés sur sources", "Copilot IA accessible partout"],
    placement: "center",
  },
  {
    title: "La navigation principale",
    body: "Toutes tes investigations partent d'ici : cibles, scans actifs, rapports IA, graphe d'entités, inventaire. Le badge rouge signale les scans en cours.",
    selector: ".sidebar .nav",
    placement: "right",
  },
  {
    title: "Lance ton premier scan",
    body: "Choisis une cible (domaine, IP, email) et OSINTIA orchestre les moteurs activés en parallèle.",
    selector: ".nav-item:nth-child(3)",
    placement: "right",
  },
  {
    title: "Ton coéquipier IA",
    body: "Le copilot IA t'accompagne partout. Demande-lui de comparer deux scans, de résumer un rapport, ou de suggérer 3 pivots d'investigation.",
    selector: ".icon-btn.ai-trigger, .topbar-actions",
    placement: "left",
  },
  {
    title: "Toggle langue & thème",
    body: "FR/EN à la volée, sombre/clair selon ton humeur ou la lumière. Toutes les sessions persistent ton choix.",
    selector: ".topbar-actions",
    placement: "left",
  },
  {
    title: "Recherche universelle",
    body: "Tape ⌘K (ou Ctrl+K) où tu veux : tu retrouves cibles, findings, certificats, sous-domaines. L'IA suggère des actions contextuelles.",
    selector: ".topbar-search",
    placement: "bottom",
  },
];

const STEPS_EN: TourStep[] = [
  {
    title: "Welcome to OSINTIA.",
    body: "A 6-step quick tour to get you started. The AI is your teammate — it works in the background and assists you on every screen.",
    bullets: ["Fully passive OSINT engines", "Narrative reports anchored in sources", "AI copilot available everywhere"],
    placement: "center",
  },
  {
    title: "Main navigation",
    body: "All investigations start here: targets, active scans, AI reports, entity graph, inventory. The red badge signals running scans.",
    selector: ".sidebar .nav",
    placement: "right",
  },
  {
    title: "Launch your first scan",
    body: "Pick a target (domain, IP, email), a profile (Quick / Standard / Deep), and OSINTIA orchestrates the 47 engines in parallel. ETA ~3 min.",
    selector: ".nav-item:nth-child(3)",
    placement: "right",
  },
  {
    title: "Your AI teammate",
    body: "The AI copilot is with you everywhere. Ask it to compare two scans, summarize a report, or suggest 3 pivots.",
    selector: ".icon-btn.ai-trigger, .topbar-actions",
    placement: "left",
  },
  {
    title: "Language & theme toggle",
    body: "FR/EN on the fly, dark/light depending on your mood or lighting. All sessions persist your choice.",
    selector: ".topbar-actions",
    placement: "left",
  },
  {
    title: "Universal search",
    body: "Press ⌘K (or Ctrl+K) anywhere: find targets, findings, certificates, subdomains. AI suggests contextual actions.",
    selector: ".topbar-search",
    placement: "bottom",
  },
];