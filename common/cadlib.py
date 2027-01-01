"""Shared CadQuery helpers for the bench models. Units: mm, Z up, front toward -Y."""
import cadquery as cq, json


def box(x0, y0, z0, x1, y1, z1, fillet=0):
    b = cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))
    if fillet:
        b = b.edges("|Z").fillet(fillet)
    return b


def cyl(x, y, z0, d, h, axis="Z"):
    if axis == "Z":
        return cq.Workplane("XY").circle(d / 2).extrude(h).translate((x, y, z0))
    if axis == "X":   # (x=start, y, z0=z)
        return cq.Workplane("YZ").circle(d / 2).extrude(h).translate((x, y, z0))
    if axis == "Y":
        return cq.Workplane("XZ").circle(d / 2).extrude(-h).translate((x, y, z0))


def union_all(shapes):
    out = shapes[0]
    for s in shapes[1:]:
        out = out.union(s)
    return out


def save(name, parts, colors, prefix):
    asm = cq.Assembly(name=name)
    for n, p in parts.items():
        asm.add(p, name=n, color=cq.Color(*colors[n]))
    asm.save(f"{prefix}.step")
    bom = {}
    allb = None
    for n, p in parts.items():
        bb = p.val().BoundingBox()
        bom[n] = {"size_mm": [round(bb.xlen, 1), round(bb.ylen, 1), round(bb.zlen, 1)]}
        allb = bb if allb is None else allb.add(bb)
    bom["_overall"] = {"size_mm": [round(allb.xlen, 1), round(allb.ylen, 1), round(allb.zlen, 1)]}
    json.dump(bom, open(f"{prefix}_parts.json", "w"), indent=1)
    print(name, bom["_overall"], len(parts), "parts")
