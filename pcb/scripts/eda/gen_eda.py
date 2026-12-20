#!/usr/bin/env python3
"""Generate a native JLCEDA Pro (嘉立创EDA专业版) .eprj3 project from the KiCad design.

Sources (all inside pcb/):
  heart_lamp.kicad_pcb, heart_lamp.kicad_sch, scripts/pads.json,
  outputs/heart_lamp.net, scripts/eda/boilerplate.json (board/footprint boilerplate)

Output:
  pcb/easyeda/heart_lamp/heart_lamp.eprj3
  pcb/easyeda/heart_lamp/sch/Schematic1/P1.esch2, Schematic1.ecfg
  pcb/easyeda/heart_lamp/pcb/PCB1.epcb2
"""
import os, sys, json, math, hashlib, time, shutil

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from kicad_parse import parse, find, find_all, atoms

PCB_DIR = os.path.dirname(os.path.dirname(HERE))
OUT_ROOT = os.path.join(PCB_DIR, 'easyeda')
PROJ_NAME = 'heart_lamp'
PROJ_DIR = os.path.join(OUT_ROOT, PROJ_NAME)
SCH_NAME = 'Schematic1'
PAGE_NAME = 'P1'
PCB_NAME = 'PCB1'

S = 39.37007874      # mm -> mil
SU = 3.937007874     # mm -> schematic 10-mil units
CLIENT = '214bcb7045dd5d3b'
EDITV = '4.1.128'
OWNER = '0819f05c4eef4c71ace90d822a990e87'
NOW = int(time.time() * 1000)


def r4(x):
    return round(float(x) + 0.0, 4)


def r3(x):
    return round(float(x) + 0.0, 3)


def uid(tag):
    return hashlib.md5(('heart_lamp_eda/' + tag).encode('utf-8')).hexdigest()[:16]


def norm_net(n):
    if n is None:
        return None
    return n[1:] if n.startswith('/') else n


BOARD_UUID = uid('board')
SCH_UUID = uid('sch/Schematic1')
SHEET_UUID = uid('sch/Schematic1/P1')
PCB_UUID = uid('pcb/PCB1')

BP = json.load(open(os.path.join(HERE, 'boilerplate.json'), encoding='utf-8'))


# ---------------------------------------------------------------------------
# record container helpers
# ---------------------------------------------------------------------------
def jd(obj):
    return json.dumps(obj, separators=(',', ':'), ensure_ascii=False)


class Doc:
    """One document section (DOCHEAD + records). Tickets increase per document."""

    def __init__(self):
        self.lines = []
        self.ticket = 1

    def dochead(self, body):
        self.lines.append(jd({"type": "DOCHEAD", "ticket": self.ticket}) + '||' + jd(body) + '|')
        self.ticket += 1

    def add(self, typ, id_, body):
        self.ticket += 1
        head = {"type": typ, "ticket": self.ticket}
        if id_ is not None:
            head["id"] = id_
        payload = '' if body is None else jd(body)
        return jd(head) + '||' + payload + '|'

    def rec(self, typ, id_, body):
        self.lines.append(self.add(typ, id_, body))

    def dochead_body(self, dtype, uuid_):
        return {"docType": dtype, "client": CLIENT, "uuid": uuid_,
                "updateTime": NOW, "version": str(NOW), "editVersion": EDITV, "user": {}}


# ---------------------------------------------------------------------------
# KiCad parsing
# ---------------------------------------------------------------------------
def kfile(name):
    return open(os.path.join(PCB_DIR, name), encoding='utf-8').read()


print('parsing KiCad files ...')
pcb = parse(kfile('heart_lamp.kicad_pcb'))
sch = parse(kfile('heart_lamp.kicad_sch'))
net = parse(kfile('outputs/heart_lamp.net'))
pads_json = json.load(open(os.path.join(PCB_DIR, 'scripts', 'pads.json'), encoding='utf-8'))

# --- board extent from Edge.Cuts -------------------------------------------------
edge_lines = []
for gl in find_all(pcb, 'gr_line'):
    lay = find(gl, 'layer')
    if lay and lay[1] == 'Edge.Cuts':
        st = find(gl, 'start'); en = find(gl, 'end')
        edge_lines.append((float(st[1]), float(st[2]), float(en[1]), float(en[2])))
assert edge_lines, 'no Edge.Cuts gr_line found'
xs = [p for l in edge_lines for p in (l[0], l[2])]
ys = [p for l in edge_lines for p in (l[1], l[3])]
X0, Y0 = min(xs), max(ys)
XMIN, XMAX, YMIN, YMAX = min(xs), max(xs), min(ys), max(ys)


def ew(x_mm, y_mm):
    """KiCad board mm (Y down) -> EasyEDA PCB mil (Y up, origin bottom-left)."""
    return r4((x_mm - X0) * S), r4((Y0 - y_mm) * S)


# --- schematic: lib symbols ------------------------------------------------------
libs = find(sch, 'lib_symbols')
libmap = {s[1]: s for s in find_all(libs, 'symbol')}


def stroke_width(node):
    st = find(node, 'stroke')
    if st:
        w = find(st, 'width')
        if w:
            return float(w[1])
    return 0.254


def fill_type(node):
    f = find(node, 'fill')
    if f and len(f) > 1:
        if isinstance(f[1], list):
            ft = find(f, 'type')
            return ft[1] if ft else 'none'
        return f[1]
    return 'none'


def pin_hidden(pnode):
    for a in pnode:
        if isinstance(a, str) and a == 'hide':
            return True
        if isinstance(a, list) and a and a[0] == 'hide':
            if len(a) == 1 or a[1] in ('yes', 'true'):
                return True
    return False


def parse_lib_symbol(sym):
    """Return {'shapes': [...], 'pins': [...]} in KiCad lib coords (mm, Y-up)."""
    shapes = []
    pins = []
    subs = find_all(sym, 'symbol')
    if not subs:
        subs = [sym]
    for sub in subs:
        name = sub[1] if len(sub) > 1 and isinstance(sub[1], str) else ''
        unit, style = 1, 1
        parts = name.rsplit('_', 2)
        if len(parts) == 3 and parts[1].isdigit() and parts[2].isdigit():
            unit, style = int(parts[1]), int(parts[2])
        if unit not in (0, 1) or style not in (0, 1):
            continue
        for it in sub:
            if not isinstance(it, list) or not it:
                continue
            t = it[0]
            if t == 'rectangle':
                st = find(it, 'start'); en = find(it, 'end')
                shapes.append(('rect', float(st[1]), float(st[2]), float(en[1]), float(en[2]),
                               stroke_width(it), fill_type(it)))
            elif t == 'polyline':
                pts = [(float(p[1]), float(p[2])) for p in find_all(find(it, 'pts'), 'xy')]
                shapes.append(('poly', pts, stroke_width(it), fill_type(it)))
            elif t == 'circle':
                ce = find(it, 'center')
                cx, cy = float(ce[1]), float(ce[2])
                rn = find(it, 'radius')
                if rn is not None:
                    rad = float(rn[1])
                else:
                    en = find(it, 'end')
                    rad = math.hypot(float(en[1]) - cx, float(en[2]) - cy)
                shapes.append(('circle', cx, cy, rad, stroke_width(it), fill_type(it)))
            elif t == 'pin':
                etype = it[1]
                at = find(it, 'at')
                x = float(at[1]); y = float(at[2])
                ang = float(at[3]) if len(at) > 3 else 0.0
                ln = find(it, 'length')
                length = float(ln[1]) if ln else 2.54
                nm = find(it, 'name'); num = find(it, 'number')
                pins.append({
                    'num': num[1] if num else '', 'name': nm[1] if nm else '',
                    'x': x, 'y': y, 'ang': ang, 'length': length,
                    'etype': etype, 'hidden': pin_hidden(it),
                })
    return {'shapes': shapes, 'pins': pins}


# --- schematic: placed components -------------------------------------------------
props_of = lambda s: {p[1]: p for p in find_all(s, 'property')}


def prop_at(prop):
    a = find(prop, 'at')
    return (float(a[1]), float(a[2]), float(a[3]) if len(a) > 3 else 0.0)


sch_comps = []
for s in find_all(sch, 'symbol'):
    lib_id = find(s, 'lib_id')[1]
    pr = props_of(s)
    ref = pr['Reference'][2]
    if ref.startswith('#'):
        continue  # power symbols / PWR_FLAG -> replaced by net labels on pin stubs
    at = find(s, 'at')
    value = pr['Value'][2] if 'Value' in pr else ''
    fp = pr['Footprint'][2] if 'Footprint' in pr else ''
    mpn = pr['MPN'][2] if 'MPN' in pr else ''
    desc = pr['Description'][2] if 'Description' in pr else ''
    ref_at = prop_at(pr['Reference'])
    val_at = prop_at(pr['Value']) if 'Value' in pr else ref_at
    sch_comps.append({
        'ref': ref, 'lib_id': lib_id, 'value': value, 'footprint': fp,
        'mpn': mpn, 'desc': desc,
        'x': float(at[1]), 'y': float(at[2]), 'rot': float(at[3]) if len(at) > 3 else 0.0,
        'ref_at': ref_at, 'val_at': val_at,
    })
sch_comps.sort(key=lambda c: c['ref'])
print('  schematic real components:', len(sch_comps))

# --- netlist pin -> net -------------------------------------------------------------
pin_net = {}
nets_section = find(net, 'nets')
for n in find_all(nets_section, 'net'):
    nm = find(n, 'name')[1]
    if nm.startswith('unconnected-'):
        continue
    ee_name = norm_net(nm)
    for node in find_all(n, 'node'):
        ref = find(node, 'ref')[1]
        pin = find(node, 'pin')[1]
        if ref.startswith('#'):
            continue
        pin_net[(ref, pin)] = ee_name
print('  connected component pins (netlist):', len(pin_net))

# --- PCB: footprints ----------------------------------------------------------------
pcb_fps = {}
for fp in find_all(pcb, 'footprint'):
    pr = props_of(fp)
    ref = pr['Reference'][2]
    at = find(fp, 'at')
    lay = find(fp, 'layer')[1]
    pcb_fps[ref] = {
        'lib': fp[1], 'x': float(at[1]), 'y': float(at[2]),
        'rot': float(at[3]) if len(at) > 3 else 0.0,
        'layer': lay, 'node': fp,
        'ref_at': prop_at(pr['Reference']) if 'Reference' in pr else (0.0, 0.0, 0.0),
    }
assert set(pcb_fps) == set(c['ref'] for c in sch_comps), 'sch/pcb component sets differ'

# pads by ref from pads.json (absolute world positions, world-axis sizes)
pads_by_ref = {}
for p in pads_json:
    pads_by_ref.setdefault(p['ref'], []).append(p)


# --- PCB: tracks / vias / zone / texts ---------------------------------------------
segments = []
for sg in find_all(pcb, 'segment'):
    st = find(sg, 'start'); en = find(sg, 'end')
    segments.append({
        'x1': float(st[1]), 'y1': float(st[2]), 'x2': float(en[1]), 'y2': float(en[2]),
        'w': float(find(sg, 'width')[1]), 'layer': find(sg, 'layer')[1],
        'net': norm_net(find(sg, 'net')[1]),
    })
vias = []
for v in find_all(pcb, 'via'):
    at = find(v, 'at')
    vias.append({
        'x': float(at[1]), 'y': float(at[2]),
        'size': float(find(v, 'size')[1]), 'drill': float(find(v, 'drill')[1]),
        'net': norm_net(find(v, 'net')[1]),
    })
zone = find(pcb, 'zone')
zone_pts = []
if zone:
    pg = find(zone, 'polygon')
    zone_pts = [(float(p[1]), float(p[2])) for p in find_all(find(pg, 'pts'), 'xy')]
    zone_net = norm_net(find(zone, 'net')[1])
    zone_layer = find(zone, 'layer')[1]

gr_texts = []
for t in find_all(pcb, 'gr_text'):
    at = find(t, 'at')
    eff = find(t, 'effects')
    font = find(eff, 'font') if eff else None
    size = find(font, 'size') if font else None
    thick = find(font, 'thickness') if font else None
    just = find(eff, 'justify') if eff else None
    gr_texts.append({
        'text': t[1], 'x': float(at[1]), 'y': float(at[2]),
        'rot': float(at[3]) if len(at) > 3 else 0.0,
        'layer': find(t, 'layer')[1],
        'size': float(size[1]) if size else 1.0,
        'thick': float(thick[1]) if thick else 0.15,
        'mirror': bool(just and 'mirror' in just),
    })


# ---------------------------------------------------------------------------
# Device grouping
# ---------------------------------------------------------------------------
def short_name(full):
    return full.split(':', 1)[1] if ':' in full else full


def dev_prefix(ref):
    return ''.join(ch for ch in ref if ch.isalpha())


for c in sch_comps:
    c['sym_name'] = short_name(c['lib_id'])
    c['fp_name'] = short_name(c['footprint'])

# device key: same symbol + footprint + value -> same device
devices = {}          # key -> dict
ref_to_dev = {}
for c in sch_comps:
    key = (c['sym_name'], c['fp_name'], c['value'], c['desc'], c['mpn'])
    if key not in devices:
        name = c['value'] if c['value'] else c['fp_name']
        devices[key] = {
            'key': key, 'name': name, 'sym_name': c['sym_name'],
            'fp_name': c['fp_name'], 'value': c['value'], 'desc': c['desc'],
            'mpn': c['mpn'], 'prefix': dev_prefix(c['ref']),
            'refs': [],
        }
    ref_to_dev[c['ref']] = key
    devices[key]['refs'].append(c['ref'])

# device identity: one device per (symbol, footprint, value, description, mpn)
for key, d in devices.items():
    d['sym_uuid'] = uid('sym/' + d['sym_name'])
    d['fp_uuid'] = uid('fp/' + d['fp_name'])
    d['dev_uuid'] = uid('dev/' + d['sym_name'] + '/' + d['fp_name'] + '/' + d['name'] + '/' + d['desc'] + '/' + d['mpn'])

# gge ids: shared between schematic & pcb per reference
gge_of = {c['ref']: 'gge%d' % (i + 1) for i, c in enumerate(sch_comps)}


# ---------------------------------------------------------------------------
# SYMBOL doc generation (from KiCad lib symbol)
# ---------------------------------------------------------------------------
PIN_TYPE_MAP = {
    'input': 'IN', 'output': 'OUT', 'bidirectional': 'BI', 'passive': 'PASSIVE',
    'free': 'PASSIVE', 'power_in': 'POWER', 'power_out': 'POWER',
    'open_collector': 'OPEN_COLLECTOR', 'open_emitter': 'OPEN_EMITTER',
    'tri_state': 'HIZ', 'unspecified': 'UNDEFINED', 'no_connect': 'UNDEFINED',
}


def make_symbol_doc(sym_name, sym_uuid):
    """Build SYMBOL doc lines; returns (doc_lines, pin_elem_ids{num: elem_id})."""
    lib = libmap[sym_name] if sym_name in libmap else None
    if lib is None:
        # lib_id in schematic is e.g. 'Device:R'; libmap keys are full 'Device:R'
        for k, v in libmap.items():
            if short_name(k) == sym_name:
                lib = v; break
    assert lib is not None, 'lib symbol not found: ' + sym_name
    data = parse_lib_symbol(lib)
    doc = Doc()
    doc.dochead(doc.dochead_body('SYMBOL', sym_uuid))
    part_id = sym_name + '.1'
    # bounds in EE units
    bxs = []; bys = []
    for sh in data['shapes']:
        if sh[0] == 'rect':
            bxs += [sh[1] * SU, sh[3] * SU]; bys += [sh[2] * SU, sh[4] * SU]
        elif sh[0] == 'poly':
            for px, py in sh[1]:
                bxs.append(px * SU); bys.append(py * SU)
        elif sh[0] == 'circle':
            bxs += [(sh[1] - sh[3]) * SU, (sh[1] + sh[3]) * SU]
            bys += [(sh[2] - sh[3]) * SU, (sh[2] + sh[3]) * SU]
    for p in data['pins']:
        px, py = p['x'] * SU, p['y'] * SU
        bxs.append(px); bys.append(py)
        a = math.radians(p['ang'])
        bxs.append(px + p['length'] * SU * math.cos(a))
        bys.append(py + p['length'] * SU * math.sin(a))
    if not bxs:
        bxs = [-10, 10]; bys = [-10, 10]
    bbox = [r3(min(bxs) - 1), r3(min(bys) - 1), r3(max(bxs) + 1), r3(max(bys) + 1)]
    doc.rec('META', 'META', {"title": sym_name, "description": "", "tags": [],
                              "docType": 2, "source": ""})
    doc.rec('CANVAS', 'CANVAS', {"originX": 0, "originY": 0, "yAxisDirection": "up"})
    doc.rec('PART', part_id, {"BBOX": bbox, "title": part_id})

    elem = [0]

    def new_id():
        elem[0] += 1
        return 'e%d' % elem[0]

    base_attr = {"partId": part_id, "groupId": "", "locked": False, "keyVisible": False,
                 "valueVisible": False, "x": None, "y": None, "rotation": 0,
                 "color": None, "fillColor": None, "fontFamily": None, "fontSize": None,
                 "strikeout": False, "underline": False, "italic": False,
                 "fontWeight": False, "align": "LEFT_BOTTOM", "version": "2.0",
                 "yAxisDirection": "up"}
    # Symbol + Designator template attrs (like the 4.1.128 client writes)
    for key, val in (('Symbol', sym_name), ('Designator', dev_prefix_for_symbol(sym_name) + '?')):
        aid = new_id()
        a = dict(base_attr); a.update({'zIndex': elem[0], 'parentId': '', 'key': key,
                                       'value': val, 'rotation': 0})
        doc.rec('ATTR', aid, a)

    # graphics
    for sh in data['shapes']:
        if sh[0] == 'rect':
            _, x1, y1, x2, y2, sw, ft = sh
            eid = new_id()
            filled = ft not in ('none', None)
            doc.rec('RECT', eid, {
                "partId": part_id, "groupId": "", "locked": False, "zIndex": elem[0],
                "dotX1": r3(x1 * SU), "dotY1": r3(y1 * SU), "dotX2": r3(x2 * SU), "dotY2": r3(y2 * SU),
                "radiusX": 0, "radiusY": 0, "rotation": 0, "strokeColor": None,
                "strokeStyle": "SOLID", "fillColor": None,
                "strokeWidth": 1, "fillStyle": "SOLID" if filled else "NONE"})
        elif sh[0] == 'poly':
            _, pts, sw, ft = sh
            eid = new_id()
            filled = ft not in ('none', None)
            doc.rec('POLY', eid, {
                "partId": part_id, "groupId": "", "locked": False, "zIndex": elem[0],
                "points": [{"x": r3(px * SU), "y": r3(py * SU)} for px, py in pts],
                "closed": bool(filled and len(pts) > 2) if False else False,
                "strokeColor": None, "strokeStyle": None, "fillColor": None,
                "strokeWidth": None, "fillStyle": "SOLID" if filled else None,
                "startShape": None, "endShape": None, "yAxisDirection": "up"})
        elif sh[0] == 'circle':
            _, cx, cy, rad, sw, ft = sh
            eid = new_id()
            filled = ft not in ('none', None)
            doc.rec('CIRCLE', eid, {
                "partId": part_id, "groupId": "", "locked": False, "zIndex": elem[0],
                "centerX": r3(cx * SU), "centerY": r3(cy * SU), "radius": r3(rad * SU),
                "strokeColor": None, "strokeStyle": "SOLID", "fillColor": None,
                "strokeWidth": 1, "fillStyle": "SOLID" if filled else "NONE",
                "yAxisDirection": "up"})

    # pins
    pin_elem = {}
    for p in data['pins']:
        px = r3(p['x'] * SU); py = r3(p['y'] * SU)
        ln = r3(p['length'] * SU)
        rot = int(round(p['ang'])) % 360
        eid = new_id()
        doc.rec('PIN', eid, {
            "partId": part_id, "groupId": "", "locked": False, "zIndex": elem[0],
            "display": not p['hidden'], "x": px, "y": py, "length": ln,
            "rotation": rot, "color": None, "pinShape": "NONE",
            "yAxisDirection": "up"})
        pin_elem[p['num']] = eid
        # approximate label positions (hidden anyway)
        if rot == 0:
            nx, ny, na = px + ln + 5, py - 4.91498, 'LEFT_BOTTOM'
            ux, uy, ua = px + ln - 5, py - 0.91498, 'RIGHT_BOTTOM'
        elif rot == 180:
            nx, ny, na = px - ln - 5, py - 4.91498, 'RIGHT_BOTTOM'
            ux, uy, ua = px - ln + 5, py - 0.91498, 'LEFT_BOTTOM'
        elif rot == 90:
            nx, ny, na = px + 2, py + ln + 5, 'LEFT_BOTTOM'
            ux, uy, ua = px - 2, py + ln + 5, 'RIGHT_BOTTOM'
        else:  # 270
            nx, ny, na = px + 2, py - ln - 5, 'LEFT_BOTTOM'
            ux, uy, ua = px - 2, py - ln - 5, 'RIGHT_BOTTOM'
        for key, val, ax, ay, align, fs in (
                ('Pin Name', p['name'], nx, ny, na, None),
                ('Pin Number', p['num'], ux, uy, ua, None),
                ('Pin Type', PIN_TYPE_MAP.get(p['etype'], 'UNDEFINED'), px, py, 'LEFT_BOTTOM', None)):
            aid = new_id()
            a = dict(base_attr)
            a.update({'zIndex': elem[0], 'parentId': eid, 'key': key, 'value': val,
                      'x': r3(ax), 'y': r3(ay), 'align': align})
            doc.rec('ATTR', aid, a)
    return doc.lines, pin_elem, data


def dev_prefix_for_symbol(sym_name):
    for d in devices.values():
        if d['sym_name'] == sym_name:
            return d['prefix']
    return 'U'


# ---------------------------------------------------------------------------
# FOOTPRINT doc generation (from pads.json world + kicad_pcb footprint graphics)
# ---------------------------------------------------------------------------
def arc_points(sx, sy, mx, my, ex, ey):
    ax, ay, bx, by, cx, cy = sx, sy, mx, my, ex, ey
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return [(ax, ay), (cx, cy)]
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    rad = math.hypot(ax - ux, ay - uy)
    a0 = math.atan2(ay - uy, ax - ux)
    a1 = math.atan2(my - uy, mx - ux)
    a2 = math.atan2(cy - uy, cx - ux)
    norm = lambda a: a % (2 * math.pi)
    d1 = norm(a1 - a0); d2 = norm(a2 - a0)
    sweep = norm(a2 - a0) if d1 <= d2 else -(2 * math.pi - norm(a2 - a0))
    steps = max(4, min(32, int(abs(math.degrees(sweep)) / 12) + 1))
    pts = []
    for i in range(steps + 1):
        a = a0 + sweep * i / steps
        pts.append((ux + rad * math.cos(a), uy + rad * math.sin(a)))
    pts[0] = (ax, ay); pts[-1] = (cx, cy)
    return pts


def pad_shape_ee(shape, rr):
    if shape == 'circle':
        return 'ELLIPSE', None
    if shape == 'oval':
        return 'OVAL', None
    if shape == 'rect':
        return 'RECT', 0.0
    if shape == 'roundrect':
        return 'RECT', rr
    if shape == 'trapezoid':
        return 'RECT', 0.0
    raise ValueError('unsupported pad shape: ' + shape)


def comp_transform(c):
    """Return dict for component placement in EE PCB space."""
    f = pcb_fps[c['ref']]
    x, y, rot, layer = f['x'], f['y'], f['rot'], f['layer']
    if layer == 'B.Cu':
        layer_id = 2
        angle = rot % 360   # EE bottom flip is mirror-Y; same rotation value as KiCad reproduces pad positions
    else:
        layer_id = 1
        angle = rot % 360
    cxw, cyw = ew(x, y)
    return {'layer_id': layer_id, 'angle': angle, 'cx': cxw, 'cy': cyw}


def local_from_world(tr, wx, wy):
    dx = wx - tr['cx']; dy = wy - tr['cy']
    if tr['layer_id'] == 2:
        return -dx, dy
    a = math.radians(tr['angle'])
    return dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) + dy * math.cos(a)


def local_dims(tr, sw, sh):
    a = int(round(tr['angle'])) % 360
    if tr['layer_id'] != 2 and a in (90, 270):
        return sh, sw
    return sw, sh


def make_footprint_doc(fp_name, fp_uuid):
    """Build FOOTPRINT doc lines from a representative component of that footprint."""
    refs = [c['ref'] for c in sch_comps if c['fp_name'] == fp_name]
    assert refs, 'footprint has no components: ' + fp_name
    ref0 = refs[0]
    c0 = next(c for c in sch_comps if c['ref'] == ref0)
    tr0 = comp_transform(c0)
    pads0 = pads_by_ref[ref0]

    doc = Doc()
    doc.dochead(doc.dochead_body('FOOTPRINT', fp_uuid))
    doc.rec('META', 'META', {"title": fp_name, "description": "", "tags": [], "source": ""})
    for lid, body in BP['footprint_layers']:
        doc.rec('LAYER', lid, body)
    doc.rec('ACTIVE_LAYER', 'ACTIVE_LAYER', {"layerId": 1})
    cv = dict(BP['footprint_canvas']); cv.update({"gridXSize": 1, "gridYSize": 1,
                                                   "snapXSize": 0.03937, "snapYSize": 0.03937})
    doc.rec('CANVAS', 'CANVAS', cv)

    elem = [0]

    def new_id():
        elem[0] += 1
        return 'e%d' % elem[0]

    pad_elem = {}   # pad num -> element id
    pad_local = {}  # pad num -> (cx, cy)
    # --- pads: derive footprint-local geometry from world pads, verify consistency
    for idx, p in enumerate(pads0):
        wx, wy = ew(p['x'], p['y'])
        lx, ly = local_from_world(tr0, wx, wy)
        lw, lh = local_dims(tr0, p['sx'] * S, p['sy'] * S)
        num = p['num']
        ptype, radius = pad_shape_ee(p['shape'], p['rr'] * S)
        eid = new_id()
        pad_elem[idx] = eid
        pad_local[idx] = (lx, ly, num)
        dp = {"padType": ptype, "width": r4(lw), "height": r4(lh)}
        if radius is not None:
            dp["radius"] = r4(radius)
        body = {
            "groupId": 0, "netName": "", "layerId": 12 if p['pth'] else 1, "num": num,
            "centerX": r4(lx), "centerY": r4(ly), "padAngle": 0,
            "hole": ({"holeType": "ROUND", "width": r4(p['drill'] * S), "height": r4(p['drill'] * S)}
                     if p['pth'] else None),
            "defaultPad": dp, "specialPad": [], "padOffsetX": 0, "padOffsetY": 0,
            "relativeAngle": 0, "plated": True, "padType": "NORMAL",
            "topSolderExpansion": None, "bottomSolderExpansion": None,
            "topPasteExpansion": None, "bottomPasteExpansion": None,
            "locked": False, "zIndex": elem[0], "connectMode": None,
            "spokeSpace": None, "spokeWidth": None, "spokeAngle": None, "padLen": 0,
        }
        doc.rec('PAD', eid, body)

    # --- verify local pads agree across all components sharing this footprint
    for ref in refs[1:]:
        c = next(x for x in sch_comps if x['ref'] == ref)
        tr = comp_transform(c)
        pads_r = pads_by_ref[ref]
        if len(pads_r) != len(pads0):
            raise AssertionError('footprint %s pad count mismatch for %s' % (fp_name, ref))
        for idx, p in enumerate(pads_r):
            ex, ey, num0 = pad_local[idx]
            if p['num'] != num0:
                raise AssertionError('footprint %s pad order mismatch for %s' % (fp_name, ref))
            wx, wy = ew(p['x'], p['y'])
            lx, ly = local_from_world(tr, wx, wy)
            if abs(lx - ex) > 0.05 or abs(ly - ey) > 0.05:
                raise AssertionError('footprint %s local pad %s mismatch %s vs %s (ref %s)' %
                                     (fp_name, num0, (lx, ly), (ex, ey), ref))

    # --- silkscreen / courtyard graphics from the KiCad footprint block
    fpnode = pcb_fps[ref0]['node']
    for it in fpnode:
        if not isinstance(it, list) or not it:
            continue
        t = it[0]
        if t not in ('fp_line', 'fp_arc', 'fp_circle', 'fp_rect', 'fp_poly'):
            continue
        lay = find(it, 'layer')
        lay = lay[1] if lay else ''
        if lay not in ('F.SilkS', 'B.SilkS', 'F.CrtYd', 'B.CrtYd'):
            continue
        ee_layer = 3 if 'SilkS' in lay else 48
        w_mil = max(r3(stroke_width(it) * S), 0.5)
        pts = []
        filled = False
        if t == 'fp_line':
            st = find(it, 'start'); en = find(it, 'end')
            pts = [(float(st[1]), float(st[2])), (float(en[1]), float(en[2]))]
        elif t == 'fp_rect':
            st = find(it, 'start'); en = find(it, 'end')
            x1, y1, x2, y2 = float(st[1]), float(st[2]), float(en[1]), float(en[2])
            pts = [(x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1)]
        elif t == 'fp_circle':
            ce = find(it, 'center'); en = find(it, 'end')
            cx, cy = float(ce[1]), float(ce[2])
            rad = math.hypot(float(en[1]) - cx, float(en[2]) - cy)
            filled = fill_type(it) not in ('none', None)
            if filled:
                eid = new_id()
                doc.rec('FILL', eid, {
                    "groupId": 0, "netName": "", "layerId": ee_layer, "width": 0.2,
                    "fillStyle": "SOLID",
                    "path": [["CIRCLE", r4(cx * S), r4(-cy * S), r4(rad * S)]],
                    "locked": False, "zIndex": elem[0], "isBridgingCopper": False,
                    "networkList": [], "refs": []})
                continue
            n = 24
            pts = [(cx + rad * math.cos(2 * math.pi * i / n), cy + rad * math.sin(2 * math.pi * i / n))
                   for i in range(n + 1)]
        elif t == 'fp_arc':
            st = find(it, 'start'); md = find(it, 'mid'); en = find(it, 'end')
            pts = arc_points(float(st[1]), float(st[2]), float(md[1]), float(md[2]),
                             float(en[1]), float(en[2]))
        elif t == 'fp_poly':
            pt_node = find(it, 'pts')
            pts = [(float(p[1]), float(p[2])) for p in find_all(pt_node, 'xy')]
            filled = fill_type(it) not in ('none', None)
            if pts and pts[0] != pts[-1]:
                pts.append(pts[0])
        if len(pts) < 2:
            continue
        # KiCad footprint local (Y down) -> EE footprint local (Y up)
        epts = [(r4(x * S), r4(-y * S)) for x, y in pts]
        if filled:
            eid = new_id()
            path = [c for pt in epts for c in (pt[0], pt[1])]
            path.insert(2, 'L')
            doc.rec('FILL', eid, {
                "groupId": 0, "netName": "", "layerId": ee_layer, "width": 0.2,
                "fillStyle": "SOLID", "path": [path], "locked": False, "zIndex": elem[0],
                "isBridgingCopper": False, "networkList": [], "refs": []})
            continue
        if len(epts) == 2:
            path = [epts[0][0], epts[0][1], 'L', epts[1][0], epts[1][1]]
        else:
            path = [c for pt in epts for c in (pt[0], pt[1])]
            path.insert(2, 'L')
        eid = new_id()
        doc.rec('POLY', eid, {
            "groupId": 0, "netName": "", "layerId": ee_layer, "width": w_mil,
            "path": path, "locked": False, "zIndex": elem[0], "polyType": "NORMAL"})

    # --- template attributes
    base = {"groupId": 0, "parentId": "", "layerId": 3, "x": None, "y": None,
            "keyVisible": False, "valueVisible": False, "fontFamily": "default",
            "fontSize": 67.5, "strokeWidth": 6, "bold": False, "italic": False,
            "origin": "LEFT_BOTTOM", "angle": 0, "reverse": False, "expansion": 0,
            "mirror": False, "locked": False}
    for key, val in (('Footprint', fp_name), ('Designator', dev_prefix(c0['ref']) + '?')):
        eid = new_id()
        a = dict(base); a.update({"zIndex": elem[0], "key": key, "value": val})
        doc.rec('ATTR', eid, a)
    return doc.lines, pad_elem, pad_local


# ---------------------------------------------------------------------------
# DEVICE doc
# ---------------------------------------------------------------------------
def make_device_doc(d):
    doc = Doc()
    doc.dochead(doc.dochead_body('DEVICE', d['dev_uuid']))
    attrs = {"Add into BOM": "yes", "Convert to PCB": "yes",
             "Symbol": d['sym_uuid'], "Designator": d['prefix'] + '?',
             "Footprint": d['fp_uuid'], "Name": d['name']}
    if d['desc']:
        attrs["Description"] = d['desc']
    if d['mpn']:
        attrs["MPN"] = d['mpn']
    if d['mpn']:
        attrs["Manufacturer Part"] = d['mpn']
    doc.rec('META', 'META', {"title": d['name'], "tags": [], "source": "",
                             "images": [], "attributes": attrs})
    return doc.lines


# ---------------------------------------------------------------------------
# Generate library docs
# ---------------------------------------------------------------------------
print('generating library docs ...')
sym_docs = {}       # sym_name -> lines
sym_pin_elem = {}   # sym_name -> {pin num: elem id}
sym_pin_data = {}   # sym_name -> parsed data
for d in devices.values():
    nm = d['sym_name']
    if nm not in sym_docs:
        lines, pin_elem, data = make_symbol_doc(nm, d['sym_uuid'])
        sym_docs[nm] = lines
        sym_pin_elem[nm] = pin_elem
        sym_pin_data[nm] = data

fp_docs = {}
fp_pad_elem = {}
fp_pad_local = {}
for d in devices.values():
    nm = d['fp_name']
    if nm not in fp_docs:
        lines, pad_elem, pad_local = make_footprint_doc(nm, d['fp_uuid'])
        fp_docs[nm] = lines
        fp_pad_elem[nm] = pad_elem
        fp_pad_local[nm] = pad_local

dev_docs = {}
for d in devices.values():
    dev_docs[d['dev_uuid']] = make_device_doc(d)


# ---------------------------------------------------------------------------
# PCB main document
# ---------------------------------------------------------------------------
print('building PCB document ...')
pcbdoc = Doc()
pcbdoc.dochead(pcbdoc.dochead_body('PCB', PCB_UUID))

# boilerplate prefix: replace META, keep order
for typ, did, body in BP['pcb_main_prefix']:
    if typ == 'META':
        b = {"title": PCB_NAME, "parent": "", "source": "", "board": BOARD_UUID, "zIndex": None}
    elif typ == 'PREFERENCE':
        b = dict(body); b["preferenceConfig"] = "user"
    else:
        b = body
    pcbdoc.rec(typ, did, b)

# unique components sorted in a stable way: D1..D52, then others alphabetically
def ref_sort_key(ref):
    p = dev_prefix(ref)
    n = int(''.join(ch for ch in ref if ch.isdigit()) or 0)
    return (0 if p == 'D' else 1, p, n, ref)


pcb_comps = []
for c in sorted(sch_comps, key=lambda c: ref_sort_key(c['ref'])):
    ref = c['ref']
    fpmeta = pcb_fps[ref]
    c2 = dict(c)
    c2['pcb_x'] = fpmeta['x']; c2['pcb_y'] = fpmeta['y']
    c2['pcb_rot'] = fpmeta['rot']; c2['layer'] = fpmeta['layer']
    c2['node'] = fpmeta['node']
    c2['ref_at'] = fpmeta['ref_at']
    pcb_comps.append(c2)

# nets: gather all net names
net_names = []
seen = set()
for p in pads_json:
    pass
for c in pcb_comps:
    for p in pads_by_ref[c['ref']]:
        if p['net'] and p['net'] not in seen:
            seen.add(p['net']); net_names.append(p['net'])
for sg in segments:
    if sg['net'] and sg['net'] not in seen:
        seen.add(sg['net']); net_names.append(sg['net'])
for v in vias:
    if v['net'] and v['net'] not in seen:
        seen.add(v['net']); net_names.append(v['net'])
if zone_pts and zone_net not in seen:
    seen.add(zone_net); net_names.append(zone_net)
# stable order: power nets first then alphabetical
order_pref = {'GND': 0, '+BAT': 1, '+3V3': 2}
net_names.sort(key=lambda n: (order_pref.get(n, 9), n))
net_names = [n for n in net_names if n is not None]
net_names = [n for n in net_names if n is not None]

pcbdoc.rec('NET', '["NET",""]', None)
for n in net_names:
    pcbdoc.rec('NET', jd(["NET", n]), {"netType": None, "specialColor": None, "retLine": True,
                                        "differentialName": None, "isPositiveNet": False,
                                        "equalLengthGroupName": None})

# components + pad nets + attrs
gge_counter = [69]
for c in pcb_comps:
    ref = c['ref']
    d = devices[ref_to_dev[ref]]
    tr = comp_transform(c)
    comp_id = uid('pcbcomp/' + ref)
    fp_elems = fp_pad_elem[d['fp_name']]
    pads = pads_by_ref[ref]
    # pinSwapInfo: compId + padElemId
    pin_swap = {}
    for idx, p in enumerate(pads):
        eid = fp_elems[idx]
        pin_swap[comp_id + eid] = {"pinClass": "", "differentialPairClass": ""}
    attrs = {"Reuse Block": "", "Group ID": "", "Channel ID": "", "Unique ID": gge_of[ref],
             "DeviceName": jd({"name": d['name'], "source": "", "uuid": d['dev_uuid']})}
    comp_body = {
        "partitionId": "", "groupId": 0, "layerId": tr['layer_id'],
        "x": r4(tr['cx']), "y": r4(tr['cy']), "angle": int(round(tr['angle'])) % 360,
        "attrs": attrs, "locked": False, "zIndex": -1, "pinSwap": False,
        "pinSwapInfo": pin_swap, "footprintPrimitives": True,
    }
    if tr['layer_id'] == 2:
        comp_body["layerIdReplacements"] = {"1": 2, "3": 4, "5": 6, "7": 8, "9": 10}
    pcbdoc.rec('COMPONENT', comp_id, comp_body)

    # PAD_NET for connected pads
    for idx, p in enumerate(pads):
        if not p['net']:
            continue
        eid = fp_elems[idx]
        pid = jd(["PAD_NET", comp_id, p['num'], eid])
        pcbdoc.rec('PAD_NET', pid, {"partitionId": "", "padNet": p['net'], "padLen": None,
                                     "propagationDelay": None, "attrsMap": {}})

    # Footprint attr
    fp_layer = 4 if tr['layer_id'] == 2 else 3
    pcbdoc.rec('ATTR', uid('pcbattr/fp/' + ref), {
        "partitionId": "", "groupID": 0, "parentId": comp_id, "layerId": fp_layer,
        "x": None, "y": None, "key": "Footprint", "value": d['fp_uuid'],
        "keyVisible": False, "valueVisible": False, "fontFamily": "default",
        "fontSize": 45, "strokeWidth": 6, "bold": 0, "italic": 0,
        "origin": "LEFT_BOTTOM", "angle": 0, "reverse": False, "expansion": 0,
        "mirror": tr['layer_id'] == 2, "locked": False, "zIndex": 17, "specialColor": None})
    # Designator attr at KiCad's reference text position
    rx, ry, rrot = c['ref_at']
    # ref_at is stored in the footprint block local frame (mm, Y down)
    lx, ly = rx * S, -ry * S   # EE footprint-local mil
    if tr['layer_id'] == 2:
        wx = tr['cx'] - lx; wy = tr['cy'] + ly
        dang = rrot % 360
    else:
        a = math.radians(tr['angle'])
        wx = tr['cx'] + lx * math.cos(a) - ly * math.sin(a)
        wy = tr['cy'] + lx * math.sin(a) + ly * math.cos(a)
        dang = (tr['angle'] + rrot) % 360
    pcbdoc.rec('ATTR', uid('pcbattr/des/' + ref), {
        "partitionId": "", "groupID": 0, "parentId": comp_id, "layerId": fp_layer,
        "x": r4(wx), "y": r4(wy), "key": "Designator", "value": ref,
        "keyVisible": False, "valueVisible": True, "fontFamily": "default",
        "fontSize": 39.4, "strokeWidth": 6, "bold": 0, "italic": 0,
        "origin": "LEFT_BOTTOM", "angle": int(round(dang)) % 360, "reverse": False,
        "expansion": 0, "mirror": tr['layer_id'] == 2, "locked": False,
        "zIndex": 18, "specialColor": None})
    # Device attr
    pcbdoc.rec('ATTR', uid('pcbattr/dev/' + ref), {
        "partitionId": "", "groupID": 0, "parentId": comp_id, "layerId": fp_layer,
        "x": None, "y": None, "key": "Device", "value": d['dev_uuid'],
        "keyVisible": False, "valueVisible": False, "fontFamily": "default",
        "fontSize": 45, "strokeWidth": 6, "bold": 0, "italic": 0,
        "origin": "LEFT_BOTTOM", "angle": 0, "reverse": False, "expansion": 0,
        "mirror": tr['layer_id'] == 2, "locked": False, "zIndex": -1, "specialColor": None})

# rule selector for GND pour
pcbdoc.rec('RULE_SELECTOR', '["RULE_SELECTOR",["NET","GND"]]',
           {"ruleOrder": 4, "ruleKeyValue": {"COPPER": "copperRegion"},
            "copperValue": {}, "innerPlaneValue": {}, "parent": None})

# board outline: chain Edge.Cuts segments
def chain_edges(edges):
    remaining = [list(e) for e in edges]
    first = remaining.pop(0)
    pts = [(first[0], first[1]), (first[2], first[3])]
    while remaining:
        lx, ly = pts[-1]
        found = None
        for i, e in enumerate(remaining):
            if math.hypot(e[0] - lx, e[1] - ly) < 1e-4:
                found = (i, (e[2], e[3])); break
            if math.hypot(e[2] - lx, e[3] - ly) < 1e-4:
                found = (i, (e[0], e[1])); break
        if not found:
            raise AssertionError('Edge.Cuts segments are not a single closed loop')
        i, nxt = found
        remaining.pop(i)
        pts.append(nxt)
    if math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) > 1e-3:
        raise AssertionError('Edge.Cuts outline is not closed')
    return pts


outline_pts = chain_edges(edge_lines)
outline_ee = [ew(x, y) for x, y in outline_pts]
outline_path = [c for pt in outline_ee for c in (pt[0], pt[1])]
outline_path.insert(2, 'L')
pcbdoc.rec('POLY', uid('pcb/outline'), {
    "partitionId": "", "groupId": 0, "netName": "", "layerId": 11, "width": 10,
    "path": outline_path, "locked": False, "zIndex": -1, "polyType": "BOARD_OUTLINE"})

# tracks
for i, sg in enumerate(segments):
    x1, y1 = ew(sg['x1'], sg['y1']); x2, y2 = ew(sg['x2'], sg['y2'])
    pcbdoc.rec('LINE', uid('pcb/seg/%d' % i), {
        "partitionId": "", "groupId": 0, "netName": sg['net'],
        "layerId": 1 if sg['layer'] == 'F.Cu' else 2,
        "startX": x1, "startY": y1, "endX": x2, "endY": y2,
        "width": r4(sg['w'] * S), "locked": False, "zIndex": -1})

# vias
for i, v in enumerate(vias):
    vx, vy = ew(v['x'], v['y'])
    pcbdoc.rec('VIA', uid('pcb/via/%d' % i), {
        "partitionId": "", "groupId": 0, "netName": v['net'], "ruleName": "viaSize",
        "centerX": vx, "centerY": vy,
        "holeDiameter": r4(v['drill'] * S), "viaDiameter": r4(v['size'] * S),
        "viaType": "NORMAL", "topSolderExpansion": None, "bottomSolderExpansion": None,
        "unusedInnerLayers": [], "locked": False, "zIndex": -1})

# board silkscreen texts
for i, t in enumerate(gr_texts):
    tx, ty = ew(t['x'], t['y'])
    layer_id = 4 if t['layer'] == 'B.SilkS' else 3
    pcbdoc.rec('STRING', uid('pcb/str/%d' % i), {
        "partitionId": "", "groupId": 0, "layerId": layer_id, "x": tx, "y": ty,
        "text": t['text'], "fontFamily": "default",
        "fontSize": r4(t['size'] * S), "strokeWidth": r4(t['thick'] * S),
        "bold": 0, "italic": 0, "origin": "CENTER_MIDDLE",
        "angle": int(round(t['rot'])) % 360, "reverse": False, "expansion": 0,
        "mirror": bool(t['mirror'] or layer_id == 4), "locked": False, "zIndex": -1})

# zone -> POUR
if zone_pts:
    zee = [ew(x, y) for x, y in zone_pts]
    if zee[0] != zee[-1]:
        zee.append(zee[0])
    # outer ring must be clockwise (in Y-up coords): shoelace area < 0
    area = sum(zee[i][0] * zee[i + 1][1] - zee[i + 1][0] * zee[i][1] for i in range(len(zee) - 1))
    if area > 0:
        zee = list(reversed(zee))
    zpath = [c for pt in zee for c in (pt[0], pt[1])]
    zpath.insert(2, 'L')
    pcbdoc.rec('POUR', uid('pcb/pour/gnd'), {
        "partitionId": "", "groupId": 0, "netName": zone_net,
        "layerId": 2 if zone_layer == 'B.Cu' else 1, "width": 0.2,
        "name": "POUR1", "order": 0, "path": [zpath],
        "pourType": {"pourType": "SOLID", "fineness": 8}, "keepIsland": False,
        "locked": False, "zIndex": -1})
    pcbdoc.rec('POURED', jd(["POURED", uid('pcb/pour/gnd')]), {"pourFill": []})


# ---------------------------------------------------------------------------
# Schematic page document
# ---------------------------------------------------------------------------
print('building schematic page ...')
schdoc = Doc()
schdoc.dochead(schdoc.dochead_body('SCH_PAGE', SHEET_UUID))
schdoc.rec('META', 'META', {"title": PAGE_NAME, "schematic": SCH_UUID, "source": "", "zIndex": 1})
schdoc.rec('CANVAS', 'CANVAS', {"originX": 0, "originY": 0, "yAxisDirection": "up"})

z_counter = [97]
sch_comp_records = []

STUB = 10.0  # 10 units = 100 mil

for c in sch_comps:
    ref = c['ref']
    d = devices[ref_to_dev[ref]]
    comp_id = uid('schcomp/' + ref)
    sx = r3(c['x'] * SU)
    sy = r3(-c['y'] * SU)
    z = z_counter[0]; z_counter[0] += 1
    comp_body = {
        "partId": d['sym_name'] + '.1', "x": sx, "y": sy, "rotation": 0,
        "isMirror": False, "zIndex": z,
        "attrs": {"Devices": "[]", "Footprints": "[]", "DeviceName": None,
                  "FootprintName": None, "pinClass": {}, "differentialPairClass": {},
                  "Symbols": "[]"},
        "yAxisDirection": "up",
    }
    schdoc.rec('COMPONENT', comp_id, comp_body)
    base_common = {"color": None, "fontFamily": None, "fontSize": None, "italic": None,
                   "underline": None, "keyVisible": None, "valueVisible": None,
                   "fillColor": None, "parentId": comp_id, "yAxisDirection": "up",
                   "align": None}
    # Symbol / Device / Unique ID / Footprint attrs
    a = dict(base_common); a.update({"x": None, "y": None, "rotation": 0, "fontWeight": False,
                                     "underline": False, "italic": False, "align": "LEFT_BOTTOM",
                                     "value": d['sym_uuid'], "key": "Symbol", "zIndex": 1,
                                     "strikeout": False, "locked": False})
    schdoc.rec('ATTR', uid('schattr/sym/' + ref), a)
    a = dict(base_common); a.update({"x": None, "y": None, "rotation": None, "fontWeight": None,
                                     "value": d['dev_uuid'], "key": "Device", "zIndex": -2})
    schdoc.rec('ATTR', uid('schattr/dev/' + ref), a)
    a = dict(base_common); a.update({"x": None, "y": None, "rotation": None, "fontWeight": None,
                                     "value": gge_of[ref], "key": "Unique ID", "zIndex": -5})
    schdoc.rec('ATTR', uid('schattr/uid/' + ref), a)
    a = dict(base_common); a.update({"x": None, "y": None, "rotation": None, "fontWeight": None,
                                     "value": None, "key": "Footprint", "zIndex": -1})
    schdoc.rec('ATTR', uid('schattr/fp/' + ref), a)
    # Designator (visible) at KiCad Reference text position
    dx, dy = r3(c['ref_at'][0] * SU), r3(-c['ref_at'][1] * SU)
    a = dict(base_common); a.update({"x": dx, "y": dy, "rotation": 0, "fontWeight": False,
                                     "underline": False, "italic": False, "align": "LEFT_BOTTOM",
                                     "value": ref, "key": "Designator", "zIndex": 2,
                                     "valueVisible": True, "strikeout": False, "locked": False})
    schdoc.rec('ATTR', uid('schattr/des/' + ref), a)
    if c['desc']:
        a = dict(base_common); a.update({"x": None, "y": None, "rotation": None, "fontWeight": None,
                                         "value": c['desc'], "key": "Description", "zIndex": 21})
        schdoc.rec('ATTR', uid('schattr/desc/' + ref), a)
    if c['mpn']:
        a = dict(base_common); a.update({"x": None, "y": None, "rotation": None, "fontWeight": None,
                                         "value": c['mpn'], "key": "Manufacturer Part", "zIndex": 14})
        schdoc.rec('ATTR', uid('schattr/mpn/' + ref), a)
    sch_comp_records.append({'ref': ref, 'comp_id': comp_id, 'sx': sx, 'sy': sy,
                             'sym': d['sym_name']})

# wires (stubs) + net labels + no-connects
n_wires = 0
n_nc = 0
for rec in sch_comp_records:
    ref = rec['ref']; comp_id = rec['comp_id']
    data = sym_pin_data[rec['sym']]
    pin_elem = sym_pin_elem[rec['sym']]
    for p in data['pins']:
        num = p['num']
        px = r3(p['x'] * SU); py = r3(p['y'] * SU)
        cx = r3(rec['sx'] + px); cy = r3(rec['sy'] + py)
        rot = int(round(p['ang'])) % 360
        if rot == 0:
            ox, oy, lrot = -1, 0, 180
        elif rot == 180:
            ox, oy, lrot = 1, 0, 0
        elif rot == 90:
            ox, oy, lrot = 0, -1, 270
        else:  # 270
            ox, oy, lrot = 0, 1, 90
        netname = pin_net.get((ref, num))
        if netname:
            ex = r3(cx + ox * STUB); ey = r3(cy + oy * STUB)
            wid = uid('wire/%s/%s' % (ref, num))
            z = z_counter[0]; z_counter[0] += 2
            schdoc.rec('WIRE', wid, {"groupId": "", "locked": False, "zIndex": z})
            schdoc.rec('LINE', uid('line/%s/%s' % (ref, num)), {
                "lineGroup": wid, "startX": cx, "startY": cy, "endX": ex, "endY": ey,
                "strokeColor": None, "strokeStyle": None, "fillColor": None,
                "strokeWidth": None, "fillStyle": None, "yAxisDirection": "up"})
            # net label at stub end
            lx = r3(ex + ox * 2); ly = r3(ey + oy * 2)
            schdoc.rec('ATTR', uid('netlabel/%s/%s' % (ref, num)), {
                "groupId": "", "locked": False, "zIndex": z + 1, "parentId": wid,
                "key": "NET", "value": netname, "keyVisible": False, "valueVisible": True,
                "x": lx, "y": ly, "rotation": lrot, "color": None, "fillColor": None,
                "fontFamily": None, "fontSize": None, "strikeout": None, "underline": None,
                "italic": None, "fontWeight": None, "align": "LEFT_BOTTOM",
                "yAxisDirection": "up"})
            n_wires += 1
        else:
            # No-Connect flag on unconnected pins
            z = z_counter[0]; z_counter[0] += 1
            peid = pin_elem.get(num)
            if not peid:
                continue
            schdoc.rec('ATTR', uid('nc/%s/%s' % (ref, num)), {
                "x": cx, "y": cy, "rotation": 0, "color": None, "fontFamily": None,
                "fontSize": None, "fontWeight": None, "italic": None, "underline": None,
                "strikeout": None, "align": "LEFT_BOTTOM", "value": "yes", "keyVisible": False,
                "valueVisible": True, "key": "NO_CONNECT", "fillColor": None,
                "parentId": comp_id + '-' + peid, "zIndex": z, "locked": False,
                "yAxisDirection": "up"})
            n_nc += 1

# free text notes from KiCad schematic
for i, tnode in enumerate(find_all(sch, 'text')):
    txt = tnode[1]
    at = find(tnode, 'at')
    eff = find(tnode, 'effects')
    fnt = find(eff, 'font') if eff else None
    sz = find(fnt, 'size') if fnt else None
    size_units = float(sz[1]) * SU * 2.0 if sz else 10.0
    z = z_counter[0]; z_counter[0] += 1
    schdoc.rec('TEXT', uid('schtext/%d' % i), {
        "x": r3(float(at[1]) * SU), "y": r3(-float(at[2]) * SU), "rotation": 0,
        "color": None, "fontFamily": None, "fontSize": r3(size_units),
        "fontWeight": None, "italic": None, "underline": None, "strikeout": False,
        "align": "LEFT_BOTTOM",
        "value": txt, "fillColor": None, "zIndex": z, "groupId": "", "locked": False,
        "yAxisDirection": "up"})

print('  placed %d components, %d pin stubs/labels, %d no-connects' %
      (len(sch_comps), n_wires, n_nc))


# ---------------------------------------------------------------------------
# Write project folder
# ---------------------------------------------------------------------------
print('writing project to', PROJ_DIR)
if os.path.isdir(PROJ_DIR):
    shutil.rmtree(PROJ_DIR)
os.makedirs(os.path.join(PROJ_DIR, 'sch', SCH_NAME))
os.makedirs(os.path.join(PROJ_DIR, 'pcb'))


def write_container(path, parts):
    lines = []
    for part in parts:
        lines.extend(part)
    with open(path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')


def lib_parts(used_keys):
    """Ordered embedded library docs: SYMBOLs, FOOTPRINTs, DEVICEs."""
    syms = []
    fps = []
    devs = []
    seen_s = set(); seen_f = set()
    for k in used_keys:
        d = devices[k]
        if d['sym_name'] not in seen_s:
            seen_s.add(d['sym_name']); syms.append(sym_docs[d['sym_name']])
        if d['fp_name'] not in seen_f:
            seen_f.add(d['fp_name']); fps.append(fp_docs[d['fp_name']])
        devs.append(dev_docs[d['dev_uuid']])
    return syms + fps + devs


# schematic container
write_container(os.path.join(PROJ_DIR, 'sch', SCH_NAME, PAGE_NAME + '.esch2'),
                lib_parts(list(devices.keys())) + [schdoc.lines])
# schematic ecfg
ecfg = Doc()
ecfg.dochead(ecfg.dochead_body('SCH', SCH_UUID))
ecfg.rec('META', 'META', {"title": SCH_NAME, "source": "", "board": BOARD_UUID, "zIndex": None})
with open(os.path.join(PROJ_DIR, 'sch', SCH_NAME, SCH_NAME + '.ecfg'), 'w', encoding='utf-8') as f:
    f.write('\n'.join(ecfg.lines) + '\n')
# pcb container
write_container(os.path.join(PROJ_DIR, 'pcb', PCB_NAME + '.epcb2'),
                lib_parts(list(devices.keys())) + [pcbdoc.lines])

# project index
index = {
    "name": PROJ_NAME,
    "owner_uuid": OWNER,
    "creator_uuid": OWNER,
    "created_at": time.strftime('%Y-%m-%d %H:%M:%S'),
    "updated_at": time.strftime('%Y-%m-%d %H:%M:%S'),
    "modifier_uuid": OWNER,
    "content": "STM32 Heart Lamp v1 - 52 LED charlieplex matrix (IS31FL3731), remade from KiCad in JLCEDA Pro",
    "archive": False,
    "cbb_project": 0,
    "thumb": "",
    "ticket": 1,
    "g_ticket": 1,
    "boards": [],
    "block_symbol_attrs_groups": {},
    "default_sheet": "",
    "branch_uuid": "",
    "pcb_count": 1,
    "format": "folder",
    "profile": {
        "boards": {BOARD_UUID: {"uuid": BOARD_UUID, "title": "Board1", "zIndex": 1}},
        "schematics": {SCH_UUID: {"uuid": SCH_UUID, "name": SCH_NAME, "board": BOARD_UUID,
                                   "source": "", "version": str(NOW), "updateTime": NOW}},
        "sheets": {SHEET_UUID: {"uuid": SHEET_UUID, "title": PAGE_NAME,
                                 "schematic_uuid": SCH_UUID, "zIndex": 1, "source": "",
                                 "version": str(NOW), "updateTime": NOW}},
        "pcbs": {PCB_UUID: {"uuid": PCB_UUID, "title": PCB_NAME, "board": BOARD_UUID,
                             "parent_uuid": "", "source": "", "version": str(NOW),
                             "updateTime": NOW}},
        "panels": {},
        "blockSymbols": {},
        "owner": {"uuid": OWNER},
        "simSchematics": {},
        "simulations": {},
    },
    "config": {
        "defaultSheet": "",
        "settings": {
            "UNIVERSAL": {
                "dataType": "UNIVERSAL",
                "data": {
                    "allowLibRename": True, "defaultNetName": True, "wireMultipleNet": True,
                    "netFlagCrossLayerConnection": True, "netLabelCrossPageConnection": True,
                    "busGenerateNetClass": True, "relevanceDisplayRow": "SINGLE",
                    "relevanceBelongSchPage": "NAME", "relevanceLocation": "ZONE",
                    "multipartCrossLayer": True, "nonElectronicAddIntoBom": False,
                    "nonElectronicUpdatePcb": False,
                },
            },
        },
    },
}
with open(os.path.join(PROJ_DIR, PROJ_NAME + '.eprj3'), 'w', encoding='utf-8') as f:
    json.dump(index, f, ensure_ascii=False, indent=2)

report = {
    'project_dir': PROJ_DIR,
    'components': len(sch_comps), 'devices': len(devices),
    'symbols': len(sym_docs), 'footprints': len(fp_docs),
    'pads': len(pads_json), 'segments': len(segments), 'vias': len(vias),
    'zone_points': len(zone_pts), 'outline_points': len(outline_pts),
    'nets': net_names, 'schematic_stubs': n_wires, 'no_connects': n_nc,
    'gr_texts': len(gr_texts),
}
with open(os.path.join(OUT_ROOT, 'build_report.json'), 'w', encoding='utf-8') as f:
    json.dump(report, f, ensure_ascii=False, indent=2)
print('done:', json.dumps(report, ensure_ascii=False)[:600])
