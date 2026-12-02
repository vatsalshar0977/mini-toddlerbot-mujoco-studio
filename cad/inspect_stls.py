#!/usr/bin/env python3
"""
Render orthographic wireframe/silhouette projections of each STL so the real
geometry can be inspected visually (no numpy/matplotlib needed - pure Pillow).

For every part: top, front and side views, edge-drawn, with a 10 mm grid.
Holes/bores appear as closed ellipse outlines; solid boxes appear as plain
rectangles. That is exactly the difference we need to see.

Output: cad/stl_inspection.png
"""
import math
import struct
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

STL_DIR = Path(__file__).resolve().parent / "stl"
OUT = Path(__file__).resolve().parent / "stl_inspection.png"

PARTS = [
    "torso_shell.stl",
    "head_shell.stl",
    "hip_bracket_L.stl",
    "thigh_link_L.stl",
    "flat_foot_L.stl",
    "arm_link.stl",
    "neck_pan.stl",
]


def read_stl(path):
    d = path.read_bytes()
    n = struct.unpack_from("<I", d, 80)[0]
    o, tris = 84, []
    for _ in range(n):
        v = struct.unpack_from("<12fH", d, o)
        o += 50
        tris.append(((v[3], v[4], v[5]), (v[6], v[7], v[8]), (v[9], v[10], v[11])))
    return tris


def get_font(size, bold=False):
    for p in [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    ]:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def project(tris, ax, ay):
    """Project triangles onto (ax, ay) plane axes."""
    out = []
    for t in tris:
        out.append([(p[ax], p[ay]) for p in t])
    return out


def render_view(tris, ax, ay, size, pad, label, draw, ox, oy, box, color):
    proj = project(tris, ax, ay)
    xs = [p[0] for t in proj for p in t]
    ys = [p[1] for t in proj for p in t]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w, h = max(x1 - x0, 1e-6), max(y1 - y0, 1e-6)
    scale = min((size - 2 * pad) / w, (size - 2 * pad) / h)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2

    def tf(p):
        # flip Y so +Y is up on screen
        return (ox + size / 2 + (p[0] - cx) * scale,
                oy + size / 2 - (p[1] - cy) * scale)

    # 10 mm grid
    step = 10.0
    gx = math.floor(x0 / step) * step
    while gx <= x1:
        a, b = tf((gx, y0)), tf((gx, y1))
        draw.line([a, b], fill=(232, 236, 242), width=1)
        gx += step
    gy = math.floor(y0 / step) * step
    while gy <= y1:
        a, b = tf((x0, gy)), tf((x1, gy))
        draw.line([a, b], fill=(232, 236, 242), width=1)
        gy += step

    # draw every triangle edge -> holes show as curves, solids as boxes
    for t in proj:
        pts = [tf(p) for p in t]
        draw.line([pts[0], pts[1], pts[2], pts[0]], fill=color, width=1)

    draw.rectangle([ox, oy, ox + size, oy + size], outline=(180, 190, 205), width=1)
    f = get_font(13, bold=True)
    draw.text((ox + 6, oy + 4), label, fill=(30, 45, 75), font=f)
    f2 = get_font(11)
    draw.text((ox + 6, oy + size - 16), f"{w:.0f} x {h:.0f} mm", fill=(90, 100, 120), font=f2)
    return scale


def main():
    S, PAD = 250, 26
    COLS = 3
    rows = len(PARTS)
    W = COLS * (S + 18) + 40
    H = 86 + rows * (S + 62) + 20
    img = Image.new("RGB", (W, H), (250, 251, 253))
    draw = ImageDraw.Draw(img)

    draw.rectangle([0, 0, W, 66], fill=(20, 28, 42))
    draw.text((24, 12), "STL Geometry Inspection - what is actually inside cad/stl/", fill=(255, 255, 255), font=get_font(22, bold=True))
    draw.text((24, 42), "10 mm grid. Triangle edges drawn, so a bore/pocket shows as a closed ellipse; a solid box shows as a plain rectangle.",
              fill=(180, 205, 240), font=get_font(13))

    y = 86
    for name in PARTS:
        p = STL_DIR / name
        if not p.exists():
            y += S + 62
            continue
        tris = read_stl(p)
        # bounding box
        xs = [v[0] for t in tris for v in t]
        ys = [v[1] for t in tris for v in t]
        zs = [v[2] for t in tris for v in t]
        fh = get_font(15, bold=True)
        draw.text((24, y - 4), f"{name}", fill=(15, 35, 70), font=fh)
        draw.text((24 + 240, y - 2), f"{len(tris)} triangles   bbox X[{min(xs):.1f},{max(xs):.1f}]  Y[{min(ys):.1f},{max(ys):.1f}]  Z[{min(zs):.1f},{max(zs):.1f}] mm",
                  fill=(90, 100, 120), font=get_font(12))

        render_view(tris, 0, 1, S, PAD, "TOP (X-Y)", draw, 24, y + 20, None, (30, 70, 140))
        render_view(tris, 0, 2, S, PAD, "FRONT (X-Z)", draw, 24 + S + 18, y + 20, None, (150, 40, 40))
        render_view(tris, 1, 2, S, PAD, "SIDE (Y-Z)", draw, 24 + 2 * (S + 18), y + 20, None, (30, 120, 70))
        y += S + 62

    img.save(str(OUT))
    print(f"Generated {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
