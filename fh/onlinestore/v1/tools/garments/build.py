"""Cut, sew and drape the sample garments, then write one compact GLB each.

    python tools/garments/build.py [name ...]

UVs are pattern centimetres / 128, so the viewer can lay fabric along the grain.
Vertex colour holds ambient occlusion, distance to a hem and distance to a seam."""

from __future__ import annotations

import json
import struct
import sys
from pathlib import Path

import numpy as np
import trimesh
from sim import Array, Body, Edge, Garment, Panel, bezier, length, line
from shapely import distance, points
from shapely.geometry import LineString

OUT = Path(__file__).resolve().parents[2] / "app/static/models"
UV_SCALE = 128.0
DIST_MAX = 6.0

TORSO = np.array([
    [4, 5.8, 6.0, -0.5], [0.5, 6.6, 6.6, -0.5], [-1.5, 10.5, 7.2, -0.6], [-3.5, 15.5, 8.0, -0.6], [-7, 18.2, 9.4, -0.3],
    [-14, 17.8, 11.0, 0.2], [-22, 17.4, 12.0, 0.6], [-32, 15.8, 11.0, 0.4], [-42, 14.6, 10.0, 0.2], [-52, 16.4, 11.0, 0],
    [-60, 17.4, 11.8, -0.2], [-76, 16.8, 11.4, 0], [-118, 14.5, 10.5, 0],
], float)
S = np.array([17.6, -7.0, -0.3])


def arm_axis(deg: float) -> tuple[Array, Array]:
    a = np.radians(deg)
    return np.array([np.sin(a), -np.cos(a), 0]), np.array([np.cos(a), np.sin(a), 0])


MX = np.array([-1.0, 1, 1])


def arms(deg: float, bend_z: float = 5.0) -> Array:
    out = []
    D, _ = arm_axis(deg)
    for m in (np.ones(3), MX):
        a, b = S * m, (S + D * 29) * m
        c = (S + D * 55 + np.array([-2.0, 0, bend_z])) * m
        out += [[*a, 5.4, *b, 4.1], [*b, 4.1, *c, 3.0]]
    return np.array(out)


def flat(z: float):
    return lambda uv: np.c_[uv, np.full(len(uv), z)]


def bodice(name, z, nw, nd, tip, under, hem_w, ln, scoop, shirttail=0.0) -> Panel:
    m = lambda c: c * np.array([-1, 1])  # noqa: E731
    neck = bezier((0, -nd), (nw * 0.95, -nd), (nw, 0))
    arm = bezier(tip, (tip[0] - scoop, tip[1] * 0.4 + under[1] * 0.6), (tip[0] - scoop * 0.6, under[1]), under)
    side = line(under, (hem_w, -ln))
    hem = bezier((hem_w, -ln), (hem_w * 0.5, -ln - shirttail * 1.6), (0, -ln - shirttail))
    sh = line((nw, 0), tip)
    return Panel(name, [
        Edge("shR", sh, "seam"), Edge("armR", arm, "seam"), Edge("sideR", side, "seam"),
        Edge("hem", np.vstack([hem, m(hem)[::-1][1:]]), "hem"),
        Edge("sideL", m(side)[::-1], "seam"), Edge("armL", m(arm)[::-1], "seam"), Edge("shL", m(sh)[::-1], "seam"),
        Edge("neck", np.vstack([m(neck)[::-1], neck[1:]]), "seam"),
    ], flat(z))


def half_front(side: int, nw, nd, tip, under, hem_w, ln, scoop, slit, shirttail) -> Panel:
    whole = {e.name: e.curve for e in bodice("x", 0, nw, nd, tip, under, hem_w, ln, scoop, shirttail).edges}
    k = np.array([side, 1])
    hem = bezier((hem_w, -ln), (hem_w * 0.5, -ln - shirttail * 1.6), (0, -ln - shirttail))
    return Panel("FR" if side > 0 else "FL", [
        Edge("neck", bezier((0, -nd), (nw * 0.95, -nd), (nw, 0)) * k, "seam"), Edge("sh", whole["shR"] * k, "seam"),
        Edge("arm", whole["armR"] * k, "seam"), Edge("side", whole["sideR"] * k, "seam"), Edge("hem", hem * k, "hem"),
        Edge("cf", line((0, -ln - shirttail), (0, -slit)) * k, "hem"), Edge("slit", line((0, -slit), (0, -nd)) * k, "hem"),
    ], flat(14.5))


def sleeve(name, side, cap_len, cap_h, ln, hem_w, deg) -> Panel:
    D, U = arm_axis(deg)

    def cap(w):
        return bezier((0, 0), (w * 0.22, 0), (w * 0.26, -cap_h), (w / 2, -cap_h))
    lo, hi = 10.0, 80.0
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if length(cap(mid)) < cap_len else (lo, mid)
    w, c = lo, cap(lo)
    mir = np.array([-1, 1])
    under = line((w / 2, -cap_h), (hem_w / 2, -ln))

    def place(uv):
        half = np.interp(-uv[:, 1], [0, cap_h, ln], [w / 2, w / 2, hem_w / 2])
        th = uv[:, 0] / half * np.pi
        r = half / np.pi + 0.3
        p = S + D * (1.5 - uv[:, 1])[:, None] + (np.cos(th) * r)[:, None] * U + (np.sin(th) * r)[:, None] * np.array([0, 0, 1])
        return p if side > 0 else p * MX

    return Panel(name, [
        Edge("capF", c, "seam"), Edge("underF", under, "seam"), Edge("hem", line((hem_w / 2, -ln), (-hem_w / 2, -ln)), "hem"),
        Edge("underB", under[::-1] * mir, "seam"), Edge("capB", c[::-1] * mir, "seam"),
    ], place)


def neckband(segs: list[float], height: float, drop: float, r: float, closed: bool) -> Panel:
    cuts = np.r_[0, np.cumsum(segs)]
    tot = cuts[-1]

    def place(uv):
        th = uv[:, 0] / tot * 2 * np.pi
        if closed:
            th = th - 2 * np.pi * segs[0] / tot
        y = -drop * (0.5 + 0.5 * np.cos(th)) ** 1.5
        return np.c_[np.sin(th) * r, y + uv[:, 1] + 0.5, np.cos(th) * r - 0.5]

    e = [Edge(f"b{i}", line((cuts[i], 0), (cuts[i + 1], 0)), "seam") for i in range(len(segs))]
    kind = "seam" if closed else "hem"
    return Panel("band", e + [Edge("endB", line((tot, 0), (tot, height)), kind), Edge("top", line((tot, height), (0, height)), "hem"), Edge("endA", line((0, height), (0, 0)), kind)], place)


SLEEVE_SEAMS = [
    ("F.armR", "SR.capF", False), ("B.armR", "SR.capB", True), ("SR.underF", "SR.underB", True),
    ("F.armL", "SL.capF", True), ("B.armL", "SL.capB", False), ("SL.underF", "SL.underB", True),
]
BODY_SEAMS = [(f"F.{e}", f"B.{e}", False) for e in ("shR", "shL", "sideR", "sideL")]


def edge_len(p: Panel, e: str) -> float:
    return length(next(q.curve for q in p.edges if q.name == e))


def tee() -> Garment:
    a = dict(tip=(23.5, -4.6), under=(27, -26), hem_w=27, ln=72, scoop=3.4)
    f, b = bodice("F", 14.5, 9.6, 10.0, **a), bodice("B", -14.5, 9.6, 2.6, **a)
    sl = [sleeve(n, s, edge_len(f, "armR") * 1.0, 12, 23, 37, 34) for n, s in (("SR", 1), ("SL", -1))]
    nf, nb = edge_len(f, "neck"), edge_len(b, "neck")
    band = neckband([nf / 2 * 0.9, nb * 0.9, nf / 2 * 0.9], 2.1, 8, 8.2, False)
    # The ring opens at centre front in the pattern, so front neck is split in two.
    neck = next(e for e in f.edges if e.name == "neck")
    i = f.edges.index(neck)
    mid = len(neck.curve) // 2
    f.edges[i:i + 1] = [Edge("neckL", neck.curve[:mid + 1], "seam"), Edge("neckR", neck.curve[mid:], "seam")]
    band.edges[3].kind = band.edges[5].kind = "none"
    seams = BODY_SEAMS + SLEEVE_SEAMS + [("F.neckR", "band.b0", False), ("B.neck", "band.b1", True), ("F.neckL", "band.b2", False), ("band.endA", "band.endB", True)]
    return Garment([f, b, *sl, band], seams, Body(TORSO, arms(34)), bend=1.6e-5, crumple=0.018)


def shirt(long: bool) -> Garment:
    tail = 5.0 if long else 0.0
    a = dict(tip=(24, -4.6), under=(28.5, -27), hem_w=28, ln=72 if not long else 74, scoop=3.4)
    nd, slit = 8.0, 17.0 if not long else 13.0
    fr, fl = half_front(1, 7.9, nd, slit=slit, shirttail=tail, **a), half_front(-1, 7.9, nd, slit=slit, shirttail=tail, **a)
    b = bodice("B", -14.5, 7.9, 1.8, shirttail=tail, **a)
    cap = edge_len(b, "armR")
    sl = [sleeve(n, s, cap, 12, 60 if long else 25, 25 if long else 39, 25 if long else 34) for n, s in (("SR", 1), ("SL", -1))]
    nf, nb = edge_len(fr, "neck"), edge_len(b, "neck")
    band = neckband([nf, nb, nf], 3.4, nd, 7.8, False)
    seams = [("FR.sh", "B.shR", False), ("FL.sh", "B.shL", True), ("FR.side", "B.sideR", False), ("FL.side", "B.sideL", True), ("FR.cf", "FL.cf", False),
             ("FR.arm", "SR.capF", False), ("B.armR", "SR.capB", True), ("SR.underF", "SR.underB", True),
             ("FL.arm", "SL.capF", False), ("B.armL", "SL.capB", False), ("SL.underF", "SL.underB", True),
             ("FR.neck", "band.b0", False), ("B.neck", "band.b1", True), ("FL.neck", "band.b2", True)]
    return Garment([fr, fl, b, *sl, band], seams, Body(TORSO, arms(25 if long else 34)), bend=2e-5, crumple=0.035 if not long else 0.03, seed=5 if long else 3)


def dress() -> Garment:
    def panel(name, z, nd):
        m = np.array([-1, 1])
        nw = 9.5
        tip, under = (16.5, -3.2), (24, -25)
        neck = bezier((0, -nd), (nw * 0.95, -nd), (nw, 0))
        arm = bezier(tip, (14.5, -15), (16, -25), under)
        side = bezier(under, (23, -46), (45, -113))
        hem = bezier((45, -113), (22, -119), (0, -119))
        sh = line((nw, 0), tip)
        return Panel(name, [Edge("shR", sh, "seam"), Edge("armR", arm, "hem"), Edge("sideR", side, "seam"), Edge("hem", np.vstack([hem, (hem * m)[::-1][1:]]), "hem"),
                            Edge("sideL", (side * m)[::-1], "seam"), Edge("armL", (arm * m)[::-1], "hem"), Edge("shL", (sh * m)[::-1], "seam"), Edge("neck", np.vstack([(neck * m)[::-1], neck[1:]]), "hem")], flat(z))
    return Garment([panel("F", 14.5, 11), panel("B", -14.5, 4)], BODY_SEAMS, Body(TORSO), h=1.35, bend=1.2e-5, crumple=0.03, settle=4.0)


def trousers() -> Garment:
    stack = np.array([[3, 13.8, 9.8, 0], [0, 14.2, 10, 0], [-8, 16.2, 11, 0], [-18, 17.4, 12, -0.4], [-26, 17, 11.5, -0.4]], float)
    legs = np.array([[*(8.6 * s, -22, 0), 8.6, *(10.5 * s, -60, 0.5), 5.8] for s in (1, -1)] + [[*(10.5 * s, -60, 0.5), 5.8, *(11.5 * s, -100, -1), 4.2] for s in (1, -1)], float)

    def leg(name, side, front):
        z, ext = (14.5, 5.5) if front else (-14.5, 9.5)
        k = np.array([side, 1])

        def place(uv):
            a = uv[:, 0] * side
            return np.c_[(np.maximum(a, 0) + 0.4) * side, uv[:, 1], z + np.sign(z) * np.minimum(a, 0)]
        return Panel(name, [
            Edge("waist", line((0, 0), (25, 0)) * k, "hem"), Edge("out", bezier((25, 0), (27, -30), (27, -96)) * k, "seam"),
            Edge("hem", line((27, -96), (1, -96)) * k, "hem"), Edge("inn", bezier((1, -96), (0, -50), (-ext, -30)) * k, "seam"),
            Edge("rise", bezier((-ext, -30), (0, -29), (0, -17), (0, 0)) * k, "seam")], place)
    p = [leg("FR", 1, True), leg("FL", -1, True), leg("BR", 1, False), leg("BL", -1, False)]
    seams = [("FR.out", "BR.out", False), ("FL.out", "BL.out", False), ("FR.inn", "BR.inn", False), ("FL.inn", "BL.inn", False), ("FR.rise", "FL.rise", False), ("BR.rise", "BL.rise", False)]
    ref = [f"{q.name}.waist" for q in p]
    return Garment(p, seams, Body(stack, legs), h=1.3, bend=2.5e-5, crumple=0.03, shrink={r: 0.79 for r in ref}, pins=ref, settle=3.5)


def tote() -> Garment:
    stack = np.array([[-6, 13, 2.2, 0], [-14, 14.5, 3.6, 0], [-26, 15.5, 4.8, 0], [-34, 15.2, 4.6, 0], [-36.5, 13.5, 3.2, 0]], float)

    def side(name, z):
        xs = [18.5, 10.2, 7.4, -7.4, -10.2, -18.5]
        top = [Edge(n, line((xs[i], 0), (xs[i + 1], 0)), "hem") for i, n in enumerate(("t0", "pinR", "t1", "pinL", "t2"))]
        return Panel(name, top + [Edge("sideL", line((-18.5, 0), (-18.5, -39)), "seam"), Edge("bot", line((-18.5, -39), (18.5, -39)), "seam"), Edge("sideR", line((18.5, -39), (18.5, 0)), "seam")],
                     lambda uv: np.c_[uv[:, 0] * 0.97, uv[:, 1], np.full(len(uv), z)])
    return Garment([side("F", 5.4), side("B", -5.4)], [(f"F.{e}", f"B.{e}", False) for e in ("sideL", "bot", "sideR")], Body(stack), h=1.0, bend=6e-6, crumple=0.022,
                   pins=["F.pinR", "F.pinL", "B.pinR", "B.pinL"], settle=2.5)


GARMENTS = {
    "kemeja-pendek": lambda: shirt(False), "kemeja-panjang": lambda: shirt(True), "kaos": tee,
    "terusan": dress, "celana": trousers, "tote": tote,
}


def weld(g: Garment) -> Array:
    parent = np.arange(len(g.x))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i, j in g.st:
        parent[root(i)] = root(j)
    r = np.array([root(i) for i in range(len(g.x))])
    _, inv = np.unique(r, return_inverse=True)
    return inv


def smooth_normals(x: Array, t: Array) -> Array:
    n = np.cross(x[t[:, 1]] - x[t[:, 0]], x[t[:, 2]] - x[t[:, 0]])
    out = np.zeros_like(x)
    for k in range(3):
        np.add.at(out, t[:, k], n)
    return out / (np.linalg.norm(out, axis=1)[:, None] + 1e-9)


def occlusion(mesh: trimesh.Trimesh, x: Array, n: Array, rays: int = 128, reach: float = 22.0) -> Array:
    rng = np.random.default_rng(1)
    tot = np.zeros(len(x))
    for _ in range(rays):
        d = rng.normal(size=x.shape)
        d /= np.linalg.norm(d, axis=1)[:, None]
        d += n * 1.001
        d /= np.linalg.norm(d, axis=1)[:, None]
        hit, ray, _ = mesh.ray.intersects_location(x + n * 0.12, d, multiple_hits=False)
        far = np.linalg.norm(hit - x[ray], axis=1)
        tot[ray] += np.clip(1 - far / reach, 0, 1)
    return 1 - tot / rays


class Mesh:
    def __init__(self):
        self.v, self.n, self.uv, self.c, self.t, self.count = [], [], [], [], [], 0

    def add(self, v, n, uv, c, t):
        self.v.append(v); self.n.append(n); self.uv.append(uv); self.c.append(c); self.t.append(np.asarray(t) + self.count)
        self.count += len(v)


def locate(g: Garment, panel: Panel, q: Array) -> tuple[Array, Array]:
    """Barycentric lookup of pattern points on a draped panel."""
    uv, idx, w = panel.uv, [], []
    a, b, c = (uv[panel.tris[:, k]] for k in range(3))
    det = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    for p in q:
        l1 = ((b[:, 1] - c[:, 1]) * (p[0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (p[1] - c[:, 1])) / det
        l2 = ((c[:, 1] - a[:, 1]) * (p[0] - c[:, 0]) + (a[:, 0] - c[:, 0]) * (p[1] - c[:, 1])) / det
        m = np.minimum(np.minimum(l1, l2), 1 - l1 - l2)
        k = int(m.argmax())
        idx.append(panel.tris[k] + panel.offset)
        w.append([l1[k], l2[k], 1 - l1[k] - l2[k]])
    return np.array(idx), np.array(w)


def patch(g, m: Mesh, panel, x, nrm, ao, corners, lift=0.16):
    """A pocket: a grid that follows the draped panel, slightly raised, with a folded edge."""
    (x0, y0), (x1, y1) = corners
    nx, ny = int(abs(x1 - x0) / 0.8), int(abs(y1 - y0) / 0.8)
    gx, gy = np.meshgrid(np.linspace(x0, x1, nx + 1), np.linspace(y0, y1, ny + 1))
    q = np.c_[gx.ravel(), gy.ravel()]
    i, w = locate(g, panel, q)
    p = (x[i] * w[..., None]).sum(1)
    n = (nrm[i] * w[..., None]).sum(1)
    n /= np.linalg.norm(n, axis=1)[:, None]
    a = (ao[i] * w).sum(1)
    dist = np.minimum.reduce([abs(q[:, 0] - x0), abs(q[:, 0] - x1), abs(q[:, 1] - y1), abs(q[:, 1] - y0) * 0.4])
    c = np.c_[a, np.full(len(q), 1.0), np.clip(dist / DIST_MAX, 0, 1)]
    k = np.arange((nx + 1) * (ny + 1)).reshape(ny + 1, nx + 1)
    t = np.vstack([np.c_[k[:-1, :-1].ravel(), k[1:, :-1].ravel(), k[1:, 1:].ravel()], np.c_[k[:-1, :-1].ravel(), k[1:, 1:].ravel(), k[:-1, 1:].ravel()]])
    f = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    if (f * n[t[:, 0]]).sum() < 0:
        t = t[:, ::-1]
    m.add(p + n * lift, n, q + 40, c, t)
    ring = np.r_[k[0, :], k[1:, -1], k[-1, -2::-1], k[-2:0:-1, 0]]
    e, r = np.roll(ring, -1), len(ring)
    mid = p.mean(0)
    for lo, hi in ((ring, e),):
        out = p[lo] - mid
        out -= (out * n[lo]).sum(1)[:, None] * n[lo]
        out /= np.linalg.norm(out, axis=1)[:, None]
        top, bot = p[lo] + n[lo] * lift, p[lo] - n[lo] * 0.05
        s = np.arange(r)
        s2 = (s + 1) % r
        tt = np.vstack([np.c_[s, s + r, s2 + r], np.c_[s, s2 + r, s2]])
        m.add(np.vstack([top, bot]), np.vstack([out, out]), np.vstack([q[lo]] * 2) + 40, np.vstack([np.c_[a[lo] * 0.7, np.ones(r), np.ones(r)]] * 2), tt)


def rim(m: Mesh, x, uv, nrm, ao, tris, wid, thick=0.28):
    """Fabric thickness along every open edge."""
    wt = wid[tris]
    e = np.vstack([np.c_[wt[:, a], wt[:, b], tris[:, a], tris[:, b], tris[:, c]] for a, b, c in ((0, 1, 2), (1, 2, 0), (2, 0, 1))])
    key = np.sort(e[:, :2], axis=1)
    _, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    e = e[cnt[inv.ravel()] == 1]
    i, j, k = e[:, 2], e[:, 3], e[:, 4]
    d = x[j] - x[i]
    out = np.cross(d, nrm[i])
    out /= np.linalg.norm(out, axis=1)[:, None]
    acc = np.zeros((wid.max() + 1, 3))
    np.add.at(acc, wid[i], out)
    np.add.at(acc, wid[j], out)
    acc /= np.linalg.norm(acc, axis=1)[:, None] + 1e-9
    r = len(i)
    v = np.vstack([x[i], x[j], x[i] - nrm[i] * thick, x[j] - nrm[j] * thick])
    n = np.vstack([acc[wid[i]], acc[wid[j]]] * 2)
    c = np.vstack([np.c_[ao[q], np.ones(r), np.ones(r)] for q in (i, j, i, j)])
    s = np.arange(r)
    m.add(v, n, np.vstack([uv[i], uv[j]] * 2), c, np.vstack([np.c_[s, s + 2 * r, s + 3 * r], np.c_[s, s + 3 * r, s + r]]))


def strap(m: Mesh, z: float):
    n, w, th = 60, 1.35, 0.32
    t = np.linspace(0, np.pi, n)
    drop = np.linspace(-4.5, 0, 8)
    cx = np.r_[np.full(8, 8.8), 8.8 * np.cos(t)[1:-1], np.full(8, -8.8)]
    cy = np.r_[drop, 25 * np.sin(t)[1:-1] ** 0.85, drop[::-1]]
    lean = np.sign(z) * np.r_[np.full(8, 0.55), 0.55 - 2.6 * np.sin(t)[1:-1], np.full(8, 0.55)]
    c = np.c_[cx, cy, z + lean]
    tan = np.gradient(c, axis=0)
    tan /= np.linalg.norm(tan, axis=1)[:, None]
    f = np.tile([0, 0, 1.0], (len(c), 1))
    side = np.cross(tan, f)
    side /= np.linalg.norm(side, axis=1)[:, None]
    f = np.cross(side, tan)
    s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(c, axis=0), axis=1))]
    ring = [(-w, th / 2, f), (w, th / 2, f), (w, th / 2, side), (w, -th / 2, side), (w, -th / 2, -f), (-w, -th / 2, -f), (-w, -th / 2, -side), (-w, th / 2, -side)]
    k = len(c)
    v = np.vstack([c + side * a + f * b for a, b, _ in ring])
    nn = np.vstack([q for _, _, q in ring])
    uv = np.vstack([np.c_[np.full(k, 60 + a), s] for a, _, _ in ring])
    col = np.tile([0.92, 1.0, 0.45 / DIST_MAX], (len(v), 1))
    tri = []
    for a in (0, 2, 4, 6):
        i = np.arange(k - 1) + a * k
        j = i + k
        tri += [np.c_[i, j, j + 1], np.c_[i, j + 1, i + 1]]
    tri = np.vstack(tri)
    fn = np.cross(v[tri[:, 1]] - v[tri[:, 0]], v[tri[:, 2]] - v[tri[:, 0]])
    bad = (fn * nn[tri[:, 0]]).sum(1) < 0
    tri[bad] = tri[bad][:, ::-1]
    m.add(v, nn, uv, col, tri)


def write_glb(path: Path, m: Mesh, extras: dict) -> None:
    v, n, uv, c, t = (np.vstack(q) for q in (m.v, m.n, m.uv, m.c, m.t))
    lo, hi = v.min(0), v.max(0)
    scale = float((hi - lo).max() / 2)
    mid = (hi + lo) / 2
    pos = np.round((v - mid) / scale * 32767).astype("<i2")
    chunks = [
        np.c_[pos, np.zeros(len(v), "<i2")].astype("<i2").tobytes(),
        np.c_[np.round(n * 127), np.zeros(len(v))].astype("i1").tobytes(),
        np.round(np.clip(uv / UV_SCALE, -1, 1) * 32767).astype("<i2").tobytes(),
        np.c_[np.round(np.clip(c, 0, 1) * 255), np.full(len(v), 255)].astype("u1").tobytes(),
        t.astype("<u2" if len(v) < 65536 else "<u4").tobytes(),
    ]
    views, off = [], 0
    for i, b in enumerate(chunks):
        views.append({"buffer": 0, "byteOffset": off, "byteLength": len(b), "target": 34963 if i == 4 else 34962, **({"byteStride": [8, 4, 4, 4][i]} if i < 4 else {})})
        off += len(b)
    blob = b"".join(chunks)
    cnt = len(v)
    doc = {
        "asset": {"version": "2.0", "generator": "tools/garments"}, "extensionsUsed": ["KHR_mesh_quantization"], "extensionsRequired": ["KHR_mesh_quantization"],
        "scene": 0, "scenes": [{"nodes": [0]}],
        "nodes": [{"mesh": 0, "scale": [scale] * 3, "translation": mid.tolist(), "extras": extras}],
        "materials": [{"name": "fabric", "doubleSided": True, "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 0.9}}],
        "meshes": [{"primitives": [{"attributes": {"POSITION": 0, "NORMAL": 1, "TEXCOORD_0": 2, "COLOR_0": 3}, "indices": 4, "material": 0}]}],
        "accessors": [
            {"bufferView": 0, "componentType": 5122, "normalized": True, "count": cnt, "type": "VEC3", "min": pos.min(0).tolist(), "max": pos.max(0).tolist()},
            {"bufferView": 1, "componentType": 5120, "normalized": True, "count": cnt, "type": "VEC3"},
            {"bufferView": 2, "componentType": 5122, "normalized": True, "count": cnt, "type": "VEC2"},
            {"bufferView": 3, "componentType": 5121, "normalized": True, "count": cnt, "type": "VEC4"},
            {"bufferView": 4, "componentType": 5123 if cnt < 65536 else 5125, "count": int(t.size), "type": "SCALAR"}],
        "bufferViews": views, "buffers": [{"byteLength": len(blob)}],
    }
    j = json.dumps(doc, separators=(",", ":")).encode()
    j += b" " * (-len(j) % 4)
    blob += b"\0" * (-len(blob) % 4)
    path.write_bytes(struct.pack("<III", 0x46546C67, 2, 28 + len(j) + len(blob)) + struct.pack("<II", len(j), 0x4E4F534A) + j + struct.pack("<II", len(blob), 0x004E4942) + blob)
    print(f"  {path.name}: {cnt} verts, {path.stat().st_size / 1024:.0f} KB")


def build(name: str) -> None:
    print(name)
    g = GARMENTS[name]()
    g.run()
    wid = weld(g)
    wx = np.zeros((wid.max() + 1, 3))
    np.add.at(wx, wid, g.x)
    wx /= np.bincount(wid)[:, None]
    wt = wid[g.tris]
    wn = smooth_normals(wx, wt)
    ao_w = occlusion(trimesh.Trimesh(wx, wt, process=False), wx, wn)
    x, nrm, ao = wx[wid], wn[wid], ao_w[wid]
    hem = np.concatenate([p.edge_distance("hem") for p in g.panels])
    seam = np.concatenate([p.edge_distance("seam") for p in g.panels])
    if name == "celana":
        hem = np.where(g.uv[:, 1] > -8, np.minimum(hem, 99), hem)
    m = Mesh()
    uv = g.uv + np.array([[0, 0]])
    m.add(x, nrm, uv, np.c_[ao, np.clip(hem / DIST_MAX, 0, 1), np.clip(seam / DIST_MAX, 0, 1)], g.tris)
    rim(m, x, uv, nrm, ao, g.tris, wid)
    extras: dict = {"uvScale": UV_SCALE, "distMax": DIST_MAX, "buttons": []}
    if name.startswith("kemeja"):
        fr = g.panels[0]
        patch(g, m, fr, x, nrm, ao, ((8.0, -20.0), (19.0, -32.5)))
        ys = np.arange(-9.8 if name.endswith("panjang") else -10.0, -70, -9.2)
        i, w = locate(g, fr, np.c_[np.full(len(ys), 1.0), ys])
        p = (x[i] * w[..., None]).sum(1)
        n = (nrm[i] * w[..., None]).sum(1)
        n /= np.linalg.norm(n, axis=1)[:, None]
        extras["buttons"] = [[*np.round(a, 2).tolist(), *np.round(b, 3).tolist()] for a, b in zip(p, n)]
    if name == "tote":
        for z in (5.4, -5.4):
            strap(m, z)
    write_glb(OUT / f"{name}.glb", m, extras)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for item in sys.argv[1:] or GARMENTS:
        build(item)
