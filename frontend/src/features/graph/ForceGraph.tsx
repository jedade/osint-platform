import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type PointerEvent as ReactPointerEvent,
  type WheelEvent as ReactWheelEvent,
} from "react";
import {
  DEFAULT_PARAMS,
  settle,
  tick,
  type ForceEdge,
  type ForceNode,
} from "@/features/graph/forceLayout";

// Maltego-style force-directed graph.
// Self-contained: no react-force-graph / d3 / vis-network. The simulation
// runs in requestAnimationFrame, positions are written to refs and pushed
// to React state on each frame for the SVG to re-render.
//
// Interactions:
//   - Pointer-drag on a node = pins + drags that node (sim continues for others)
//   - Pointer-drag on empty space = pan
//   - Wheel = zoom around cursor
//   - Hover = highlight (CSS via state)
//   - Click node = onSelect callback
//   - Double-click node = re-launch the simulation (un-pin + nudge)

export interface GraphNodeInput {
  id: string;
  label: string;
  type: string;          // "root" | "ip" | "mx" | "ns" | "cname" | "txt"
  color: string;
  // Optional weight for visual node radius (default 1).
  weight?: number;
}

export interface GraphEdgeInput {
  source: string;
  target: string;
  color: string;
}

interface Props {
  nodes: GraphNodeInput[];
  edges: GraphEdgeInput[];
  width?: number;
  height?: number;
  onSelect?: (nodeId: string) => void;
}

export function ForceGraph({
  nodes: nodeInputs,
  edges: edgeInputs,
  width = 720,
  height = 540,
  onSelect,
}: Props) {
  // --- Sim state lives in refs (mutated 60×/s, never triggers React)
  const simNodes = useRef<ForceNode[]>([]);
  const simEdges = useRef<ForceEdge[]>([]);
  // Bumped each frame to force a re-render. Cheaper than copying arrays.
  const [tickCounter, setTickCounter] = useState(0);

  // --- Pan + zoom ---
  const [view, setView] = useState({ tx: 0, ty: 0, k: 1 });

  // --- Dragging ---
  const dragRef = useRef<{ id: string | null; offX: number; offY: number }>({
    id: null, offX: 0, offY: 0,
  });
  const panRef = useRef<{ active: boolean; startX: number; startY: number; tx0: number; ty0: number }>({
    active: false, startX: 0, startY: 0, tx0: 0, ty0: 0,
  });
  const [hovered, setHovered] = useState<string | null>(null);

  // --- Build / rebuild sim when inputs change ---
  // Keep positions for nodes that survive (avoids re-shuffling every render).
  useEffect(() => {
    const prevById = new Map(simNodes.current.map((n) => [n.id, n]));
    const next: ForceNode[] = nodeInputs.map((n, i) => {
      const prev = prevById.get(n.id);
      if (prev) return prev;
      // Random ring-ish starting position so first frame isn't all at origin.
      const angle = (i / Math.max(1, nodeInputs.length)) * Math.PI * 2;
      const r = 120 + Math.random() * 40;
      return {
        id: n.id,
        x: Math.cos(angle) * r,
        y: Math.sin(angle) * r,
        vx: 0, vy: 0,
        fx: n.type === "root" ? 0 : null,
        fy: n.type === "root" ? 0 : null,
        mass: n.type === "root" ? 5 : 1,
      };
    });
    simNodes.current = next;
    simEdges.current = edgeInputs.map((e) => ({ source: e.source, target: e.target }));
    // Run a few ticks synchronously so the first paint is already organised.
    settle(simNodes.current, simEdges.current, DEFAULT_PARAMS, 150);
    setTickCounter((c) => c + 1);
  }, [nodeInputs, edgeInputs]);

  // --- Animation loop: tick + bump counter ---
  useEffect(() => {
    let raf = 0;
    let running = true;
    function loop() {
      if (!running) return;
      tick(simNodes.current, simEdges.current, DEFAULT_PARAMS);
      setTickCounter((c) => (c + 1) % 1_000_000);
      raf = requestAnimationFrame(loop);
    }
    raf = requestAnimationFrame(loop);
    return () => { running = false; cancelAnimationFrame(raf); };
  }, []);

  // --- Coordinate transforms (screen <-> world) ---
  const svgRef = useRef<SVGSVGElement | null>(null);
  const screenToWorld = useCallback((sx: number, sy: number): { x: number; y: number } => {
    const svg = svgRef.current;
    if (!svg) return { x: 0, y: 0 };
    const rect = svg.getBoundingClientRect();
    // viewBox is centered at (0,0) with size (width, height), then we apply view.
    const vx = (sx - rect.left) / rect.width * width - width / 2;
    const vy = (sy - rect.top) / rect.height * height - height / 2;
    // Reverse pan + zoom.
    return { x: (vx - view.tx) / view.k, y: (vy - view.ty) / view.k };
  }, [width, height, view]);

  // --- Pointer handlers ---
  const onNodePointerDown = useCallback((e: ReactPointerEvent, id: string) => {
    e.stopPropagation();
    (e.currentTarget as Element).setPointerCapture(e.pointerId);
    const world = screenToWorld(e.clientX, e.clientY);
    const node = simNodes.current.find((n) => n.id === id);
    if (!node) return;
    dragRef.current = { id, offX: world.x - node.x, offY: world.y - node.y };
    node.fx = node.x;
    node.fy = node.y;
  }, [screenToWorld]);

  const onPointerMove = useCallback((e: ReactPointerEvent) => {
    if (dragRef.current.id) {
      const node = simNodes.current.find((n) => n.id === dragRef.current.id);
      if (!node) return;
      const world = screenToWorld(e.clientX, e.clientY);
      node.fx = world.x - dragRef.current.offX;
      node.fy = world.y - dragRef.current.offY;
    } else if (panRef.current.active) {
      const dx = e.clientX - panRef.current.startX;
      const dy = e.clientY - panRef.current.startY;
      const svg = svgRef.current;
      if (!svg) return;
      const rect = svg.getBoundingClientRect();
      const scaleX = width / rect.width;
      const scaleY = height / rect.height;
      setView((v) => ({
        ...v,
        tx: panRef.current.tx0 + dx * scaleX,
        ty: panRef.current.ty0 + dy * scaleY,
      }));
    }
  }, [screenToWorld, width, height]);

  const onPointerUp = useCallback((e: ReactPointerEvent) => {
    if (dragRef.current.id) {
      const node = simNodes.current.find((n) => n.id === dragRef.current.id);
      if (node && node.id !== getRootId()) {
        // Release the pin so the sim resumes for this node (root stays pinned).
        node.fx = null;
        node.fy = null;
      }
      try { (e.currentTarget as Element).releasePointerCapture(e.pointerId); } catch { /* ok */ }
      dragRef.current = { id: null, offX: 0, offY: 0 };
    }
    panRef.current.active = false;
  }, []);

  const onBackgroundPointerDown = useCallback((e: ReactPointerEvent) => {
    panRef.current = {
      active: true,
      startX: e.clientX, startY: e.clientY,
      tx0: view.tx, ty0: view.ty,
    };
  }, [view.tx, view.ty]);

  const onWheel = useCallback((e: ReactWheelEvent) => {
    e.preventDefault();
    const factor = e.deltaY < 0 ? 1.12 : 1 / 1.12;
    setView((v) => {
      const newK = Math.min(3, Math.max(0.25, v.k * factor));
      // Zoom around the cursor: adjust tx/ty so the world point under
      // the cursor stays put.
      const svg = svgRef.current;
      if (!svg) return { ...v, k: newK };
      const rect = svg.getBoundingClientRect();
      const vx = (e.clientX - rect.left) / rect.width * width - width / 2;
      const vy = (e.clientY - rect.top) / rect.height * height - height / 2;
      const wx = (vx - v.tx) / v.k;
      const wy = (vy - v.ty) / v.k;
      return {
        tx: vx - wx * newK,
        ty: vy - wy * newK,
        k: newK,
      };
    });
  }, [width, height]);

  // --- View helpers ---
  const inputById = useMemo(() => new Map(nodeInputs.map((n) => [n.id, n])), [nodeInputs]);
  const getRootId = useCallback(
    () => nodeInputs.find((n) => n.type === "root")?.id ?? null,
    [nodeInputs],
  );
  const resetView = () => setView({ tx: 0, ty: 0, k: 1 });
  const replay = () => {
    // Unpin everything except the root + nudge.
    for (const n of simNodes.current) {
      const inp = inputById.get(n.id);
      if (!inp || inp.type !== "root") {
        n.fx = null;
        n.fy = null;
        n.vx = (Math.random() - 0.5) * 12;
        n.vy = (Math.random() - 0.5) * 12;
      }
    }
  };

  // We read tickCounter so React knows to re-render on each frame.
  void tickCounter;

  return (
    <div style={{ position: "relative", width: "100%" }}>
      <div
        style={{
          position: "absolute", top: 8, right: 8, zIndex: 2,
          display: "flex", gap: 4,
        }}
      >
        <IconButton title="Re-jouer la simulation" onClick={replay}>↻</IconButton>
        <IconButton title="Recentrer / reset zoom" onClick={resetView}>⊕</IconButton>
      </div>
      <svg
        ref={svgRef}
        viewBox={`${-width / 2} ${-height / 2} ${width} ${height}`}
        style={{
          width: "100%", height: "auto", maxHeight: 600,
          background: "var(--surface)", border: "1px solid var(--border-subtle)",
          borderRadius: 8, cursor: panRef.current.active ? "grabbing" : "grab",
          touchAction: "none",
        }}
        onPointerDown={onBackgroundPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
        onWheel={onWheel}
      >
        <g transform={`translate(${view.tx} ${view.ty}) scale(${view.k})`}>
          {/* Edges first so nodes draw on top */}
          {simEdges.current.map((e, i) => {
            const a = simNodes.current.find((n) => n.id === e.source);
            const b = simNodes.current.find((n) => n.id === e.target);
            if (!a || !b) return null;
            const involved = hovered && (hovered === e.source || hovered === e.target);
            const inputA = inputById.get(e.source);
            const inputB = inputById.get(e.target);
            const color = inputB?.color ?? inputA?.color ?? "var(--border-subtle)";
            return (
              <line
                key={`e-${i}`}
                x1={a.x} y1={a.y} x2={b.x} y2={b.y}
                stroke={color}
                strokeWidth={involved ? 2 : 1}
                strokeOpacity={hovered && !involved ? 0.15 : 0.55}
              />
            );
          })}
          {/* Nodes */}
          {simNodes.current.map((n) => {
            const inp = inputById.get(n.id);
            if (!inp) return null;
            const isRoot = inp.type === "root";
            const r = isRoot ? 26 : 8 + (inp.weight ?? 1) * 4;
            const isHovered = hovered === n.id;
            return (
              <g
                key={n.id}
                transform={`translate(${n.x} ${n.y})`}
                onPointerDown={(e) => onNodePointerDown(e, n.id)}
                onPointerEnter={() => setHovered(n.id)}
                onPointerLeave={() => setHovered((h) => (h === n.id ? null : h))}
                onClick={(e) => {
                  e.stopPropagation();
                  onSelect?.(n.id);
                }}
                style={{ cursor: "grab" }}
              >
                <circle
                  r={isHovered ? r + 2 : r}
                  fill={isRoot ? "var(--surface)" : inp.color}
                  stroke={inp.color}
                  strokeWidth={isRoot ? 2 : 1.4}
                  opacity={hovered && !isHovered && !isEdgeNeighbor(n.id, hovered, simEdges.current) ? 0.35 : 1}
                />
                {isRoot && (
                  <text
                    textAnchor="middle"
                    dy={4}
                    fontSize={11}
                    fontFamily="var(--font-mono, monospace)"
                    fontWeight={600}
                    fill="var(--text)"
                    style={{ pointerEvents: "none" }}
                  >
                    {truncate(inp.label, 14)}
                  </text>
                )}
                {!isRoot && (
                  <text
                    textAnchor="middle"
                    dy={-r - 6}
                    fontSize={10}
                    fontFamily="var(--font-mono, monospace)"
                    fill="var(--text)"
                    opacity={hovered && !isHovered && !isEdgeNeighbor(n.id, hovered, simEdges.current) ? 0.35 : 1}
                    style={{ pointerEvents: "none" }}
                  >
                    {truncate(inp.label, 22)}
                  </text>
                )}
                {!isRoot && (
                  <text
                    textAnchor="middle"
                    dy={3}
                    fontSize={8}
                    fontWeight={700}
                    fill="var(--surface)"
                    style={{ pointerEvents: "none", textTransform: "uppercase" }}
                  >
                    {nodeBadge(inp.type)}
                  </text>
                )}
              </g>
            );
          })}
        </g>
      </svg>
      <div
        className="faint"
        style={{ fontSize: 10.5, marginTop: 6, textAlign: "center" }}
      >
        Glissez un nœud · molette pour zoomer · clic-glissez le fond pour déplacer
      </div>
    </div>
  );
}

// ---- Helpers ---------------------------------------------------------------

function IconButton({
  children, title, onClick,
}: { children: React.ReactNode; title: string; onClick: () => void }) {
  return (
    <button
      title={title}
      onClick={onClick}
      style={{
        width: 28, height: 28,
        background: "var(--surface)",
        border: "1px solid var(--border-subtle)",
        borderRadius: 6,
        color: "var(--text)",
        cursor: "pointer",
        fontSize: 14,
        display: "grid", placeItems: "center",
      }}
    >
      {children}
    </button>
  );
}

function nodeBadge(type: string): string {
  switch (type) {
    case "ip": return "IP";
    case "mx": return "MX";
    case "ns": return "NS";
    case "cname": return "CN";
    case "txt": return "TX";
    case "subdomain": return "SD";
    default: return "?";
  }
}

function truncate(s: string, n: number): string {
  return s.length > n ? s.slice(0, n - 1) + "…" : s;
}

function isEdgeNeighbor(nodeId: string, hovered: string | null, edges: ForceEdge[]): boolean {
  if (!hovered || nodeId === hovered) return true;
  return edges.some(
    (e) =>
      (e.source === hovered && e.target === nodeId) ||
      (e.target === hovered && e.source === nodeId),
  );
}
