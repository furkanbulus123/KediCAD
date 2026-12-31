"""Do two closed triangle meshes share volume (STL in STL, STL in a solid).

FreeCAD's booleans need solids, so a pair with a mesh used to end in "NOT
RUN". `Mesh.intersect` exists but its volume is wrong (measured: 2583 mm3
where 2000 is right), so it is not used.

HOW. Parallel lines are sent through the box both parts share, along X, Y and
Z. Where a line is inside BOTH meshes at once there is common volume; the
lengths add up to it. Entering and leaving are counted by the side of the
triangle, so cavities and overlapping bodies in one mesh are right too.

THE LIMIT. A mesh is only as exact as its triangles: a 20 mm shaft in a 20 mm
hole overlaps by a few hundredths because the two circles are cut into
different corners. Overlap thinner than PAY is therefore called contact.
"""

from __future__ import annotations

PAY = 0.1                 # mm, thinner overlap is the mesh's own rounding
AZAMI_UCGEN = 500_000
SUTUN = 32                # lines per side of the shared box
_YAKIN_KUTU = 24          # contact curves looked at closely
_DERINLIK_NOKTASI = 120


def hacim(np, T) -> float:
    return float(np.einsum("ij,ij->i", T[:, 0],
                           np.cross(T[:, 1], T[:, 2])).sum() / 6.0)


def hazirla(np, noktalar, yuzler):
    """(n, 3, 3) triangles that face outward."""
    P = np.array([(p.x, p.y, p.z) for p in noktalar], dtype=float)
    T = P[np.array(yuzler, dtype=int)]
    return T[:, ::-1] if hacim(np, T) < 0 else T


def _gecisler(np, T, w, lo, adim, n):
    """Where the lines along axis `w` cross the triangles: line, height, +-1."""
    u, v = (w + 1) % 3, (w + 2) % 3
    U = (T[:, :, u] - lo[u]) / adim[u] - 0.5137      # off the round numbers:
    V = (T[:, :, v] - lo[v]) / adim[v] - 0.4871      # no line hits an edge
    i0 = np.clip(np.ceil(U.min(1)), 0, n).astype(int)
    i1 = np.clip(np.floor(U.max(1)), -1, n - 1).astype(int)
    j0 = np.clip(np.ceil(V.min(1)), 0, n).astype(int)
    j1 = np.clip(np.floor(V.max(1)), -1, n - 1).astype(int)
    ni, nj = np.maximum(i1 - i0 + 1, 0), np.maximum(j1 - j0 + 1, 0)
    adet = ni * nj
    k = np.repeat(np.arange(len(T)), adet)
    sira = np.arange(len(k)) - np.repeat(np.cumsum(adet) - adet, adet)
    i, j = i0[k] + sira // np.maximum(nj[k], 1), j0[k] + sira % np.maximum(nj[k], 1)
    U, V, W = U[k], V[k], T[:, :, w][k]
    du1, dv1 = U[:, 1] - U[:, 0], V[:, 1] - V[:, 0]
    du2, dv2 = U[:, 2] - U[:, 0], V[:, 2] - V[:, 0]
    alan = du1 * dv2 - du2 * dv1
    with np.errstate(divide="ignore", invalid="ignore"):
        pu, pv = i - U[:, 0], j - V[:, 0]
        b1 = (pu * dv2 - du2 * pv) / alan
        b2 = (du1 * pv - pu * dv1) / alan
        tamam = (alan != 0) & (b1 >= 0) & (b2 >= 0) & (b1 + b2 <= 1)
        z = W[:, 0] + b1 * (W[:, 1] - W[:, 0]) + b2 * (W[:, 2] - W[:, 0])
    return ((i * n + j)[tamam], z[tamam],
            np.where(alan > 0, -1, 1)[tamam])


def _ortak(np, A, B, lo, hi, n):
    """(volume, midpoints, lengths) of the stretches inside both meshes."""
    adim = (hi - lo) / n
    hacimler, noktalar, boylar = [], [], []
    for w in range(3):
        u, v = (w + 1) % 3, (w + 2) % 3
        ca, za, sa = _gecisler(np, A, w, lo, adim, n)
        cb, zb, sb = _gecisler(np, B, w, lo, adim, n)
        c, z = np.concatenate((ca, cb)), np.concatenate((za, zb))
        da = np.concatenate((sa, np.zeros_like(sb)))
        db = np.concatenate((np.zeros_like(sa), sb))
        # A line that does not come out again went through a flaw: ignored.
        iyi = ((np.bincount(c, da, n * n) == 0)
               & (np.bincount(c, db, n * n) == 0))[c]
        c, z, da, db = c[iyi], z[iyi], da[iyi], db[iyi]
        s = np.lexsort((z, c))
        c, z = c[s], z[s]
        ic = ((np.cumsum(da[s]) > 0) & (np.cumsum(db[s]) > 0))[:-1]
        ic &= (c[1:] == c[:-1]) & (z[1:] - z[:-1] > 1e-6)
        boy = (z[1:] - z[:-1])[ic]
        p = np.empty((len(boy), 3))
        p[:, w] = ((z[1:] + z[:-1]) / 2)[ic]
        p[:, u] = lo[u] + (c[:-1][ic] // n + 0.5137) * adim[u]
        p[:, v] = lo[v] + (c[:-1][ic] % n + 0.4871) * adim[v]
        hacimler.append(float(boy.sum() * adim[u] * adim[v]))
        noktalar.append(p)
        boylar.append(boy)
    return (sorted(hacimler)[1], np.concatenate(noktalar),
            np.concatenate(boylar))


def _uzaklik(np, p, T) -> float:
    """Distance from a point to the nearest triangle."""
    en = np.inf
    if not len(T):                 # the shared box is deep inside this one
        return en
    n = np.cross(T[:, 1] - T[:, 0], T[:, 2] - T[:, 0])
    ic = np.ones(len(T), dtype=bool)
    for i in range(3):
        a, k = T[:, i], T[:, (i + 1) % 3] - T[:, i]
        q = p - a
        t = np.clip(np.einsum("ij,ij->i", q, k)
                    / np.maximum(np.einsum("ij,ij->i", k, k), 1e-30), 0, 1)
        en = min(en, float(np.linalg.norm(q - t[:, None] * k, axis=1).min()))
        ic &= np.einsum("ij,ij->i", np.cross(k, q), n) >= 0
    if ic.any():
        n = n[ic]
        boy = np.linalg.norm(n, axis=1)
        duz = np.abs(np.einsum("ij,ij->i", p - T[ic, 0], n))
        en = min(en, float((duz[boy > 0] / boy[boy > 0]).min(initial=np.inf)))
    return en


def _kalinlik(np, A, B, noktalar, boylar, lo, hi):
    """(thickness, where) of the common part at its thickest sampled spot."""
    def yakin(T):
        return T[((T.min(1) <= hi) & (T.max(1) >= lo)).all(1)]
    A, B = yakin(A), yakin(B)
    say = int(min(_DERINLIK_NOKTASI, max(12, 2e7 // (len(A) + len(B) + 1))))
    sira = np.argsort(-boylar)
    secim = np.unique(np.concatenate((
        sira[:say // 2], sira[::max(1, len(sira) // (say // 2))])))
    en, yer = 0.0, noktalar[sira[0]]
    for p in noktalar[secim]:
        # Triangles outside the shared box are never nearer than its sides.
        kenar = float(min((p - lo).min(), (hi - p).min()))
        if 2 * kenar <= en:
            continue
        d = 2 * min(kenar, _uzaklik(np, p, A), _uzaklik(np, p, B))
        if d > en:
            en, yer = d, p
    return en, yer


def _temas_kutulari(np, A, B, lo, hi):
    """Boxes around the curves where the two surfaces meet."""
    import Mesh

    def ag(T):
        T = T[((T.min(1) <= hi + PAY) & (T.max(1) >= lo - PAY)).all(1)]
        return Mesh.Mesh(T.reshape(-1, 3).tolist()) if len(T) else None
    a, b = ag(A), ag(B)
    if a is None or b is None:
        return []
    kutular = []
    for cizgi in a.section(b):
        P = np.array([tuple(p) for p in cizgi], dtype=float)
        if len(P):
            kutular.append((np.maximum(P.min(0) - 2 * PAY, lo),
                            np.minimum(P.max(0) + 2 * PAY, hi)))
    kutular.sort(key=lambda k: -float((k[1] - k[0]).max()))
    return kutular


def olc(np, A, B) -> dict:
    """{"hacim", "kalinlik", "yer", "temas"} for two triangle arrays.

    "kalinlik" > PAY means they pass through each other.
    """
    d = {"hacim": 0.0, "kalinlik": 0.0, "yer": None, "temas": False}
    lo = np.maximum(A.min((0, 1)), B.min((0, 1)))
    hi = np.minimum(A.max((0, 1)), B.max((0, 1)))
    if (hi - lo <= 1e-6).any():
        d["temas"] = bool((hi - lo > -1e-6).all())
        return d
    d["hacim"], P, L = _ortak(np, A, B, lo, hi, SUTUN)
    if len(P):
        d["kalinlik"], d["yer"] = _kalinlik(np, A, B, P, L, lo, hi)
    if d["kalinlik"] <= PAY:
        # A pin tip in a big part fits between the lines. Where the surfaces
        # cross there is a curve, so look closely there.
        for k_lo, k_hi in _temas_kutulari(np, A, B, lo, hi)[:_YAKIN_KUTU]:
            d["temas"] = True
            if (k_hi - k_lo <= 1e-6).any():
                continue
            h, P, L = _ortak(np, A, B, k_lo, k_hi, 16)
            if not len(P):
                continue
            kal, yer = _kalinlik(np, A, B, P, L, lo, hi)
            if kal > d["kalinlik"]:
                d["kalinlik"], d["yer"] = kal, yer
                d["hacim"] = max(d["hacim"], h)
            if kal > PAY:
                break
    d["temas"] = d["temas"] or d["kalinlik"] > 0
    return d
