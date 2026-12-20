#!/usr/bin/env python3
"""Independent verification of the generated board (run with KiCad Python 3.9)."""
import os, sys, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
import common as C

board = pcbnew.LoadBoard(os.path.join(C.PCB_DIR, 'heart_lamp.kicad_pcb'))
out = {}
errors = []

fps = {fp.GetReference(): fp for fp in board.GetFootprints()}
out['footprint_count'] = len(fps)
if set(fps) != set(C.COMPONENTS):
    errors.append('footprint set mismatch: %s' % (set(fps) ^ set(C.COMPONENTS)))
if 'SW1' in fps:
    errors.append('SW1 present but should be removed')
if sum(1 for r in fps if r.startswith('D')) != 52:
    errors.append('LED count != 52')

# 1) LED coordinates vs diagram.json
max_err_px = 0.0
max_err_mm = 0.0
worst = None
for i in range(1, 53):
    d = f'D{i}'
    fp = fps[d]
    pos = fp.GetPosition()
    cx = pos.x / 1e6 + 1.27   # LED_D3.0mm body centre is at origin + (1.27, 0)
    cy = pos.y / 1e6
    # invert mapping
    left = (cx - C.MARGIN_X_MM) / C.SCALE_MM_PER_PX + C.X_MIN_PX
    top = (cy - C.MARGIN_Y_MM) / C.SCALE_MM_PER_PX + C.Y_MIN_PX
    wl, wt = C.DIAGRAM_LEDS[d]
    epx = math.hypot(left - wl, top - wt)
    emm = math.hypot((cx - C.LED_POS[d][0]), (cy - C.LED_POS[d][1]))
    if epx > max_err_px:
        max_err_px = epx; worst = d
    max_err_mm = max(max_err_mm, emm)
out['led_count'] = 52
out['led_max_error_px_vs_diagram'] = round(max_err_px, 6)
out['led_max_error_mm_vs_expected'] = round(max_err_mm, 6)
out['led_worst'] = worst
if max_err_px > 0.01:
    errors.append('LED coordinate deviation %.4f px at %s' % (max_err_px, worst))

# 2) pad -> net mapping
bad = []
for ref, fp in fps.items():
    for pad in fp.Pads():
        num = pad.GetNumber()
        netname = pad.GetNetname()
        exp = C.PIN_NET.get((ref, num))
        if exp:
            if netname != C.pcb_net_name(exp):
                bad.append((ref, num, netname, C.pcb_net_name(exp)))
        else:
            if not netname.startswith('unconnected-('):
                bad.append((ref, num, netname, '<unconnected>'))
out['pad_net_mismatches'] = len(bad)
if bad:
    errors.append('pad net mismatches: %s' % bad[:10])

# 3) board outline / dimensions
edges = [d for d in board.GetDrawings() if d.GetLayer() == pcbnew.Edge_Cuts]
out['edge_cut_items'] = len(edges)
xs = []; ys = []
for d in edges:
    for p in (d.GetStart(), d.GetEnd()):
        xs.append(p.x / 1e6); ys.append(p.y / 1e6)
out['board_bbox_mm'] = [round(min(xs), 2), round(min(ys), 2), round(max(xs), 2), round(max(ys), 2)]
out['board_size_mm'] = [round(max(xs) - min(xs), 2), round(max(ys) - min(ys), 2)]
if out['board_size_mm'][0] > 100.0 or out['board_size_mm'][1] > 100.0:
    errors.append('board exceeds 100x100 mm: %s' % out['board_size_mm'])
out['back_side_parts'] = sorted(r for r, fp in fps.items() if fp.IsFlipped())

# 4) tracks/vias statistics
tracks = [t for t in board.GetTracks() if t.GetClass() == 'PCB_TRACK']
vias = [t for t in board.GetTracks() if t.GetClass() == 'PCB_VIA']
length_by_layer = {'F.Cu': 0.0, 'B.Cu': 0.0}
for t in tracks:
    L = math.hypot(t.GetEnd().x - t.GetStart().x, t.GetEnd().y - t.GetStart().y) / 1e6
    length_by_layer[t.GetLayerName()] = length_by_layer.get(t.GetLayerName(), 0.0) + L
out['track_segments'] = len(tracks)
out['track_total_length_mm'] = round(sum(length_by_layer.values()), 1)
out['track_length_by_layer_mm'] = {k: round(v, 1) for k, v in length_by_layer.items()}
out['track_widths_mm'] = sorted(set(round(t.GetWidth() / 1e6, 3) for t in tracks))
out['via_count'] = len(vias)
out['via_widths_mm'] = sorted(set(round(v.GetWidth(pcbnew.F_Cu) / 1e6, 3) for v in vias))
out['via_drills_mm'] = sorted(set(round(v.GetDrillValue() / 1e6, 3) for v in vias))

# 5) zones
zones = list(board.Zones())
out['zones'] = [{'net': z.GetNetname(), 'layer': [board.GetLayerName(l) for l in z.GetLayerSet().Seq()], 'area_mm2': round(z.GetFilledArea() / 1e12, 1)} for z in zones]

# 6) DRC/ERC reports if present
for fn, key in (('drc_report.json', 'drc'), ('erc_report.json', 'erc')):
    p = os.path.join(C.PCB_DIR, 'outputs', fn)
    if os.path.exists(p):
        d = json.load(open(p))
        if key == 'drc':
            out['drc'] = {'violations': len(d.get('violations', [])),
                          'unconnected': len(d.get('unconnected_items', [])),
                          'schematic_parity': len(d.get('schematic_parity', []))}
            if out['drc']['violations'] or out['drc']['unconnected'] or out['drc']['schematic_parity']:
                errors.append('DRC issues: %s' % out['drc'])
        else:
            n = sum(len(sh.get('violations', [])) for sh in d.get('sheets', []))
            out['erc_violations'] = n
            if n:
                errors.append('ERC violations: %d' % n)

out['errors'] = errors
out['status'] = 'PASS' if not errors else 'FAIL'
json.dump(out, open(os.path.join(C.PCB_DIR, 'outputs', 'verification.json'), 'w'), indent=2)
print(json.dumps(out, indent=2, ensure_ascii=False))
sys.exit(0 if not errors else 1)
