"""Find a free rectangle and report new collisions between independent figures."""
from dataclasses import dataclass
import math

from atlas_tools.geography import _center, _is_visible
from atlas_tools.topology import Architecture


@dataclass(frozen=True)
class Rect:
    uid: str
    lod: int
    left: float
    top: float
    width: float
    height: float
    parent: str

    @property
    def bottom(self):
        return self.top + self.height

    @property
    def right(self):
        return self.left + self.width


def rectangles(arch):
    for uid, cell in arch.cells.items():
        lod = arch.levels[uid]
        geom = cell.find("mxGeometry")
        if lod is None or cell.get("vertex") != "1" or geom is None or not _is_visible(uid, arch):
            continue
        x, y = _center(uid, arch)
        width, height = (float(geom.get(k, 0)) for k in ("width", "height"))
        if width > 0 and height > 0:
            yield Rect(uid, lod, x-width/2, y-height/2, width, height, cell.get("parent"))


def space(data, lod, x, y, width, height, gap=40):
    if not all(math.isfinite(v) for v in (x, y, width, height, gap)) or min(width, height) <= 0 or gap < 0:
        raise ValueError("Нужны конечные координаты, положительные размеры и неотрицательный зазор")
    arch = Architecture(data)
    if f"layer-{lod}" not in arch.cells:
        raise ValueError(f"Нет LOD {lod}")
    top = y
    blocked = []
    for box in sorted(rectangles(arch), key=lambda rect: rect.top):
        if box.lod != lod or box.right + gap <= x or box.left >= x + width + gap:
            continue
        if box.bottom + gap <= top or box.top >= top + height + gap:
            continue
        blocked.append(box.uid)
        top = box.bottom + gap
    return dict(lod=lod, x=x, y=top, width=width, height=height, gap=gap, blockers=blocked)


def collisions(old, new):
    previous = {box.uid: box for box in rectangles(old)}
    rows = list(rectangles(new))
    for i, a in enumerate(rows):
        for b in rows[:i]:
            if a.lod != b.lod or a.parent != b.parent:
                continue
            if previous.get(a.uid) == a and previous.get(b.uid) == b:
                continue
            dx = min(a.right,b.right) - max(a.left,b.left)
            dy = min(a.bottom,b.bottom) - max(a.top,b.top)
            if min(dx,dy) <= 4 or dx*dy < 0.05 * min(a.width*a.height,b.width*b.height):
                continue
            if any(new.objects[r.uid].get("kind") == "window-control" or
                   new.objects[r.uid].get("atlasRole") == "interface" for r in (a,b)):
                continue
            yield f"L{a.lod}: {a.uid} × {b.uid} ({dx:g} × {dy:g})"
