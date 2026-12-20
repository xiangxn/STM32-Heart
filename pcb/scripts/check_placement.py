#!/usr/bin/env python3
"""Placement sanity check (run with KiCad's bundled Python 3.9 for pcbnew).

v2 compact board rules:
  * same-side courtyards must not overlap (top vs top, bottom vs bottom at the
    same height; U1 on the back is elevated on female headers so it is exempt);
  * the elevated U1 module body must not overlap BT1 (flush back-side terminal);
  * every pad copper (any layer) must keep clearance to pads of other refs/nets;
  * pads keep 0.5 mm from the board edge; courtyards stay inside the outline.
"""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
import common as C

FPDIR = '/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints'
CUSTOM_FP = os.path.join(C.PCB_DIR, 'heart_lamp.pretty')

_TMP_BOARD = pcbnew.CreateEmptyBoard()


def load_fp(ref):
    lib, name = C.COMPONENTS[ref][0]
    if lib == 'heart_lamp':
        fp = pcbnew.FootprintLoad(CUSTOM_FP, name)
    else:
        fp = pcbnew.FootprintLoad(os.path.join(FPDIR, lib + '.pretty'), name)
    x, y, rot = C.PLACEMENT[ref]
    fp.SetPosition(pcbnew.VECTOR2I_MM(x, y))
    fp.SetOrientationDegrees(rot)
    if C.PLACEMENT_SIDE.get(ref) == 'B':
        _TMP_BOARD.Add(fp)
        fp.Flip(fp.GetPosition(), False)
    return fp


def bbox_of(items):
    minx = miny = 1e9; maxx = maxy = -1e9
    for g in items:
        bb = g.GetBoundingBox()
        minx = min(minx, bb.GetLeft() / 1e6); maxx = max(maxx, bb.GetRight() / 1e6)
        miny = min(miny, bb.GetTop() / 1e6); maxy = max(maxy, bb.GetBottom() / 1e6)
    return (minx, miny, maxx, maxy)


def courtyard(fp):
    gfx = [g for g in fp.GraphicalItems()
           if g.GetLayer() in (pcbnew.F_CrtYd, pcbnew.B_CrtYd)]
    if not gfx:
        return None
    return bbox_of(gfx)


def over(a, b, gap=0.0):
    return (min(a[2], b[2]) - max(a[0], b[0]) > gap and
            min(a[3], b[3]) - max(a[1], b[1]) > gap)


def point_in_poly(x, y, poly):
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]; x2, y2 = poly[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1) + x1):
            inside = not inside
    return inside


def dist_point_seg(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    t = 0 if L2 == 0 else max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / L2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


outline = C.heart_outline_points()


def edge_dist(x, y):
    return min(dist_point_seg(x, y, *outline[i], *outline[(i + 1) % len(outline)])
               for i in range(len(outline)))


fps = {}
for ref in C.COMPONENTS:
    fps[ref] = load_fp(ref)
refs = sorted(fps)
courts = {r: courtyard(fps[r]) for r in refs}
# The 3 mm LED body only needs a 4.4 x 3.2 mm courtyard (KiCad's library courtyard
# is 4.89 x 4.47 mm, which overlaps diagonally at the compact LED pitch). gen_board.py
# writes the same tightened courtyard into the board file (F.CrtYd).
for r in refs:
    if r.startswith('D'):
        ox, oy, _ = C.PLACEMENT[r]
        courts[r] = (ox - 0.93, oy - 1.60, ox + 3.47, oy + 1.60)

# ---- 0. board size ----
xs = [p[0] for p in outline]; ys = [p[1] for p in outline]
bw, bh = max(xs) - min(xs), max(ys) - min(ys)
print('board size: %.2f x %.2f mm' % (bw, bh))
issues = []
if bw > 100.0 or bh > 100.0:
    issues.append('BOARD TOO LARGE: %.2f x %.2f' % (bw, bh))

# ---- 1. same-side courtyard overlaps ----
side = {r: C.PLACEMENT_SIDE.get(r, 'F') for r in refs}
elevated = getattr(C, 'ELEVATED_ON_BACK', set())
for i, a in enumerate(refs):
    if courts[a] is None or a in elevated:
        continue
    for b in refs[i + 1:]:
        if courts[b] is None or b in elevated:
            continue
        if side[a] != side[b]:
            continue
        if over(courts[a], courts[b]):
            ox = min(courts[a][2], courts[b][2]) - max(courts[a][0], courts[b][0])
            oy = min(courts[a][3], courts[b][3]) - max(courts[a][1], courts[b][1])
            issues.append('COURTYARD OVERLAP %s %s: %.2fx%.2fmm' % (a, b, ox, oy))
print('courtyard overlaps:', sum(1 for x in issues if x.startswith('COURTYARD')))

# ---- 1b. elevated module body vs flush back-side parts ----
u1 = fps['U1']
u1bb = bbox_of([u1])  # footprint bounding box incl. pads/silk/courtyard
body = (u1bb[0], u1bb[1], u1bb[2], u1bb[3])
for r in refs:
    if side[r] != 'B' or r in elevated or courts[r] is None:
        continue
    if over(body, courts[r]):
        issues.append('ELEVATED MODULE OVERLAPS BACK PART ' + r)
# exact module outline 53.34 x 22.86 centred on U1 origin
ux, uy, _ = C.PLACEMENT['U1']
mod = (ux - 26.67, uy - 11.43, ux + 26.67, uy + 11.43)
for r in refs:
    if side[r] == 'B' and r != 'U1' and courts[r] is not None and over(mod, courts[r]):
        issues.append('MODULE BODY OVERLAPS BACK PART ' + r)
for (x, y) in ((mod[0], mod[1]), (mod[0], mod[3]), (mod[2], mod[1]), (mod[2], mod[3])):
    if not point_in_poly(x, y, outline):
        issues.append('U1 MODULE BODY OUTSIDE OUTLINE corner (%.1f,%.1f)' % (x, y))

# ---- 2. courtyards inside outline + pads edge clearance ----
for ref in refs:
    if ref in elevated:
        continue
    c = courts[ref]
    if c is None:
        continue
    for (x, y) in [(c[0], c[1]), (c[0], c[3]), (c[2], c[1]), (c[2], c[3])]:
        if not point_in_poly(x, y, outline):
            issues.append('COURTYARD OUTSIDE %s corner (%.1f,%.1f)' % (ref, x, y))
    for p in fps[ref].Pads():
        px, py = p.GetPosition().x / 1e6, p.GetPosition().y / 1e6
        d = edge_dist(px, py)
        half = max(p.GetSize().x, p.GetSize().y) / 1e6 / 2
        if not point_in_poly(px, py, outline):
            issues.append('PAD OUTSIDE %s.%s (%.1f,%.1f)' % (ref, p.GetNumber(), px, py))
        elif d < half + 0.5:
            issues.append('PAD NEAR EDGE %s.%s d=%.2f need=%.2f' % (ref, p.GetNumber(), d, half + 0.5))

# ---- 3. pad copper clearance between different refs (any layer) ----
pads = []
for ref in refs:
    for p in fps[ref].Pads():
        bb = p.GetBoundingBox()
        aabb = (bb.GetLeft() / 1e6, bb.GetTop() / 1e6, bb.GetRight() / 1e6, bb.GetBottom() / 1e6)
        net = C.PIN_NET.get((ref, p.GetNumber()))
        pads.append((ref, p.GetNumber(), net, aabb, p.GetAttribute(), p.GetPosition().x / 1e6, p.GetPosition().y / 1e6))

CLR = 0.20
bad = 0
tight = []
for i in range(len(pads)):
    ra, pa, na, ba, attr_a, _, _ = pads[i]
    for j in range(i + 1, len(pads)):
        rb, pb, nb, bb2, attr_b, _, _ = pads[j]
        if ra == rb:
            continue
        if na is not None and na == nb:
            continue
        dx = max(0.0, max(ba[0], bb2[0]) - min(ba[2], bb2[2]))
        # AABB gap
        gx = max(0.0, max(ba[0], bb2[0]) - min(ba[2], bb2[2]))
        gy = max(0.0, max(ba[1], bb2[1]) - min(ba[3], bb2[3]))
        g = math.hypot(gx, gy)
        if g < CLR:
            bad += 1
            issues.append('PAD CLEARANCE %s.%s(%s) - %s.%s(%s): %.2fmm' % (ra, pa, na, rb, pb, nb, g))
        elif g < 0.6:
            tight.append((g, '%s.%s(%s)' % (ra, pa, na), '%s.%s(%s)' % (rb, pb, nb)))
print('pad clearance violations (<%.2fmm): %d' % (CLR, bad))

# ---- 4. elevated U1 holes vs LED pads/outline specifically ----
if 'U1' in elevated:
    led_pads = [p for p in pads if p[0].startswith('D')]
    for ref, num, net, aabb, attr, px, py in [p for p in pads if p[0] == 'U1']:
        for lr, ln, ln2, la, _, _, _ in led_pads:
            gx = max(0.0, max(aabb[0], la[0]) - min(aabb[2], la[2]))
            gy = max(0.0, max(aabb[1], la[1]) - min(aabb[3], la[3]))
            g = math.hypot(gx, gy)
            if g < 0.25:
                issues.append('U1 HOLE NEAR LED %s.%s - %s.%s: %.2fmm' % (ref, num, lr, ln, g))

tight.sort()
print('tightest pad gaps (<0.6mm, non-violating):')
for g, a, b in tight[:8]:
    print('  %.2fmm %s - %s' % (g, a, b))

print()
if issues:
    print('ISSUES (%d):' % len(issues))
    for x in issues:
        print('  ' + x)
else:
    print('ALL PLACEMENT CHECKS PASSED')
