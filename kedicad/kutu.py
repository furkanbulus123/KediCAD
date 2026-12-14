"""The TRUE bounding box of a shape.

WHY. `Shape.BoundBox` is not exact on curved faces: OCC boxes the control
points of the surface, not the surface. Measured (2026-12-14): a 30 mm
handle with rounded ends read 32.47 mm after the file was reopened, and an
imported STEP part 5.00 mm high read 6.83. Once the shape has been drawn it
errs the other way (29.90), because then the display mesh is boxed. The
model takes these numbers as measurements and sizes the next part by them.

`optimalBoundingBox` is exact but costs about 1 ms per curved face, so it
only runs when the cheap box cannot be proven right, and is remembered.
"""

AZAMI_YUZ = 1500          # beyond this the exact box would stall the panel
_PAY = 1e-6
_AZAMI_KAYIT = 1000
_kayit: dict = {}


def _alti(b) -> tuple:
    return (b.XMin, b.YMin, b.ZMin, b.XMax, b.YMax, b.ZMax)


def gercek_kutu(sekil):
    """The exact bounding box; the plain one if it cannot be computed."""
    b = sekil.BoundBox
    try:
        yuz = len(sekil.Faces)
        if yuz > AZAMI_YUZ or not b.isValid() or b.DiagonalLength > 1e7:
            return b
        # The corners lie ON the shape. If they already span the box, the
        # box is exact (every flat-sided part ends here, for free).
        k = [v.Point for v in sekil.Vertexes]
        if k and not any(abs(x - y) > _PAY for x, y in zip(_alti(b), (
                min(p.x for p in k), min(p.y for p in k), min(p.z for p in k),
                max(p.x for p in k), max(p.y for p in k),
                max(p.z for p in k)))):
            # Only the DISPLAY mesh can make the plain box too small, and
            # that needs a curved edge or face.
            if all(type(f.Surface).__name__ == "Plane" for f in sekil.Faces) \
                    and all(type(e.Curve).__name__ in ("Line", "LineSegment")
                            for e in sekil.Edges):
                return b
        anahtar = (sekil.hashCode(), yuz, _alti(b))
        if anahtar not in _kayit:
            o = sekil.optimalBoundingBox(False, False)
            if not o.isValid():
                return b
            if len(_kayit) >= _AZAMI_KAYIT:
                _kayit.clear()
            _kayit[anahtar] = o
        return _kayit[anahtar]
    except Exception:                                            # noqa: BLE001
        return b
