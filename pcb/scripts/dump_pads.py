#!/usr/bin/env python3
"""Dump all footprint pads (absolute positions/shapes/nets) to pads.json.
Run with KiCad's bundled Python 3.9 (pcbnew)."""
import os, sys, json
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

SHAPES = {0: 'circle', 1: 'rect', 2: 'oval', 3: 'trapezoid', 4: 'roundrect', 5: 'chamfered_rect', 6: 'custom'}
pads = []
for ref in C.COMPONENTS:
    fp = load_fp(ref)
    for p in fp.Pads():
        net = C.PIN_NET.get((ref, p.GetNumber()))
        pos = p.GetPosition()
        size = p.GetSize()
        layers = p.GetLayerSet()
        on_f = layers.Contains(pcbnew.F_Cu)
        on_b = layers.Contains(pcbnew.B_Cu)
        shape = SHAPES.get(int(p.GetShape()), str(int(p.GetShape())))
        pangle = round(p.GetOrientationDegrees() % 360, 2)
        sx = round(size.x / 1e6, 4)
        sy = round(size.y / 1e6, 4)
        if abs(pangle - 90) < 0.5 or abs(pangle - 270) < 0.5:
            sx, sy = sy, sx   # pad is rotated 90/270: swap footprint-size axes
        rr = 0.0
        try:
            rr = p.GetRoundRectCornerRadius() / 1e6
        except Exception:
            pass
        d = {
            'ref': ref, 'num': p.GetNumber(), 'net': net,
            'x': round(pos.x / 1e6, 4), 'y': round(pos.y / 1e6, 4),
            'sx': sx, 'sy': sy,
            'shape': shape, 'rr': round(rr, 4),
            'drill': round(p.GetDrillSize().x / 1e6, 4),
            'f': bool(on_f), 'b': bool(on_b),
            'pth': bool(p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH),
            'angle': round(p.GetOrientationDegrees(), 2),
        }
        pads.append(d)

out = os.path.join(C.PCB_DIR, 'scripts', 'pads.json')
json.dump(pads, open(out, 'w'), indent=1)
print('pads:', len(pads), '->', out)
from collections import Counter
cnt = Counter(p['net'] for p in pads if p['net'])
for n in sorted(cnt): print(f'  {n:8s} {cnt[n]}')
nones = [p for p in pads if not p['net']]
print('unconnected pads:', len(nones), Counter((p['ref']) for p in nones))
