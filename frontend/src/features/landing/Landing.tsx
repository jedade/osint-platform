import { useEffect, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Icon, type IconName } from "@/components/Icon";
import { Pill, Cite } from "@/components/UI";
import { useApp } from "@/lib/AppContext";
import { ENGINE_CATEGORIES, type EngineCategory } from "@/lib/mock-data";
import { isOnLand } from "@/lib/continents";

export function Landing() {
  return (
    <div className="landing-root">
      <LandingNav />
      <LandingHero />
      <LiveStrip />
      <LandingProblem />
      <LandingEngines />
      <LandingAiShowcase />
      <LandingHowItWorks />
      <LandingComparison />
      <LandingApi />
      <LandingPricing />
      <LandingTrust />
      <LandingFinalCTA />
      <LandingFooter />
      <ScrollUpButton />
    </div>
  );
}

// ---------------------------- scroll-up ---------------------------------

function ScrollUpButton() {
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    function onScroll() { setVisible(window.scrollY > 500); }
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  function up() {
    const startY = window.scrollY;
    const duration = 700;
    let start: number | null = null;
    function step(ts: number) {
      if (start == null) start = ts;
      const t = Math.min(1, (ts - start) / duration);
      const eased = 1 - Math.pow(1 - t, 3);
      window.scrollTo(0, startY * (1 - eased));
      if (t < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  return (
    <button className={`scroll-up ${visible ? "visible" : ""}`} onClick={up} aria-label="Remonter en haut">
      <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round">
        <path d="M12 19V5M5 12l7-7 7 7" />
      </svg>
    </button>
  );
}

// ---------------------------- nav ---------------------------------------

function LandingNav() {
  const app = useApp();
  const t = app.t.nav;
  const nav = useNavigate();
  const [active, setActive] = useState("hero");

  useEffect(() => {
    const sections = ["hero", "engines", "ai", "how", "compare", "pricing", "trust"];
    function onScroll() {
      const y = window.scrollY + 120;
      let current = "hero";
      for (const id of sections) {
        const el = document.getElementById(id);
        if (el && el.offsetTop <= y) current = id;
      }
      setActive(current);
    }
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  function scrollTo(id: string) {
    const el = document.getElementById(id);
    if (!el) return;
    const target = Math.max(0, el.offsetTop - 70);
    const startY = window.scrollY;
    const diff = target - startY;
    const duration = 600;
    let start: number | null = null;
    function step(ts: number) {
      if (start == null) start = ts;
      const tt = Math.min(1, (ts - start) / duration);
      const eased = 1 - Math.pow(1 - tt, 3);
      window.scrollTo(0, startY + diff * eased);
      if (tt < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  // External targets live at the api-gateway (Scalar UI is the recommended one).
  const API_DOCS_URL = "/api/scalar";

  const links = [
    { id: "engines", label: t.product },
    { id: "engines", label: t.engines },
    { id: "ai", label: t.ai },
    { id: "trust", label: t.selfHost },
    { id: "pricing", label: t.pricing },
    { id: "docs", label: t.docs, external: true, href: API_DOCS_URL },
    { id: "trust", label: t.about },
  ];

  return (
    <header className="ln-nav">
      <div className="ln-nav-inner">
        <a className="ln-brand" onClick={() => scrollTo("hero")} style={{ cursor: "pointer" }}>
          <div className="brand-mark" />
          <span>OSINT<span className="ln-accent-ai">IA</span></span>
        </a>
        <nav className="ln-links">
          {links.map((l, i) => (
            <a
              key={i}
              className={active === l.id ? "active" : ""}
              href={l.external && "href" in l ? (l as { href: string }).href : undefined}
              target={l.external ? "_blank" : undefined}
              rel={l.external ? "noopener noreferrer" : undefined}
              onClick={(e) => {
                if (l.external) return; // let the browser handle external nav
                e.preventDefault();
                scrollTo(l.id);
              }}
              style={{ cursor: "pointer" }}
            >
              {l.label}
            </a>
          ))}
        </nav>
        <div className="ln-nav-actions">
          <button
            className="icon-btn ln-icon-btn"
            onClick={() => app.setLang(app.lang === "fr" ? "en" : "fr")}
            title="Language"
          >
            <span style={{ fontFamily: "var(--font-mono)", fontSize: 11, fontWeight: 600 }}>
              {app.lang.toUpperCase()}
            </span>
          </button>
          <button className="icon-btn ln-icon-btn" onClick={app.toggleTheme} title="Theme">
            <Icon name={app.theme === "dark" ? "sun" : "moon"} size={14} />
          </button>
          <a className="ln-link-btn" onClick={() => nav("/login")} style={{ cursor: "pointer" }}>
            {t.signIn}
          </a>
          <a
            className="ln-primary-btn ln-sm"
            onClick={() => nav("/register")}
            style={{ cursor: "pointer" }}
          >
            {t.start} <Icon name="chev-right" size={12} />
          </a>
        </div>
      </div>
    </header>
  );
}

// ---------------------------- hero --------------------------------------

function LandingHero() {
  const app = useApp();
  const t = app.t.hero;
  const nav = useNavigate();
  return (
    <section id="hero" className="ln-hero">
      <div className="ln-hero-bg">
        <div className="ln-grid-overlay" />
      </div>

      <div className="ln-hero-inner">
        <div className="ln-hero-text">
          <div className="ln-eyebrow">
            <span className="ln-dot-pulse" />
            <span className="ln-mono">{t.eyebrow1}</span> <span className="ln-eyebrow-sep">·</span>
            <span>{t.eyebrow2}</span> <span className="ln-eyebrow-sep">·</span>
            <span>{t.eyebrow3}</span>
          </div>

          <h1 className="ln-hero-h1">
            {t.h1Line1}<br />
            <em className="ln-italic-accent">{t.h1Accent}</em><br />
            <span className="ln-h1-quiet">{t.h1Quiet}</span>
          </h1>

          <p className="ln-hero-lede">{t.lede}</p>

          <div className="ln-hero-ctas">
            <a className="ln-primary-btn ln-lg" onClick={() => nav("/register")} style={{ cursor: "pointer" }}>
              {t.ctaStart} <Icon name="chev-right" size={14} />
            </a>
            <a className="ln-ghost-btn ln-lg" style={{ cursor: "pointer" }}>
              <Icon name="play" size={12} /> {t.ctaDemo}
            </a>
          </div>

          <div className="ln-hero-meta">
            <span><Icon name="check" size={12} /> {t.metaOss}</span>
            <span><Icon name="check" size={12} /> {t.metaSoc}</span>
            <span><Icon name="check" size={12} /> {t.metaCard}</span>
          </div>
        </div>

        <div className="ln-hero-visual">
          <Globe />
        </div>
      </div>

      <div className="ln-customers">
        <div className="ln-customers-label">{t.customers}</div>
        <div className="ln-customers-logos">
          {["NORTHWIND.cti", "helios·pentest", "CERT-régional", "Le Monde Inv.", "Atlas Security", "Citadelle / SOC"].map((l) => (
            <div key={l} className="ln-logo">{l}</div>
          ))}
        </div>
      </div>
    </section>
  );
}

// ---------------------------- globe -------------------------------------

interface SourceNode {
  lat: number;
  lng: number;
  label: string;
  g: SVGGElement;
  glow: SVGCircleElement;
  dot: SVGCircleElement;
  textEl: SVGTextElement;
  arc: SVGPathElement;
}

function Globe() {
  const dotsRef = useRef<SVGGElement>(null);
  const arcsRef = useRef<SVGGElement>(null);
  const sourcesRef = useRef<SVGGElement>(null);

  useEffect(() => {
    const R = 200;
    const NS = "http://www.w3.org/2000/svg";

    const dots: { lat: number; lng: number; el: SVGCircleElement; accent: boolean }[] = [];
    const STEP = 6;
    for (let lat = -75; lat <= 78; lat += STEP) {
      const lngStep = STEP / Math.max(0.22, Math.cos((lat * Math.PI) / 180));
      for (let lng = -180; lng <= 180; lng += lngStep) {
        if (isOnLand(lat, lng)) {
          const el = document.createElementNS(NS, "circle");
          const accent = dots.length % 11 === 0;
          el.setAttribute("r", accent ? "1.4" : "1.1");
          el.setAttribute("fill", accent ? "oklch(0.78 0.13 195)" : "oklch(0.72 0.04 240)");
          dotsRef.current?.appendChild(el);
          dots.push({ lat, lng, el, accent });
        }
      }
    }

    const sourcesSeed = [
      { lat: 37.7, lng: -122.4, label: "crt.sh" },
      { lat: 40.7, lng: -74,    label: "Shodan" },
      { lat: 45.5, lng: -73.6,  label: "BGP-Mtl" },
      { lat: 51.5, lng: -0.1,   label: "urlscan" },
      { lat: 50.1, lng: 8.7,    label: "CT logs" },
      { lat: 48.8, lng: 2.3,    label: "OVH/RIPE" },
      { lat: 59.3, lng: 18.1,   label: "Censys" },
      { lat: 52.2, lng: 4.9,    label: "AMS-IX" },
      { lat: 41.0, lng: 28.9,   label: "TR-CERT" },
      { lat: 55.7, lng: 37.6,   label: "PhishTank" },
      { lat: 35.7, lng: 139.7,  label: "JPCERT" },
      { lat: 1.3,  lng: 103.8,  label: "APNIC" },
      { lat: 22.3, lng: 114.2,  label: "HKCERT" },
      { lat: -33.9,lng: 151.2,  label: "AusCERT" },
      { lat: -23.5,lng: -46.6,  label: "BR-BGP" },
      { lat: 19.4, lng: -99.1,  label: "MX-NIC" },
      { lat: -34.6,lng: -58.4,  label: "AR-BGP" },
      { lat: 25.2, lng: 55.3,   label: "AE-CERT" },
      { lat: -1.3, lng: 36.8,   label: "AfriNIC" },
      { lat: -26.2,lng: 28.0,   label: "ZA-BGP" },
      { lat: 28.6, lng: 77.2,   label: "IN-CERT" },
      { lat: 39.9, lng: 116.4,  label: "CN-CERT" },
    ];

    const srcEls: SourceNode[] = sourcesSeed.map((s) => {
      const g = document.createElementNS(NS, "g");
      const glow = document.createElementNS(NS, "circle");
      glow.setAttribute("fill", "url(#aiSourceGlow)");
      const dot = document.createElementNS(NS, "circle");
      dot.setAttribute("fill", "var(--ai)");
      const textEl = document.createElementNS(NS, "text");
      textEl.setAttribute("font-size", "6.5");
      textEl.setAttribute("font-family", "Geist Mono, monospace");
      textEl.setAttribute("fill", "oklch(0.94 0.01 240)");
      textEl.textContent = s.label;
      g.appendChild(glow); g.appendChild(dot); g.appendChild(textEl);
      sourcesRef.current?.appendChild(g);

      const arc = document.createElementNS(NS, "path");
      arc.setAttribute("stroke", "var(--ai)");
      arc.setAttribute("stroke-width", "0.8");
      arc.setAttribute("fill", "none");
      arc.setAttribute("stroke-dasharray", "2 3");
      arc.setAttribute("class", "ln-arc-dash");
      arcsRef.current?.appendChild(arc);

      return { ...s, g, glow, dot, textEl, arc };
    });

    let raf = 0;
    let rotation = 0;
    let last = performance.now();
    let lastFrame = 0;

    function project(lat: number, lng: number) {
      const phi = (lat * Math.PI) / 180;
      const theta = ((lng + rotation) * Math.PI) / 180;
      const cosPhi = Math.cos(phi);
      return {
        x: R * cosPhi * Math.sin(theta),
        y: -R * Math.sin(phi),
        z: R * cosPhi * Math.cos(theta),
      };
    }

    function tick(now: number) {
      raf = requestAnimationFrame(tick);
      if (now - lastFrame < 33) return;
      const dt = now - last;
      last = now;
      lastFrame = now;
      rotation += dt * 0.01;

      for (let i = 0; i < dots.length; i++) {
        const d = dots[i];
        const p = project(d.lat, d.lng);
        if (p.z > 0) {
          const scale = p.z / R;
          d.el.setAttribute("cx", p.x.toFixed(1));
          d.el.setAttribute("cy", p.y.toFixed(1));
          d.el.setAttribute("opacity", (0.18 + scale * 0.55).toFixed(2));
        } else if (d.el.getAttribute("opacity") !== "0") {
          d.el.setAttribute("opacity", "0");
        }
      }

      for (let i = 0; i < srcEls.length; i++) {
        const s = srcEls[i];
        const p = project(s.lat, s.lng);
        if (p.z > 0) {
          const scale = Math.max(0.3, p.z / R);
          s.glow.setAttribute("cx", p.x.toFixed(1));
          s.glow.setAttribute("cy", p.y.toFixed(1));
          s.glow.setAttribute("r", (8 * scale).toFixed(1));
          s.glow.setAttribute("opacity", "0.8");

          s.dot.setAttribute("cx", p.x.toFixed(1));
          s.dot.setAttribute("cy", p.y.toFixed(1));
          s.dot.setAttribute("r", (2.4 * scale).toFixed(1));
          s.dot.setAttribute("opacity", "1");

          if (p.z > 130) {
            s.textEl.setAttribute("x", (p.x + 5).toFixed(1));
            s.textEl.setAttribute("y", (p.y - 6).toFixed(1));
            s.textEl.setAttribute("opacity", (0.85 * scale).toFixed(2));
          } else {
            s.textEl.setAttribute("opacity", "0");
          }

          const cx = p.x * 0.4;
          const cy = p.y * 0.4 - 40;
          s.arc.setAttribute("d", `M ${p.x.toFixed(1)} ${p.y.toFixed(1)} Q ${cx.toFixed(1)} ${cy.toFixed(1)} 0 0`);
          s.arc.setAttribute("opacity", (0.55 * scale).toFixed(2));
        } else {
          s.glow.setAttribute("opacity", "0");
          s.dot.setAttribute("opacity", "0");
          s.textEl.setAttribute("opacity", "0");
          s.arc.setAttribute("opacity", "0");
        }
      }
    }
    raf = requestAnimationFrame(tick);

    return () => {
      cancelAnimationFrame(raf);
      if (dotsRef.current) dotsRef.current.innerHTML = "";
      if (arcsRef.current) arcsRef.current.innerHTML = "";
      if (sourcesRef.current) sourcesRef.current.innerHTML = "";
    };
  }, []);

  return (
    <div className="ln-globe-wrap">
      <svg viewBox="-280 -280 560 560" className="ln-globe-svg">
        <defs>
          <radialGradient id="sphereGlow" cx="35%" cy="32%">
            <stop offset="0%" stopColor="oklch(0.45 0.10 240 / 0.40)" />
            <stop offset="55%" stopColor="oklch(0.30 0.06 220 / 0.10)" />
            <stop offset="100%" stopColor="oklch(0.20 0.04 240 / 0.0)" />
          </radialGradient>
          <radialGradient id="sphereFill" cx="38%" cy="32%">
            <stop offset="0%" stopColor="oklch(0.24 0.03 240)" />
            <stop offset="80%" stopColor="oklch(0.16 0.02 240)" />
            <stop offset="100%" stopColor="oklch(0.14 0.02 240)" />
          </radialGradient>
          <radialGradient id="aiSourceGlow">
            <stop offset="0%" stopColor="var(--ai)" stopOpacity="0.7" />
            <stop offset="100%" stopColor="var(--ai)" stopOpacity="0" />
          </radialGradient>
          <radialGradient id="hubGlow">
            <stop offset="0%" stopColor="var(--ai)" stopOpacity="0.5" />
            <stop offset="100%" stopColor="var(--ai)" stopOpacity="0" />
          </radialGradient>
        </defs>

        <circle r="270" fill="url(#sphereGlow)" />
        <circle r="200" fill="url(#sphereFill)" stroke="oklch(0.40 0.05 220 / 0.5)" strokeWidth="0.5" />

        {[-60, -30, 0, 30, 60].map((lat) => {
          const RR = 200;
          const ry = RR * Math.cos((lat * Math.PI) / 180) * 0.12;
          const cy = -RR * Math.sin((lat * Math.PI) / 180);
          return (
            <ellipse
              key={`lat-${lat}`}
              cx="0"
              cy={cy}
              rx={RR * Math.cos((lat * Math.PI) / 180)}
              ry={ry}
              fill="none"
              stroke="oklch(0.45 0.05 220)"
              strokeWidth="0.3"
              opacity="0.35"
            />
          );
        })}

        <g ref={dotsRef} />
        <g ref={arcsRef} />
        <g ref={sourcesRef} />

        <g>
          <circle r="26" fill="url(#hubGlow)" />
          <circle r="10" fill="var(--ai)" opacity="0.22" />
          <circle r="5.5" fill="var(--ai)" className="ln-hub-pulse" />
          <circle r="2" fill="var(--ai-fg)" opacity="0.95" />
        </g>

        <ellipse rx="252" ry="48" fill="none" stroke="oklch(0.50 0.10 200 / 0.18)" strokeWidth="0.6" strokeDasharray="3 6" />
        <ellipse rx="248" ry="248" fill="none" stroke="oklch(0.45 0.08 200 / 0.12)" strokeWidth="0.4" />
      </svg>

      <div className="ln-chip ln-chip-1"><Icon name="shield" size={11} /> Certificat émis · acme.com</div>
      <div className="ln-chip ln-chip-2"><Icon name="leak" size={11} /> AWS key exposée · GitHub</div>
      <div className="ln-chip ln-chip-3"><Icon name="globe" size={11} /> 42 sous-domaines · crt.sh</div>
      <div className="ln-chip ln-chip-4"><Icon name="alert" size={11} /> Typosquat · 4 h</div>
    </div>
  );
}

// ---------------------------- live strip --------------------------------

function LiveStrip() {
  const app = useApp();
  const items: { icon: IconName; text: string; tag: string }[] = [
    { icon: "shield", text: "Nouveau wildcard cert *.acme.com", tag: "CT logs" },
    { icon: "leak", text: "AWS key détectée dans 3 commits publics", tag: "GitHub" },
    { icon: "globe", text: "Sous-domaine staging-old.acme.com (Apache 2.2.15)", tag: "crt.sh" },
    { icon: "alert", text: "Typosquat acrne.com enregistré il y a 4 j", tag: "CT streams" },
    { icon: "plug", text: "Port 8080 ouvert · Tomcat 9.0.62 · CVE-2022-25762", tag: "Shodan" },
    { icon: "mail", text: "DMARC en p=none — risque de spoofing", tag: "DNS TXT" },
    { icon: "browser", text: "jQuery 1.12.4 détecté (14 CVE)", tag: "Wappalyzer" },
    { icon: "pulse", text: "Bucket S3 public acme-backups", tag: "GrayhatWarfare" },
  ];
  return (
    <div className="ln-strip">
      <div className="ln-strip-label">
        <span className="ln-dot-pulse" />
        {app.t.hero.live}
      </div>
      <div className="ln-strip-track">
        {[...items, ...items].map((it, i) => (
          <div key={i} className="ln-strip-item">
            <Icon name={it.icon} size={12} />
            <span>{it.text}</span>
            <span className="ln-strip-tag">{it.tag}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

// ---------------------------- problem -----------------------------------

function LandingProblem() {
  return (
    <section id="problem" className="ln-section ln-problem">
      <SectionEyebrow num="01" label="Le problème" />
      <h2 className="ln-h2">
        L'OSINT moderne est <em className="ln-italic-accent">fragile</em>,<br />
        <span className="ln-h2-quiet">dispersé et indigeste.</span>
      </h2>
      <div className="ln-problem-grid">
        <ProblemCard
          num="❶"
          title="Outils dispersés"
          body="Vous enchaînez crt.sh, Shodan, urlscan, SecurityTrails, GitHub à la main. Chaque outil a son format. La corrélation se fait dans un notebook."
        />
        <ProblemCard
          num="❷"
          title="Mort silencieuse"
          body="Quand une API tierce change ou disparaît, toute votre chaîne s'effondre. Pas de fallback. Pas d'observabilité. Vous l'apprenez à la prochaine recherche."
        />
        <ProblemCard
          num="❸"
          title="Rapports superficiels"
          body="Soit liste brute indigeste, soit rapport IA hallucinatoire. Jamais ancré sur les traces réelles. Impossible à auditer en interne ou en client."
        />
      </div>
    </section>
  );
}

function ProblemCard({ num, title, body }: { num: string; title: string; body: string }) {
  return (
    <div className="ln-problem-card">
      <div className="ln-problem-num">{num}</div>
      <h3 className="ln-problem-title">{title}</h3>
      <p className="ln-problem-body">{body}</p>
    </div>
  );
}

// ---------------------------- engines bento -----------------------------

function LandingEngines() {
  return (
    <section id="engines" className="ln-section ln-engines">
      <SectionEyebrow num="02" label="Les 47 moteurs" />
      <div className="ln-section-head">
        <h2 className="ln-h2">
          47 moteurs.<br />
          <em className="ln-italic-accent">Une seule plateforme.</em>
        </h2>
        <p className="ln-section-sub">
          Chaque moteur agrège plusieurs sources passives, déduplique et normalise. L'IA orchestre.
        </p>
      </div>

      <div className="ln-bento">
        <div className="ln-bento-big">
          <div className="ln-bento-tag">le plus utilisé</div>
          <h3 className="ln-bento-title">Subdomain Discovery</h3>
          <p className="ln-bento-body">
            Croise CT logs · crt.sh · SecurityTrails · VirusTotal pour énumérer
            tous les sous-domaines découverts publiquement — sans bruteforce, sans DNS query active.
          </p>
          <div className="ln-bento-stats">
            <div><span className="ln-bento-stat">42</span><span className="ln-bento-stat-l">avg./scan</span></div>
            <div><span className="ln-bento-stat">4</span><span className="ln-bento-stat-l">sources</span></div>
            <div><span className="ln-bento-stat">~3s</span><span className="ln-bento-stat-l">latence</span></div>
          </div>
        </div>

        <BentoCard cat={ENGINE_CATEGORIES[1]} />
        <BentoCard cat={ENGINE_CATEGORIES[2]} />
        <BentoCard cat={ENGINE_CATEGORIES[5]} />
        <BentoCard cat={ENGINE_CATEGORIES[6]} />
        <BentoCard cat={ENGINE_CATEGORIES[4]} />
        <BentoCard cat={ENGINE_CATEGORIES[7]} />

        <div className="ln-bento-wide">
          <div>
            <h3 className="ln-bento-title">Vous voulez en ajouter ?</h3>
            <p className="ln-bento-body">Le SDK plugin est public. Écrivez un moteur en 50 lignes, il s'orchestre comme les autres.</p>
          </div>
          <a className="ln-ghost-btn">Lire le SDK <Icon name="external" size={12} /></a>
        </div>
      </div>
    </section>
  );
}

function BentoCard({ cat }: { cat: EngineCategory }) {
  return (
    <div className="ln-bento-card">
      <Icon name={cat.icon as IconName} size={20} className="ln-bento-icon" />
      <h3 className="ln-bento-title-sm">{cat.name}</h3>
      <div className="ln-bento-count">{cat.engines.length} moteurs</div>
      <div className="ln-bento-tools">
        {cat.engines.slice(0, 3).map((e) => (
          <div key={e.id}>· {e.name}</div>
        ))}
        {cat.engines.length > 3 && <div className="ln-bento-more">+ {cat.engines.length - 3} autres</div>}
      </div>
    </div>
  );
}

// ---------------------------- ai showcase -------------------------------

function LandingAiShowcase() {
  return (
    <section id="ai" className="ln-section ln-ai-showcase">
      <SectionEyebrow num="03" label="L'IA coéquipier" />
      <div className="ln-section-head">
        <h2 className="ln-h2">
          Une IA qui <em className="ln-italic-accent">cite ses sources.</em><br />
          <span className="ln-h2-quiet">Toujours.</span>
        </h2>
        <p className="ln-section-sub">
          Chaque phrase d'un rapport ou d'un échange porte ses <span className="cite">Cite#42</span> cliquables.
          L'IA agrège, hiérarchise, propose des pivots — mais n'invente jamais.
        </p>
      </div>

      <div className="ln-ai-split">
        <div className="ln-ai-card">
          <div className="ln-ai-card-head">
            <div className="ai-avatar active">AI</div>
            <div>
              <div className="ln-ai-card-title">Copilot · acme.com</div>
              <div className="ln-ai-card-sub">conversation contextuelle</div>
            </div>
            <div className="ai-thinking" style={{ marginLeft: "auto" }}>
              <span /><span /><span />
            </div>
          </div>
          <div className="ln-ai-card-body">
            <div className="ln-msg-user">
              <span>Pourquoi le score de risque est-il monté de 56 à 72 cette semaine ?</span>
            </div>
            <div className="ln-msg-ai">
              <div className="ai-avatar">AI</div>
              <div>
                <p>Trois changements expliquent cette hausse :</p>
                <ul>
                  <li>Un sous-domaine oublié <span className="mono">staging-old.acme.com</span> détecté <Cite src="CT#42" /></li>
                  <li>Une clé AWS active dans un commit GitHub public <Cite src="Leak#A12" /></li>
                  <li>Un domaine typosquat enregistré il y a 4 jours <Cite src="Typo#3" /></li>
                </ul>
                <p>La contribution la plus forte vient de la clé AWS. Je prépare un brief DevOps ?</p>
              </div>
            </div>
          </div>
        </div>

        <div className="ln-ai-card ln-ai-report">
          <div className="ln-ai-card-head">
            <Icon name="report" size={16} />
            <div>
              <div className="ln-ai-card-title">Rapport généré</div>
              <div className="ln-ai-card-sub">Synthèse 187 findings · 312 sources</div>
            </div>
            <Pill variant="ai" dot>v3.2</Pill>
          </div>
          <div className="ln-ai-card-body">
            <h4 className="ln-rep-h">Résumé exécutif</h4>
            <p>
              L'analyse passive d'<b>acme.com</b> révèle une surface d'attaque élargie par
              <span className="ai-hl"> trois changements survenus dans les 7 derniers jours</span>.
              Le score de risque passe de 56 à <b style={{ color: "var(--critical)" }}>72/100</b>.
            </p>
            <h4 className="ln-rep-h">Constats critiques · 3</h4>
            <p>
              <b>1.</b> Sous-domaine <span className="mono ai-hl">staging-old.acme.com</span> oublié depuis 2019,
              Apache 2.2.15 · 14 CVE connues <Cite src="Sub#42" /><Cite src="Shodan#11" />.
            </p>
            <p>
              <b>2.</b> Clé AWS <span className="mono">AKIA...</span> dans commit public <Cite src="Leak#A12" />.
              <em>Invalidation immédiate recommandée.</em>
            </p>
          </div>
        </div>
      </div>

      <div className="ln-ai-three">
        <FeatureBox icon="sparkles" title="KPI Analyzer" body="Une IA spécialisée par KPI agrège les sorties des moteurs contributeurs en sortie structurée et validée." />
        <FeatureBox icon="report" title="Rapport narratif" body="Résumé exécutif, constats hiérarchisés, recommandations. Chaque phrase porte ses citations cliquables." />
        <FeatureBox icon="cmd" title="Copilot conversationnel" body="Drawer latéral persistant (⌥+I). Demandez 'compare', 'résume', 'suggère 3 pivots' — l'IA répond ancrée." />
      </div>
    </section>
  );
}

function FeatureBox({ icon, title, body }: { icon: IconName; title: string; body: string }) {
  return (
    <div className="ln-feature-box">
      <div className="ln-feature-icon"><Icon name={icon} size={18} /></div>
      <h3 className="ln-feature-title">{title}</h3>
      <p className="ln-feature-body">{body}</p>
    </div>
  );
}

// ---------------------------- how it works ------------------------------

function LandingHowItWorks() {
  return (
    <section id="how" className="ln-section ln-how">
      <SectionEyebrow num="04" label="Comment ça marche" />
      <h2 className="ln-h2 ln-center">
        Trois étapes,<br />
        <em className="ln-italic-accent">aucun ping.</em>
      </h2>

      <div className="ln-steps">
        <Step n="01" title="Vous désignez une cible" body="Domaine, IP, email, organisation. OSINTIA détermine automatiquement les moteurs pertinents." accent="human" tag="HUMAIN" />
        <Step n="02" title="47 moteurs travaillent en parallèle" body="Sources passives uniquement (DNS public, CT logs, archives, Shodan, GitHub). Chaque résultat est tracé." accent="human" tag="ORCHESTRATEUR" />
        <Step n="03" title="L'IA agrège et rédige" body="KPI Analyzers + rapport narratif + copilot. Chaque phrase cite ses sources. Vous validez." accent="ai" tag="IA" />
      </div>
    </section>
  );
}

function Step({ n, title, body, accent, tag }: { n: string; title: string; body: string; accent: string; tag: string }) {
  return (
    <div className={`ln-step ${accent}`}>
      <div className="ln-step-head">
        <span className="ln-step-num">{n}</span>
        <span className={`ln-step-tag ${accent}`}>{tag}</span>
      </div>
      <h3 className="ln-step-title">{title}</h3>
      <p className="ln-step-body">{body}</p>
    </div>
  );
}

// ---------------------------- comparison --------------------------------

function LandingComparison() {
  const rows: { f: string; osi: boolean | string; them: boolean | string }[] = [
    { f: "Moteurs OSINT intégrés", osi: "47", them: "1-3" },
    { f: "Sources passives uniquement", osi: true, them: "mixte" },
    { f: "IA ancrée sur sources", osi: true, them: false },
    { f: "Rapport narratif auto", osi: true, them: false },
    { f: "Graphe d'entités", osi: true, them: "partiel" },
    { f: "Diff entre scans", osi: true, them: false },
    { f: "Self-host (AGPL)", osi: true, them: "rare" },
    { f: "API REST + Webhooks", osi: true, them: "partiel" },
    { f: "Multi-tenant + RBAC", osi: true, them: false },
  ];
  return (
    <section id="compare" className="ln-section ln-compare">
      <SectionEyebrow num="05" label="Comparaison" />
      <h2 className="ln-h2">
        Pourquoi pas <em className="ln-italic-accent">Shodan</em>,<br />
        <em className="ln-italic-accent">Maltego</em> ou <em className="ln-italic-accent">recon-ng</em> directement ?
      </h2>
      <p className="ln-section-sub" style={{ maxWidth: 660 }}>
        Parce qu'il faut les trois — plus 44 autres — et un coéquipier qui sait croiser, ranger et écrire.
      </p>
      <div className="ln-compare-table">
        <div className="ln-compare-row ln-compare-head">
          <div></div>
          <div className="ln-compare-osi">OSINTIA</div>
          <div>Outils séparés</div>
        </div>
        {rows.map((r, i) => (
          <div key={i} className="ln-compare-row">
            <div className="ln-compare-f">{r.f}</div>
            <div className="ln-compare-osi"><CompareCell v={r.osi} /></div>
            <div><CompareCell v={r.them} /></div>
          </div>
        ))}
      </div>
    </section>
  );
}

function CompareCell({ v }: { v: boolean | string }) {
  if (v === true) return <span className="ln-yes"><Icon name="check" size={13} /></span>;
  if (v === false) return <span className="ln-no"><Icon name="x" size={13} /></span>;
  return <span className="ln-partial">{v}</span>;
}

// ---------------------------- api & integrations ------------------------

function LandingApi() {
  // Section promoting the REST API as a first-class product. The Scalar UI,
  // the OpenAPI spec and the JWKS endpoint are reachable from the same host
  // the SPA is served from — no separate developer portal.
  return (
    <section id="api" className="ln-section ln-api">
      <SectionEyebrow num="06" label="API & intégrations" />
      <h2 className="ln-h2 ln-center">
        Branchez OSINTIA à <em className="ln-italic-accent">vos outils</em>.
      </h2>
      <p className="ln-lede ln-center" style={{ maxWidth: 680, margin: "16px auto 32px" }}>
        Toute la plateforme est exposée via une API REST documentée OpenAPI 3.1.
        JWT RS256, JWKS publié, rate limits, audit log — la même surface
        sécurisée que la SPA utilise. Idéale pour SOAR, SIEM, ticketing, ETL ou
        votre propre frontend.
      </p>

      <div
        className="ln-pricing-grid"
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
          gap: 16,
          marginBottom: 28,
        }}
      >
        <ApiCard
          title="Documentation interactive"
          desc="Scalar UI — explorer + tester chaque endpoint, dans votre navigateur."
          cta="Ouvrir Scalar"
          href="/api/scalar"
        />
        <ApiCard
          title="Spec OpenAPI 3.1"
          desc="Pour générer un SDK dans votre langage ou importer dans Postman/Bruno."
          cta="Télécharger openapi.json"
          href="/api/openapi.json"
        />
        <ApiCard
          title="JWKS public"
          desc="Validez les JWT signés par OSINTIA depuis votre backend."
          cta="Voir /.well-known/jwks.json"
          href="/.well-known/jwks.json"
        />
        <ApiCard
          title="Swagger UI"
          desc="L'UI classique, persistence des tokens, try-it-out activé."
          cta="Ouvrir Swagger"
          href="/api/docs"
        />
      </div>

      <div
        style={{
          display: "flex",
          justifyContent: "center",
          gap: 12,
          flexWrap: "wrap",
          fontSize: 13,
          color: "var(--text-faint)",
        }}
      >
        <span>📘 OWASP API Top 10 2023</span>
        <span>·</span>
        <span>🔐 NIST AAL2</span>
        <span>·</span>
        <span>🧾 Audit hash-chain SHA-256</span>
        <span>·</span>
        <span>⚡ Rate-limited par défaut</span>
      </div>
    </section>
  );
}

function ApiCard({
  title, desc, cta, href,
}: { title: string; desc: string; cta: string; href: string }) {
  return (
    <div
      className="ln-api-card"
      style={{
        padding: 22,
        border: "1px solid var(--border-subtle)",
        borderRadius: "var(--r-lg)",
        background: "var(--bg-elev)",
        display: "flex",
        flexDirection: "column",
        gap: 10,
      }}
    >
      <h3 style={{ margin: 0, fontSize: 15, fontWeight: 600 }}>{title}</h3>
      <p style={{ margin: 0, fontSize: 13, color: "var(--text-faint)", lineHeight: 1.5, flex: 1 }}>
        {desc}
      </p>
      <a
        className="ln-primary-btn ln-sm"
        href={href}
        target="_blank"
        rel="noopener noreferrer"
        style={{ alignSelf: "flex-start", marginTop: 6 }}
      >
        {cta} <Icon name="chev-right" size={12} />
      </a>
    </div>
  );
}

// ---------------------------- pricing -----------------------------------

function LandingPricing() {
  return (
    <section id="pricing" className="ln-section ln-pricing">
      <SectionEyebrow num="06" label="Tarifs" />
      <h2 className="ln-h2 ln-center">
        Open source d'abord.<br />
        <em className="ln-italic-accent">Payez si vous voulez le cloud.</em>
      </h2>

      <div className="ln-pricing-grid">
        <PriceCard
          name="Community"
          price="Gratuit"
          tag="self-host · AGPL"
          desc="Pour les chercheurs, les CTI individuels, les passionnés."
          features={["47 moteurs OSINT", "Self-host illimité", "API complète", "1 organisation", "Support communautaire"]}
          cta="Cloner sur GitHub"
        />
        <PriceCard
          name="Team"
          price="49 €"
          period="/ utilisateur / mois"
          tag="cloud · recommandé"
          highlight
          desc="Pour les équipes sécu et SOC qui veulent du run sans gérer l'infra."
          features={["Tout Community +", "Cloud managé", "500 scans / mois inclus", "Copilot IA · 5k crédits", "SSO + RBAC", "Audit logs immuables", "Support email <24h"]}
          cta="Démarrer (14 jours gratuits)"
        />
        <PriceCard
          name="Enterprise"
          price="Sur mesure"
          tag="cloud ou dédié"
          desc="Pour les grands comptes : SSO SAML, contrat MSA, SLA, intégrations sur-mesure."
          features={["Tout Team +", "SLA 99.9%", "Région dédiée", "SAML / SCIM", "DPA + GDPR", "CSM dédié", "Support 24/7"]}
          cta="Parler à un expert"
        />
      </div>
    </section>
  );
}

interface PriceCardProps {
  name: string; price: string; period?: string; tag: string;
  desc: string; features: string[]; cta: string; highlight?: boolean;
}

function PriceCard({ name, price, period, tag, desc, features, cta, highlight }: PriceCardProps) {
  const nav = useNavigate();
  return (
    <div className={`ln-price-card ${highlight ? "ln-highlight" : ""}`}>
      {highlight && <div className="ln-price-badge">Recommandé</div>}
      <div className="ln-price-tag">{tag}</div>
      <h3 className="ln-price-name">{name}</h3>
      <div className="ln-price">
        <span className="ln-price-amount">{price}</span>
        {period && <span className="ln-price-period">{period}</span>}
      </div>
      <p className="ln-price-desc">{desc}</p>
      <ul className="ln-price-features">
        {features.map((f) => (
          <li key={f}><Icon name="check" size={12} />{f}</li>
        ))}
      </ul>
      <a
        onClick={() => nav("/register")}
        className={highlight ? "ln-primary-btn" : "ln-ghost-btn"}
        style={{ width: "100%", justifyContent: "center", marginTop: 12, cursor: "pointer" }}
      >
        {cta}
      </a>
    </div>
  );
}

// ---------------------------- trust -------------------------------------

function LandingTrust() {
  return (
    <section id="trust" className="ln-section ln-trust">
      <div className="ln-trust-inner">
        <SectionEyebrow num="07" label="Conformité & sécurité" />
        <h2 className="ln-h2">
          Construit pour <em className="ln-italic-accent">passer les audits</em>.
        </h2>
        <p className="ln-section-sub" style={{ maxWidth: 580 }}>
          OSINTIA respecte les standards de référence : OWASP ASVS 5.0 niveau 2,
          NIST SP 800-63B-4 AAL2, OWASP API Top 10 2023. Vous pouvez l'auditer ligne par ligne.
        </p>
        <div className="ln-trust-grid">
          {[
            { t: "OWASP ASVS 5.0", s: "Niveau 2 · vérifié" },
            { t: "NIST 800-63B-4", s: "AAL2 · authentification" },
            { t: "OWASP API Top 10", s: "2023 · couvert" },
            { t: "GDPR / RGPD", s: "data minimization" },
            { t: "AGPL-3.0", s: "code core ouvert" },
            { t: "SBOM CycloneDX", s: "à chaque release" },
            { t: "Trivy + Semgrep", s: "CI bloquante" },
            { t: "Audit logs", s: "append-only · hash chain" },
          ].map((b) => (
            <div key={b.t} className="ln-trust-badge">
              <div className="ln-trust-badge-mark"><Icon name="check" size={12} /></div>
              <div>
                <div className="ln-trust-badge-t">{b.t}</div>
                <div className="ln-trust-badge-s">{b.s}</div>
              </div>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

// ---------------------------- final CTA ---------------------------------

function LandingFinalCTA() {
  const nav = useNavigate();
  return (
    <section className="ln-section ln-cta">
      <div className="ln-cta-inner">
        <h2 className="ln-cta-h">
          Prêt à <em className="ln-italic-accent">commencer</em><br />
          votre première investigation ?
        </h2>
        <p className="ln-cta-sub">
          14 jours gratuits sur le cloud. Sinon, clonez le repo et lancez tout en local.
        </p>
        <div className="ln-hero-ctas" style={{ justifyContent: "center" }}>
          <a className="ln-primary-btn ln-lg" onClick={() => nav("/register")} style={{ cursor: "pointer" }}>
            Démarrer maintenant <Icon name="chev-right" size={14} />
          </a>
          <a className="ln-ghost-btn ln-lg" style={{ cursor: "pointer" }}>
            Voir sur GitHub <Icon name="external" size={12} />
          </a>
        </div>
      </div>
    </section>
  );
}

// ---------------------------- footer ------------------------------------

function LandingFooter() {
  return (
    <footer className="ln-footer">
      <div className="ln-footer-inner">
        <div className="ln-footer-brand">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <div className="brand-mark" />
            <span style={{ fontWeight: 600, letterSpacing: "-0.02em", fontSize: 16 }}>
              OSINT<span className="ln-accent-ai">IA</span>
            </span>
          </div>
          <p style={{ marginTop: 14, fontSize: 13, color: "var(--text-faint)", lineHeight: 1.55, maxWidth: 280 }}>
            La plateforme OSINT avec coéquipier IA. Sources passives, citations partout, open source.
          </p>
        </div>
        <FooterCol
          title="Produit"
          items={[
            { label: "Fonctionnalités" },
            { label: "47 moteurs" },
            { label: "IA coéquipier" },
            { label: "Self-host" },
            { label: "Roadmap" },
          ]}
        />
        <FooterCol
          title="Ressources"
          items={[
            { label: "Documentation", href: "/api/scalar", external: true },
            { label: "API reference", href: "/api/scalar", external: true },
            { label: "OpenAPI spec", href: "/api/openapi.json", external: true },
            { label: "Swagger UI", href: "/api/docs", external: true },
            { label: "ReDoc", href: "/api/redoc", external: true },
          ]}
        />
        <FooterCol
          title="Entreprise"
          items={[
            { label: "À propos" },
            { label: "Sécurité" },
            { label: "Conformité" },
            { label: "Carrières" },
            { label: "Contact" },
          ]}
        />
        <FooterCol
          title="Légal"
          items={[
            { label: "Mentions légales" },
            { label: "CGV" },
            { label: "Politique de confidentialité" },
            { label: "DPA" },
            { label: "Licence AGPL" },
          ]}
        />
      </div>
      <div className="ln-footer-bottom">
        <div>© 2026 OSINTIA — Sources passives uniquement</div>
        <div className="ln-footer-tags">
          <span className="ln-mono">v1.0.0</span>
          <span>·</span>
          <span>Status : <span style={{ color: "var(--success)" }}>● tous systèmes opérationnels</span></span>
        </div>
      </div>
    </footer>
  );
}

interface FooterItem {
  label: string;
  href?: string;
  external?: boolean;
}

function FooterCol({ title, items }: { title: string; items: FooterItem[] }) {
  return (
    <div>
      <div className="ln-footer-col-t">{title}</div>
      {items.map((i) => (
        <a
          key={i.label}
          className="ln-footer-link"
          href={i.href}
          target={i.external ? "_blank" : undefined}
          rel={i.external ? "noopener noreferrer" : undefined}
        >
          {i.label}
        </a>
      ))}
    </div>
  );
}

function SectionEyebrow({ num, label }: { num: string; label: string }) {
  return (
    <div className="ln-section-eyebrow">
      <span className="ln-section-num">{num}</span>
      <span className="ln-section-line" />
      <span className="ln-section-label">{label}</span>
    </div>
  );
}