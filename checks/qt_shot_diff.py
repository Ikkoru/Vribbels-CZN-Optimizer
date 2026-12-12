"""Where two renders of the same tabs differ: for a style change, the
proof that it moved what it meant to and nothing else.

    python checks/qt_shot.py all BEFORE --real
    (make the change)
    python checks/qt_shot.py all AFTER --real
    python checks/qt_shot_diff.py BEFORE AFTER OUT

BEFORE and AFTER are folders of PNGs of the same names, or two PNGs
(then OUT is a .png, or a folder to hold one named as AFTER is).
For each pair it prints whether they are the same and, where not, each
region that changed, as a box `x0,y0-x1,y1` with its count of changed
pixels; and it writes `OUT/<name>.png`: the AFTER image dimmed, the
changed pixels in magenta, each region boxed. A region is changed
pixels within `JOIN_PX` of each other.

Renders carry what changes on its own between two runs (a "minutes ago"
reading, a clock): such a region is noise, recognised by where it is.
"""

import argparse
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

# Changed pixels this close (in image pixels) count as one region.
JOIN_PX = 12
MARK = (255, 0, 255)
BOX = (0, 255, 255)


def regions(mask):
    """The changed areas of a 1-bit `mask`: [(x0, y0, x1, y1, count)],
    top to bottom. Pixels are binned into JOIN_PX cells, and touching
    cells joined."""
    w, h = mask.size
    cols, rows = (w + JOIN_PX - 1) // JOIN_PX, (h + JOIN_PX - 1) // JOIN_PX
    pixels = mask.load()
    cells = {}
    for y in range(h):
        for x in range(w):
            if pixels[x, y]:
                key = (x // JOIN_PX, y // JOIN_PX)
                cells.setdefault(key, []).append((x, y))
    seen, found = set(), []
    for start in cells:
        if start in seen:
            continue
        stack, members = [start], []
        seen.add(start)
        while stack:
            cx, cy = stack.pop()
            members.extend(cells[(cx, cy)])
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    near = (cx + dx, cy + dy)
                    if near in cells and near not in seen \
                            and 0 <= near[0] < cols and 0 <= near[1] < rows:
                        seen.add(near)
                        stack.append(near)
        xs = [p[0] for p in members]
        ys = [p[1] for p in members]
        found.append((min(xs), min(ys), max(xs), max(ys), len(members)))
    return sorted(found, key=lambda r: (r[1], r[0]))


def compare(before, after, out):
    """Print how `after` differs from `before` and write the marked
    image to `out`. Returns the regions."""
    a = Image.open(before).convert("RGB")
    b = Image.open(after).convert("RGB")
    if a.size != b.size:
        print(f"{after.name}: size {a.size} -> {b.size}")
        return None
    mask = ImageChops.difference(a, b).convert("L").point(
        lambda v: 255 if v else 0).convert("1")
    if mask.getbbox() is None:
        print(f"{after.name}: same")
        return []
    found = regions(mask)
    total = sum(r[4] for r in found)
    print(f"{after.name}: {total} pixels changed, {len(found)} region(s)")
    for x0, y0, x1, y1, count in found:
        print(f"    {x0},{y0}-{x1},{y1}  ({x1 - x0 + 1}x{y1 - y0 + 1}, "
              f"{count} px)")
    marked = Image.blend(b, Image.new("RGB", b.size, (0, 0, 0)), 0.6)
    marked.paste(Image.new("RGB", b.size, MARK), mask=mask)
    draw = ImageDraw.Draw(marked)
    for x0, y0, x1, y1, _count in found:
        draw.rectangle((x0 - 3, y0 - 3, x1 + 3, y1 + 3), outline=BOX)
    out.parent.mkdir(parents=True, exist_ok=True)
    marked.save(out)
    return found


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("out", type=Path)
    opts = parser.parse_args(argv)
    if opts.before.is_file():
        out = opts.out
        if out.suffix.lower() != ".png":
            out = out / opts.after.name
        compare(opts.before, opts.after, out)
        return 0
    names = sorted(p.name for p in opts.before.glob("*.png"))
    for name in names:
        after = opts.after / name
        if not after.exists():
            print(f"{name}: missing from {opts.after}")
            continue
        compare(opts.before / name, after, opts.out / name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
