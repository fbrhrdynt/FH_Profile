"""Cloth solver for the sample garments: flat pattern pieces are placed around a
mannequin, sewn together and draped (XPBD). Units are centimetres, y is up, z is
the front, and y = 0 is the highest point of the shoulder."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
from numba import njit
from scipy.spatial import Delaunay
from shapely import contains_xy
from shapely.geometry import LineString, Polygon

Array = np.ndarray


def line(a: tuple[float, float], b: tuple[float, float]) -> Array:
    return np.linspace(a, b, 40)


def bezier(*pts: tuple[float, float]) -> Array:
    p = np.array(pts, float)
    t = np.linspace(0, 1, 120)[:, None]
    if len(p) == 3:
        return (1 - t) ** 2 * p[0] + 2 * t * (1 - t) * p[1] + t**2 * p[2]
    return (1 - t) ** 3 * p[0] + 3 * t * (1 - t) ** 2 * p[1] + 3 * t**2 * (1 - t) * p[2] + t**3 * p[3]


def length(c: Array) -> float:
    return float(np.linalg.norm(np.diff(c, axis=0), axis=1).sum())


def resample(c: Array, n: int) -> Array:
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]
    t = np.linspace(0, s[-1], n + 1)
    return np.c_[np.interp(t, s, c[:, 0]), np.interp(t, s, c[:, 1])]


@dataclass
class Edge:
    name: str
    curve: Array
    kind: str  # "seam" or "hem"
    n: int = 0


@dataclass
class Panel:
    name: str
    edges: list[Edge]
    place: Callable[[Array], Array]
    uv: Array = field(default_factory=lambda: np.zeros((0, 2)))
    tris: Array = field(default_factory=lambda: np.zeros((0, 3), int))
    idx: dict[str, Array] = field(default_factory=dict)
    offset: int = 0

    def build(self, h: float, rng: np.random.Generator) -> None:
        pts, start = [], 0
        for e in self.edges:
            e.n = e.n or max(2, round(length(e.curve) / h))
            pts.append(resample(e.curve, e.n)[:-1])
            self.idx[e.name] = np.arange(start, start + e.n + 1)
            start += e.n
        for k in self.idx:
            self.idx[k] = self.idx[k] % start
        b = np.vstack(pts)
        poly = Polygon(b)
        lo, hi = b.min(0), b.max(0)
        rows = np.arange(lo[1], hi[1], h * 0.866)
        g = [np.c_[np.arange(lo[0] + (i % 2) * h / 2, hi[0], h), np.full(len(np.arange(lo[0] + (i % 2) * h / 2, hi[0], h)), y)] for i, y in enumerate(rows)]
        grid = np.vstack(g)
        grid += rng.normal(0, h * 0.06, grid.shape)
        grid = grid[contains_xy(poly.buffer(-h * 0.55), grid[:, 0], grid[:, 1])]
        self.uv = np.vstack([b, grid])
        t = Delaunay(self.uv).simplices
        c = self.uv[t].mean(1)
        t = t[contains_xy(poly, c[:, 0], c[:, 1])]
        a = self.uv[t]
        area = (a[:, 1, 0] - a[:, 0, 0]) * (a[:, 2, 1] - a[:, 0, 1]) - (a[:, 2, 0] - a[:, 0, 0]) * (a[:, 1, 1] - a[:, 0, 1])
        t = t[np.abs(area) > 1e-4]
        area = area[np.abs(area) > 1e-4]
        t[area < 0] = t[area < 0][:, ::-1]
        self.tris = t

    def edge_distance(self, kind: str) -> Array:
        from shapely import distance, points

        out = np.full(len(self.uv), 99.0)
        for e in self.edges:
            if e.kind == kind:
                out = np.minimum(out, distance(LineString(e.curve), points(self.uv)))
        return out


@dataclass
class Body:
    """Stack of ellipses (y, half width, half depth, z centre) plus round cones."""

    stack: Array
    cones: Array = field(default_factory=lambda: np.zeros((0, 8)))


@njit(cache=True, fastmath=True)
def sdf(x, y, z, st, co):
    n = len(st)
    if y >= st[0, 0]:
        a, b, c, over = st[0, 1], st[0, 2], st[0, 3], y - st[0, 0]
    elif y <= st[n - 1, 0]:
        a, b, c, over = st[n - 1, 1], st[n - 1, 2], st[n - 1, 3], st[n - 1, 0] - y
    else:
        i = 0
        while st[i + 1, 0] > y:
            i += 1
        t = (st[i, 0] - y) / (st[i, 0] - st[i + 1, 0])
        a = st[i, 1] + t * (st[i + 1, 1] - st[i, 1])
        b = st[i, 2] + t * (st[i + 1, 2] - st[i, 2])
        c = st[i, 3] + t * (st[i + 1, 3] - st[i, 3])
        over = 0.0
    zz = z - c
    k = np.sqrt((x / a) ** 2 + (zz / b) ** 2) + 1e-6
    d = (k - 1) * k / (np.sqrt(x * x / a**4 + zz * zz / b**4) + 1e-6)
    if over > 0:
        d = np.sqrt(max(d, 0.0) ** 2 + over * over) if d > 0 else over
    for i in range(len(co)):
        ax, ay, az, ra, bx, by, bz, rb = co[i]
        dx, dy, dz = bx - ax, by - ay, bz - az
        t = ((x - ax) * dx + (y - ay) * dy + (z - az) * dz) / (dx * dx + dy * dy + dz * dz)
        t = min(1.0, max(0.0, t))
        e = np.sqrt((x - ax - t * dx) ** 2 + (y - ay - t * dy) ** 2 + (z - az - t * dz) ** 2) - ra - t * (rb - ra)
        h = max(2.0 - abs(d - e), 0.0) / 2.0
        d = min(d, e) - h * h * 0.5
    return d


@njit(cache=True, fastmath=True)
def solve(x, v, w, ed, rest, bd, brest, st, bend_alpha, stitch, press, tris, stack, cones, steps, dt, grav, damp, thick, mu):
    n = len(x)
    p = x.copy()
    force = np.zeros_like(x)
    for s in range(steps):
        if press > 0:
            force[:] = 0
            for t in range(len(tris)):
                i, j, k = tris[t]
                e1, e2 = x[j] - x[i], x[k] - x[i]
                nx = e1[1] * e2[2] - e1[2] * e2[1]
                ny = e1[2] * e2[0] - e1[0] * e2[2]
                nz = e1[0] * e2[1] - e1[1] * e2[0]
                for q in (i, j, k):
                    force[q, 0] += press * nx
                    force[q, 1] += press * ny
                    force[q, 2] += press * nz
        for i in range(n):
            if w[i] == 0:
                p[i] = x[i]
                continue
            v[i, 1] -= grav * dt
            for a in range(3):
                v[i, a] = (v[i, a] + force[i, a] * dt) * damp
                p[i, a] = x[i, a] + v[i, a] * dt
        for pairs, r, alpha in ((ed, rest, 0.0), (bd, brest, bend_alpha / (dt * dt))):
            for c in range(len(pairs)):
                i, j = pairs[c]
                ws = w[i] + w[j]
                if ws == 0:
                    continue
                dx, dy, dz = p[i, 0] - p[j, 0], p[i, 1] - p[j, 1], p[i, 2] - p[j, 2]
                l = np.sqrt(dx * dx + dy * dy + dz * dz) + 1e-9
                g = (l - r[c]) / (l * (ws + alpha))
                p[i, 0] -= w[i] * g * dx; p[i, 1] -= w[i] * g * dy; p[i, 2] -= w[i] * g * dz
                p[j, 0] += w[j] * g * dx; p[j, 1] += w[j] * g * dy; p[j, 2] += w[j] * g * dz
        for c in range(len(st)):
            i, j = st[c]
            ws = w[i] + w[j]
            if ws == 0:
                continue
            d = p[i] - p[j]
            l = np.sqrt((d * d).sum()) + 1e-9
            m = min(l, stitch) / l / ws
            p[i] -= w[i] * m * d
            p[j] += w[j] * m * d
        for i in range(n):
            if w[i] == 0:
                continue
            d = sdf(p[i, 0], p[i, 1], p[i, 2], stack, cones)
            if d < thick:
                e = 0.05
                gx = (sdf(p[i, 0] + e, p[i, 1], p[i, 2], stack, cones) - d) / e
                gy = (sdf(p[i, 0], p[i, 1] + e, p[i, 2], stack, cones) - d) / e
                gz = (sdf(p[i, 0], p[i, 1], p[i, 2] + e, stack, cones) - d) / e
                g2 = gx * gx + gy * gy + gz * gz + 1e-9
                m = min((thick - d) / g2, 1.5 / np.sqrt(g2))
                p[i, 0] += m * gx; p[i, 1] += m * gy; p[i, 2] += m * gz
                q = p[i] - x[i]
                dn = (q[0] * gx + q[1] * gy + q[2] * gz) / g2
                p[i, 0] -= mu * (q[0] - dn * gx); p[i, 1] -= mu * (q[1] - dn * gy); p[i, 2] -= mu * (q[2] - dn * gz)
        for i in range(n):
            for a in range(3):
                q = (p[i, a] - x[i, a]) / dt
                v[i, a] = min(300.0, max(-300.0, q))
                x[i, a] = p[i, a]
    return x


@dataclass
class Garment:
    panels: list[Panel]
    seams: list[tuple[str, str, bool]]  # "panel.edge", "panel.edge", reversed
    body: Body
    h: float = 1.15
    bend: float = 2e-5
    thick: float = 0.45
    pressure: float = 0.0
    pins: list[str] = field(default_factory=list)
    settle: float = 3.0
    seed: int = 3
    crumple: float = 0.03
    shrink: dict[str, float] = field(default_factory=dict)  # edge -> rest length factor

    def find(self, ref: str) -> tuple[Panel, str]:
        p, e = ref.split(".")
        return next(q for q in self.panels if q.name == p), e

    def run(self) -> None:
        rng = np.random.default_rng(self.seed)
        for a, b, _ in self.seams:
            (pa, ea), (pb, eb) = self.find(a), self.find(b)
            A = next(e for e in pa.edges if e.name == ea)
            B = next(e for e in pb.edges if e.name == eb)
            n = A.n or B.n or max(2, round((length(A.curve) + length(B.curve)) / 2 / self.h))
            A.n = B.n = n
        off = 0
        for p in self.panels:
            p.build(self.h, rng)
            p.offset = off
            off += len(p.uv)
        self.uv = np.vstack([p.uv for p in self.panels])
        x = np.vstack([p.place(p.uv) for p in self.panels])
        x += rng.normal(0, 0.03, x.shape)
        tris = []
        for p in self.panels:
            t = p.tris + p.offset
            nrm = np.cross(x[t[:, 1]] - x[t[:, 0]], x[t[:, 2]] - x[t[:, 0]])
            c = x[t].mean(1)
            d = np.array([sdf(*q, self.body.stack, self.body.cones) for q in c])
            d2 = np.array([sdf(*q, self.body.stack, self.body.cones) for q in c + 0.1 * nrm / np.linalg.norm(nrm, axis=1)[:, None]])
            if (d2 - d).sum() < 0:
                t = t[:, ::-1]
            tris.append(t)
        self.tris = np.vstack(tris)
        self.panel_id = np.concatenate([np.full(len(p.uv), i) for i, p in enumerate(self.panels)])
        ed, bd = topology(self.tris)
        rest = np.linalg.norm(self.uv[ed[:, 0]] - self.uv[ed[:, 1]], axis=1)
        rest *= 1 + self.crumple * pucker((self.uv[ed[:, 0]] + self.uv[ed[:, 1]]) / 2 + 31.7 * self.panel_id[ed[:, 0]][:, None], rng)
        for ref, f in self.shrink.items():
            p, e = self.find(ref)
            on = np.zeros(len(x), bool)
            on[p.idx[e] + p.offset] = True
            m = on[ed].all(1)
            rest[m] *= f
        brest = np.linalg.norm(self.uv[bd[:, 0]] - self.uv[bd[:, 1]], axis=1)
        o = rng.permutation(len(ed)); ed, rest = ed[o], rest[o]
        o = rng.permutation(len(bd)); bd, brest = bd[o], brest[o]
        st = []
        for a, b, rev in self.seams:
            (pa, ea), (pb, eb) = self.find(a), self.find(b)
            ia, ib = pa.idx[ea] + pa.offset, pb.idx[eb] + pb.offset
            st.append(np.c_[ia, ib[::-1] if rev else ib])
        self.st = np.vstack(st)
        w = np.ones(len(x))
        v = np.zeros_like(x)
        dt = 1 / 60 / 16
        args = (self.body.stack, self.body.cones)
        for sec, grav, stitch, damp in ((1.2, 0.0, 0.03, 0.985), (0.6, 200.0, 0.2, 0.99), (self.settle, 980.0, 9.0, 0.998), (0.8, 980.0, 9.0, 0.985)):
            if grav > 0:
                for ref in self.pins:
                    p, e = self.find(ref)
                    w[p.idx[e] + p.offset] = 0
            solve(x, v, w, ed, rest, bd, brest, self.st, self.bend, stitch, self.pressure, self.tris, *args, int(sec / dt), dt, grav, damp, self.thick, 0.35)
        self.x = x
        stretch = np.linalg.norm(x[ed[:, 0]] - x[ed[:, 1]], axis=1) / rest
        gap = np.linalg.norm(x[self.st[:, 0]] - x[self.st[:, 1]], axis=1)
        print(f"  verts {len(x)} tris {len(self.tris)} stretch p99 {np.percentile(stretch, 99):.3f} seam gap max {gap.max():.2f}")


def pucker(uv: Array, rng: np.random.Generator) -> Array:
    """Uneven shrinkage, as in washed cloth. This is what makes small creases."""
    out = np.zeros(len(uv))
    for wave, amp in ((13.0, 0.7), (7.0, 1.0), (4.2, 0.8)):
        for _ in range(7):
            a = rng.uniform(0, np.pi)
            out += amp * np.sin(uv @ np.array([np.cos(a), np.sin(a)]) * 2 * np.pi / (wave * rng.uniform(0.8, 1.25)) + rng.uniform(0, 6.3))
    return out / out.std() * 0.8


def topology(tris: Array) -> tuple[Array, Array]:
    e = np.vstack([tris[:, [0, 1]], tris[:, [1, 2]], tris[:, [2, 0]]])
    opp = np.concatenate([tris[:, 2], tris[:, 0], tris[:, 1]])
    e.sort(axis=1)
    o = np.lexsort((e[:, 1], e[:, 0]))
    e, opp = e[o], opp[o]
    same = (e[1:] == e[:-1]).all(1)
    i = np.nonzero(same)[0]
    return np.unique(e, axis=0).astype(np.int64), np.c_[opp[i], opp[i + 1]].astype(np.int64)
