// Minimal force-directed layout — no deps, ~100 LOC.
// Three forces, summed each tick:
//   1. Repulsion (Coulomb): every node pushes every other node away.
//      Magnitude ∝ 1/distance². Linear inverse-square is what makes graphs
//      "puff out" into a readable spread.
//   2. Springs: each edge pulls its two endpoints toward a target length.
//      Hooke's law: F = -k * (dist - rest).
//   3. Centering: weak pull toward (0,0) so the whole thing doesn't drift.
//
// Plus drag damping (velocities × 0.85 each tick) so motion settles.
//
// Designed for ≤ 50 nodes — small enough that O(n²) repulsion is free.
// Beyond that we'd swap in Barnes-Hut, but our DNS graph maxes out at ~20.

export interface ForceNode {
  id: string;
  // Position in world coordinates (centered at origin).
  x: number;
  y: number;
  // Velocity (px / tick) — internal to the simulation.
  vx: number;
  vy: number;
  // Pinned coordinates — if non-null, the simulation snaps the node here
  // instead of integrating. Used while the user drags a node.
  fx: number | null;
  fy: number | null;
  // Visual mass: heavier = repels harder, drifts less.
  mass: number;
}

export interface ForceEdge {
  source: string;
  target: string;
  // Optional override — defaults to the global rest length.
  rest?: number;
}

export interface ForceParams {
  repulsion: number;       // k_q in Coulomb
  springK: number;         // Hooke's constant
  springRest: number;      // default edge target length
  centerGravity: number;   // pull toward (0,0)
  damping: number;         // velocity decay per tick (0..1)
  maxSpeed: number;        // velocity clamp to avoid jitter
}

export const DEFAULT_PARAMS: ForceParams = {
  repulsion: 12000,
  springK: 0.035,
  springRest: 110,
  centerGravity: 0.012,
  damping: 0.82,
  maxSpeed: 30,
};

export function tick(
  nodes: ForceNode[],
  edges: ForceEdge[],
  p: ForceParams,
): void {
  const byId = new Map(nodes.map((n) => [n.id, n]));

  // --- Repulsion: pairwise ---
  for (let i = 0; i < nodes.length; i++) {
    const a = nodes[i];
    for (let j = i + 1; j < nodes.length; j++) {
      const b = nodes[j];
      let dx = b.x - a.x;
      let dy = b.y - a.y;
      let d2 = dx * dx + dy * dy;
      if (d2 < 1) {
        // Avoid divide-by-zero + escape coincident nodes.
        d2 = 1;
        dx = Math.random() - 0.5;
        dy = Math.random() - 0.5;
      }
      const force = p.repulsion / d2;
      const d = Math.sqrt(d2);
      const fx = (dx / d) * force;
      const fy = (dy / d) * force;
      a.vx -= fx / a.mass;
      a.vy -= fy / a.mass;
      b.vx += fx / b.mass;
      b.vy += fy / b.mass;
    }
  }

  // --- Springs: per edge ---
  for (const e of edges) {
    const a = byId.get(e.source);
    const b = byId.get(e.target);
    if (!a || !b) continue;
    const dx = b.x - a.x;
    const dy = b.y - a.y;
    const dist = Math.sqrt(dx * dx + dy * dy) || 1;
    const rest = e.rest ?? p.springRest;
    const force = p.springK * (dist - rest);
    const fx = (dx / dist) * force;
    const fy = (dy / dist) * force;
    a.vx += fx / a.mass;
    a.vy += fy / a.mass;
    b.vx -= fx / b.mass;
    b.vy -= fy / b.mass;
  }

  // --- Centering + integration + clamp ---
  for (const n of nodes) {
    if (n.fx !== null && n.fy !== null) {
      // Pinned (currently dragged): snap to fixed coords, zero velocity.
      n.x = n.fx;
      n.y = n.fy;
      n.vx = 0;
      n.vy = 0;
      continue;
    }
    // Weak pull toward origin so the cloud doesn't drift off-canvas.
    n.vx += -n.x * p.centerGravity;
    n.vy += -n.y * p.centerGravity;
    // Damp + clamp.
    n.vx *= p.damping;
    n.vy *= p.damping;
    const speed = Math.hypot(n.vx, n.vy);
    if (speed > p.maxSpeed) {
      n.vx = (n.vx / speed) * p.maxSpeed;
      n.vy = (n.vy / speed) * p.maxSpeed;
    }
    // Integrate.
    n.x += n.vx;
    n.y += n.vy;
  }
}

/**
 * Run `tick` until the cloud is mostly settled, or `maxIters` is reached.
 * Used for the initial layout so the graph appears already organised
 * (the user doesn't watch the puffing-out animation on mount).
 */
export function settle(
  nodes: ForceNode[],
  edges: ForceEdge[],
  p: ForceParams = DEFAULT_PARAMS,
  maxIters = 200,
): void {
  for (let i = 0; i < maxIters; i++) {
    tick(nodes, edges, p);
    // Cheap convergence check every 20 iters.
    if (i % 20 === 19) {
      const totalKE = nodes.reduce(
        (sum, n) => sum + (n.fx === null ? n.vx * n.vx + n.vy * n.vy : 0),
        0,
      );
      if (totalKE < 1) return; // settled enough
    }
  }
}
