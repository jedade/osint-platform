import { Icon } from "@/components/Icon";
import { useApp } from "@/lib/AppContext";

// Floating Action Button — fixed bottom-right, always reachable on authed
// pages. Opens the global Copilot drawer. Hidden when the drawer is open
// (the drawer already has a close button — keeping the FAB visible would
// be redundant + cover the input).

export function CopilotFab() {
  const app = useApp();
  if (app.copilotOpen) return null;
  return (
    <button
      onClick={() => app.setCopilotOpen(true)}
      title="Copilot OSINTIA (⌥+I)"
      aria-label="Ouvrir le Copilot OSINTIA"
      style={{
        position: "fixed",
        right: 22,
        bottom: 22,
        zIndex: 90,
        width: 56,
        height: 56,
        borderRadius: 28,
        // Pulsy gradient so it reads as "AI surface" without being noisy.
        background:
          "linear-gradient(135deg, var(--ai) 0%, var(--human) 100%)",
        color: "#fff",
        border: "none",
        cursor: "pointer",
        display: "grid",
        placeItems: "center",
        boxShadow:
          "0 10px 24px rgba(0,0,0,0.35), 0 0 0 1px rgba(255,255,255,0.08), 0 0 0 6px var(--ai-bg)",
        transition: "transform 0.18s ease, box-shadow 0.18s ease",
      }}
      onMouseEnter={(e) => {
        (e.currentTarget as HTMLButtonElement).style.transform = "translateY(-2px) scale(1.04)";
      }}
      onMouseLeave={(e) => {
        (e.currentTarget as HTMLButtonElement).style.transform = "translateY(0) scale(1)";
      }}
    >
      <Icon name="sparkles" size={22} />
      {/* tiny "ai" tag bottom-right of the fab — Maltego-ish "I'm an AI" cue */}
      <span
        style={{
          position: "absolute",
          bottom: -2,
          right: -2,
          background: "var(--surface)",
          color: "var(--ai)",
          fontSize: 9,
          fontWeight: 700,
          padding: "2px 5px",
          borderRadius: 8,
          border: "1px solid var(--ai-border)",
          letterSpacing: "0.04em",
        }}
      >
        AI
      </span>
    </button>
  );
}
