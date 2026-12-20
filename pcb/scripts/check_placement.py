#!/usr/bin/env python3
"""Placement sanity check (run with KiCad's bundled Python 3.9 for pcbnew)."""
import os, sys, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
import common as C

FPDIR = '/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints'
CUSTOM_FP = os.path.join(C.PCB_DIR, 'heart_lamp.pretty')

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

_TMP_BOARD = pcbnew.CreateEmptyBoard()

def courtyard(fp):
    minx = miny = 1e9; maxx = maxy = -1e9
    for g in fp.GraphicalItems():
        if g.GetLayer() in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
            bb = g.GetBoundingBox()
            minx = min(minx, bb.GetLeft()/1e6); maxx = max(maxx, bb.GetRight()/1e6)
            miny = min(miny, bb.GetTop()/1e6); maxy = max(maxy, bb.GetBottom()/1e6)
    return (minx, miny, maxx, maxy)

def point_in_poly(x, y, poly):
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]; x2, y2 = poly[(i+1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2-x1)*(y-y1)/(y2-y1)+x1):
            inside = not inside
    return inside

def dist_point_seg(px, py, x1, y1, x2, y2):
    dx, dy = x2-x1, y2-y1
    L2 = dx*dx+dy*dy
    t = 0 if L2 == 0 else max(0, min(1, ((px-x1)*dx+(py-y1)*dy)/L2))
    return math.hypot(px-(x1+t*dx), py-(y1+t*dy))

outline = C.heart_outline_points()
def edge_dist(x, y):
    return min(dist_point_seg(x, y, *outline[i], *outline[(i+1) % len(outline)]) for i in range(len(outline)))

fps = {}
for ref in C.COMPONENTS:
    fps[ref] = load_fp(ref)

# 1. courtyard overlaps
refs = sorted(fps)
issues = []
for i, a in enumerate(refs):
    ca = courtyard(fps[a])
    for b in refs[i+1:]:
        cb = courtyard(fps[b])
        ox = min(ca[2], cb[2]) - max(ca[0], cb[0])
        oy = min(ca[3], cb[3]) - max(ca[1], cb[1])
        if ox > 0 and oy > 0:
            issues.append(f'COURTYARD OVERLAP {a} {b}: {ox:.2f}x{oy:.2f}mm')
print('\n'.join(issues) if issues else 'No courtyard overlaps')

# 2. courtyard corners inside outline; pads edge clearance
edge_issues = []
for ref in refs:
    fp = fps[ref]
    minx, miny, maxx, maxy = courtyard(fp)
    for (x, y) in [(minx, miny), (minx, maxy), (maxx, miny), (maxx, maxy)]:
        if not point_in_poly(x, y, outline):
            edge_issues.append(f'COURTYARD OUTSIDE {ref} corner ({x:.1f},{y:.1f})')
    for p in fp.Pads():
        px, py = p.GetPosition().x/1e6, p.GetPosition().y/1e6
        d = edge_dist(px, py)
        half = max(p.GetSize().x, p.GetSize().y)/1e6/2 + (p.GetDrillSize().x/1e6)/2*0.0
        need = half + 0.5
        if d < need:
            edge_issues.append(f'PAD NEAR EDGE {ref}.{p.GetNumber()} d={d:.2f} need={need:.2f}')
print('\n'.join(edge_issues) if edge_issues else 'All pads/courtyards inside outline with margin')

# 3. pad-to-pad copper distances between different refs (same net allowed)
def pad_shape_pts(p):
    px, py = p.GetPosition().x/1e6, p.GetPosition().y/1e6
    sx, sy = p.GetSize().x/1e6, p.GetSize().y/1e6
    return px, py, sx, sy, p.GetShape()

pads = []
for ref in refs:
    for p in fps[ref].Pads():
        net = C.PIN_NET.get((ref, p.GetNumber()), None)
        pads.append((ref, p.GetNumber(), net, pad_shape_pts(p), p.GetAttribute()))

def pad_gap(a, b):
    ax, ay, asx, asy, ash = a; bx, by, bsx, bsy, bsh = b
    # approximate pads as rectangles with size; conservative-ish
    dx = max(0.0, abs(ax-bx) - (asx+bsx)/2)
    dy = max(0.0, abs(ay-by) - (asy+bsy)/2)
    return math.hypot(dx, dy)

tight = []
for i in range(len(pads)):
    ra, pa, na, ga, _ = pads[i]
    for j in range(i+1, len(pads)):
        rb, pb, nb, gb, _ = pads[j]
        if ra == rb: continue
        if na is not None and na == nb: continue
        g = pad_gap(ga, gb)
        if g < 0.65:
            tight.append((g, f'{ra}.{pa}', f'{rb}.{pb}', na, nb))
tight.sort()
print('Closest pad gaps (<0.65mm approx; note rectangle approx):')
for g, a, b, na, nb in tight[:20]:
    print(f'  {g:.2f}mm {a}({na}) - {b}({nb})')
