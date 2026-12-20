#!/usr/bin/env python3
"""2-layer grid router for the heart-lamp PCB.

Inputs:  scripts/pads.json (pad geometry from pcbnew), common.heart_outline_points()
Outputs: scripts/routes.json  (tracks and vias per net)
Design rules targeted (all with >=0.03mm safety margin over 0.2mm clearance):
  track width 0.25mm, clearance 0.20mm, via 0.60/0.30mm, copper-edge 0.50mm.
"""
import os, sys, json, math, heapq, time, functools
print = functools.partial(print, flush=True)
from array import array
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C

GRID = 0.25
TRACK_W = 0.25
CLEAR = 0.20
VIA_D = 0.60
VIA_R = VIA_D / 2
EDGE_CLEAR = 0.50
SAFE = 0.02
# halos (distance from a trace/via centre to another net's copper feature)
R_TRACE_TRACE = CLEAR + TRACK_W + SAFE            # 0.48  center-to-center
R_TRACE_VIA   = CLEAR + TRACK_W / 2 + VIA_R + SAFE  # 0.655
R_VIA_VIA     = CLEAR + 2 * VIA_R + SAFE          # 0.83
R_PAD_TRACE   = CLEAR + TRACK_W / 2 + SAFE        # 0.355 from pad copper edge to trace centre
R_PAD_VIA     = CLEAR + VIA_R + SAFE              # 0.53 from pad copper edge to via centre
R_EDGE_TRACE  = EDGE_CLEAR + TRACK_W / 2 + SAFE   # 0.655 trace centre to board edge
R_EDGE_VIA    = EDGE_CLEAR + VIA_R + SAFE         # 0.83
VIA_COST = 40.0   # in grid steps (=10 mm): strongly prefer staying on one layer
RESERVED_BIT = 1 << 30   # blocks routing around pads that have no net

OUTLINE = C.heart_outline_points()
X0 = 0.0
Y0 = 0.0
XMAX = max(x for x, y in OUTLINE) + 3.0
YMAX = max(y for x, y in OUTLINE) + 3.0
NX = int(math.ceil(XMAX / GRID)) + 1
NY = int(math.ceil(YMAX / GRID)) + 1
N = NX * NY
INF = float('inf')

LAYER_F = 0
LAYER_B = 1
LAYER_NAME = {LAYER_F: 'F.Cu', LAYER_B: 'B.Cu'}


def cell_xy(idx):
    return (idx % NX) * GRID, (idx // NX) * GRID


def xy_cell(x, y):
    return int(round(x / GRID)), int(round(y / GRID))


def idx_of(ix, iy):
    return iy * NX + ix


# ---------------------------------------------------------------------------
# geometry helpers
# ---------------------------------------------------------------------------
def dist_point_rect(px, py, cx, cy, sx, sy):
    dx = max(abs(px - cx) - sx / 2, 0.0)
    dy = max(abs(py - cy) - sy / 2, 0.0)
    return math.hypot(dx, dy)


def dist_point_pad(px, py, pad):
    """Distance from a point to pad copper (shape-aware approximations)."""
    cx, cy, sx, sy = pad['x'], pad['y'], pad['sx'], pad['sy']
    sh = pad['shape']
    if sh == 'circle':
        return max(0.0, math.hypot(px - cx, py - cy) - sx / 2)
    if sh == 'oval':
        if sx >= sy:
            half = (sx - sy) / 2
            r = sy / 2
            # horizontal capsule
            x1, x2 = cx - half, cx + half
            t = min(max(px, x1), x2)
            return max(0.0, math.hypot(px - t, py - cy) - r)
        else:
            half = (sy - sx) / 2
            r = sx / 2
            y1, y2 = cy - half, cy + half
            t = min(max(py, y1), y2)
            return max(0.0, math.hypot(px - cx, py - t) - r)
    if sh == 'roundrect' and pad.get('rr', 0) > 0.01:
        r = min(pad['rr'], min(sx, sy) / 2)
        return max(0.0, dist_point_rect(px, py, cx, cy, sx - 2 * r, sy - 2 * r) - r)
    # rect and fallback
    return dist_point_rect(px, py, cx, cy, sx, sy)


def point_in_pad(px, py, pad):
    return dist_point_pad(px, py, pad) <= -1e-6 or (dist_point_pad(px, py, pad) <= 1e-9 and _strict_in(px, py, pad))


def _strict_in(px, py, pad):
    # point strictly inside pad copper (used for terminal cells)
    cx, cy, sx, sy = pad['x'], pad['y'], pad['sx'], pad['sy']
    sh = pad['shape']
    eps = 1e-4
    if sh == 'circle':
        return math.hypot(px - cx, py - cy) <= sx / 2 - eps
    if sh == 'oval':
        if sx >= sy:
            half = (sx - sy) / 2; r = sy / 2
            t = min(max(px, cx - half), cx + half)
            return math.hypot(px - t, py - cy) <= r - eps
        else:
            half = (sy - sx) / 2; r = sx / 2
            t = min(max(py, cy - half), cy + half)
            return math.hypot(px - cx, py - t) <= r - eps
    if sh == 'roundrect' and pad.get('rr', 0) > 0.01:
        r = min(pad['rr'], min(sx, sy) / 2)
        return math.hypot(max(abs(px - cx) - (sx / 2 - r), 0), max(abs(py - cy) - (sy / 2 - r), 0)) <= r - eps
    return (abs(px - cx) <= sx / 2 - eps) and (abs(py - cy) <= sy / 2 - eps)


def seg_point_dist(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(px - x1, py - y1)
    t = ((px - x1) * dx + (py - y1) * dy) / L2
    t = 0.0 if t < 0 else (1.0 if t > 1 else t)
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def point_in_poly(x, y, poly):
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]; xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


# ---------------------------------------------------------------------------
# Router
# ---------------------------------------------------------------------------
class Router:
    def __init__(self, pads):
        self.pads = pads
        self.nets = []
        for p in pads:
            if p['net'] and p['net'] not in self.nets:
                self.nets.append(p['net'])
        # put CA nets first, then power, then signals
        # v2 compact layout: route the short U2 control nets first (their grid
        # endpoints near U2 are tight), then power/signals, CA matrix, GND last.
        order_pref = ['+BAT', 'SHDN', 'INT', 'R_EXT', 'C_FILT', 'SCL', 'SDA', '+3V3',
                      'BTN', 'TX', 'RX',
                      'CA7', 'CA4', 'CA5', 'CA8', 'CA6', 'CA1', 'CA2', 'CA3', 'GND']
        env_order = os.environ.get('CA_ORDER', '').strip()
        if env_order:
            ca = [x.strip() for x in env_order.split(',') if x.strip()]
            order_pref = ca + [n for n in order_pref if n not in ca]
        self.nets.sort(key=lambda n: order_pref.index(n) if n in order_pref else 999)
        self.bit = {n: 1 << i for i, n in enumerate(self.nets)}
        self.ht = [array('I', [0]) * N, array('I', [0]) * N]
        self.hv = [array('I', [0]) * N, array('I', [0]) * N]
        self.pad_any = bytearray(N)
        self.edge_trace_ok = bytearray(N)
        self.edge_via_ok = bytearray(N)
        self.keepout_f = bytearray(N)
        self.keepout_b = bytearray(N)
        self._build_keepout()
        self.tree = {n: [set(), set()] for n in self.nets}
        self.fanout_tails = {}
        self.routes = []
        self.pad_cells = {}     # (ref,num,index) -> per-layer cell lists
        self.pad_by_net = {n: [] for n in self.nets}
        self._build_edge_masks()
        self._stamp_pads()
        self._add_prerouted_fanout()
        self._add_prerouted_control()

    # ---------------- U2/keep-out for grid routing ----------------
    def _build_keepout(self):
        """Cells the grid router may not use (per layer).

        F.Cu: U2 body/pad rows + the CA/SCL/SDA/C_FILT fan-out corridor.
        B.Cu: U2 body + left cluster (the B.Cu CA fan-out tails x>=78 stay open
        so grid routes can tap them without crossing the F.Cu lanes).
        Manual (prerouted) copper is not restricted by these masks.
        """
        def mark(mask, boxes):
            for (x0, y0, x1, y1) in boxes:
                ix0 = int(math.ceil(x0 / GRID)); ix1 = int(math.floor(x1 / GRID))
                iy0 = int(math.ceil(y0 / GRID)); iy1 = int(math.floor(y1 / GRID))
                for iy in range(iy0, iy1 + 1):
                    for ix in range(ix0, ix1 + 1):
                        mask[iy * NX + ix] = 1
        # v2 compact layout: U2 (SSOP-28) sits at (71.74, 69.50). Block grid routing
        # through its pad rows / body on F.Cu only; the manual fan-out lanes and
        # control stubs are stamped as copper obstacles by the prerouted helpers.
        # (stub endpoints at x<=67.25 and x=76.5 stay outside this box)
        mark(self.keepout_f, [(67.35, 63.95, 76.15, 75.10)])

    # ---------------- edge masks ----------------
    def _build_edge_masks(self):
        t0 = time.time()
        # inside polygon per row (scanline)
        ys = [i * GRID for i in range(NY)]
        xs = [i * GRID for i in range(NX)]
        inside = bytearray(N)
        n = len(OUTLINE)
        for iy in range(NY):
            y = ys[iy]
            inter = []
            for i in range(n):
                x1, y1 = OUTLINE[i]; x2, y2 = OUTLINE[(i + 1) % n]
                if (y1 > y) != (y2 > y):
                    inter.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            inter.sort()
            # cells between even-odd pairs
            row = iy * NX
            for k in range(0, len(inter) - 1, 2):
                xa, xb = inter[k], inter[k + 1]
                ia = max(0, int(math.ceil(xa / GRID)))
                ib = min(NX - 1, int(math.floor(xb / GRID)))
                for ix in range(ia, ib + 1):
                    inside[row + ix] = 1
        # distance to outline for cells near boundary (<= 1.2 mm)
        near = array('f', [9.0]) * N
        for i in range(n):
            x1, y1 = OUTLINE[i]; x2, y2 = OUTLINE[(i + 1) % n]
            pad = 1.2
            ix0 = max(0, int((min(x1, x2) - pad) / GRID))
            ix1 = min(NX - 1, int((max(x1, x2) + pad) / GRID) + 1)
            iy0 = max(0, int((min(y1, y2) - pad) / GRID))
            iy1 = min(NY - 1, int((max(y1, y2) + pad) / GRID) + 1)
            for iy in range(iy0, iy1 + 1):
                y = iy * GRID
                row = iy * NX
                for ix in range(ix0, ix1 + 1):
                    x = ix * GRID
                    d = seg_point_dist(x, y, x1, y1, x2, y2)
                    j = row + ix
                    if d < near[j]:
                        near[j] = d
        for j in range(N):
            if inside[j] and near[j] >= R_EDGE_TRACE:
                self.edge_trace_ok[j] = 1
            if inside[j] and near[j] >= R_EDGE_VIA:
                self.edge_via_ok[j] = 1
        print('edge masks: %d trace cells, %d via cells, %.1fs' % (
            sum(self.edge_trace_ok), sum(self.edge_via_ok), time.time() - t0))

    # ---------------- pads ----------------
    def _pad_layers(self, pad):
        return [LAYER_F, LAYER_B] if pad['pth'] else [LAYER_F]

    def _stamp_pads(self):
        for pi, pad in enumerate(self.pads):
            net = pad['net']
            layers = self._pad_layers(pad)
            # any-pad mask (block vias inside pads)
            R = 0.0
            x0 = max(0, int((pad['x'] - pad['sx'] / 2 - 0.6) / GRID))
            x1 = min(NX - 1, int((pad['x'] + pad['sx'] / 2 + 0.6) / GRID) + 1)
            y0 = max(0, int((pad['y'] - pad['sy'] / 2 - 0.6) / GRID))
            y1 = min(NY - 1, int((pad['y'] + pad['sy'] / 2 + 0.6) / GRID) + 1)
            # cells inside pad
            cells = {l: [] for l in layers}
            for iy in range(y0, y1 + 1):
                y = iy * GRID
                for ix in range(x0, x1 + 1):
                    x = ix * GRID
                    j = iy * NX + ix
                    if _strict_in(x, y, pad):
                        self.pad_any[j] = 1
                        for l in layers:
                            cells[l].append(j)
            bit = self.bit[net] if net else RESERVED_BIT
            if net:
                entry = {'pad': pad, 'cells': cells}
                self.pad_by_net[net].append(entry)
            # halos (also for unconnected/no-net pads: they are keep-out copper)
            for iy in range(y0, y1 + 1):
                y = iy * GRID
                for ix in range(x0, x1 + 1):
                    x = ix * GRID
                    d = dist_point_pad(x, y, pad)
                    j = iy * NX + ix
                    if d < R_PAD_TRACE:
                        for l in layers:
                            self.ht[l][j] |= bit
                    if d < R_PAD_VIA:
                        for l in layers:
                            self.hv[l][j] |= bit

    # ---------------- manual fan-out for U2 CA pins (21..28) ----------------
    def _add_prerouted_fanout(self):
        """Compact CA fan-out for the v2 layout (U2 at 71.74, 69.50).

        Each pin 21..28 on U2's right side leaves on F.Cu and drops through a
        staggered via; a non-crossing B.Cu staircase bus then carries the eight
        nets into the open B.Cu yard under U2/C3/C4 (only top-side SMD parts live
        there), where eight parallel vertical taps 1.0 mm apart end in a
        descending staircase (y 79.5..84.75). The whole B.Cu bus/tap is added to
        each net's routing tree, so the grid router can tap it anywhere.
        """
        u2pads = {}
        for p in self.pads:
            if p['ref'] == 'U2':
                u2pads[int(p['num'])] = p
        for pin in range(21, 29):
            net = 'CA%d' % (pin - 20)
            pad = u2pads[pin]
            px, py = pad['x'], pad['y']
            idx = 28 - pin
            lane_x = 77.25 + idx * 1.0          # pin28 77.25 ... pin21 84.25
            y_via = 64.50 + idx * 0.75          # pin28 64.50 ... pin21 69.75 (grid)
            x_tap = 68.10 + idx * 1.0           # B.Cu yard taps: 68.1 ... 75.1
            y_end = 79.50 + idx * 0.75          # descending tap ends
            bit = self.bit[net]
            # F.Cu: pad -> horizontal -> 45-deg jog to grid-aligned via
            fpts = [(round(px, 3), round(py, 3)), (round(lane_x - 0.75, 3), round(py, 3)),
                    (lane_x, y_via)]
            fsegs = []
            for (x1, y1), (x2, y2) in zip(fpts, fpts[1:]):
                self._stamp_segment(LAYER_F, x1, y1, x2, y2, bit)
                fsegs.append({'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2})
            vix, viy = xy_cell(lane_x, y_via)
            vidx = idx_of(vix, viy)
            self._stamp_via(vix, viy, bit)
            self.tree[net][LAYER_F].add(vidx)
            self.tree[net][LAYER_B].add(vidx)
            # B.Cu: staircase bus to the yard tap, then vertical tap
            bpts = [(lane_x, y_via), (x_tap, y_via), (x_tap, y_end)]
            bsegs = []
            for (x1, y1), (x2, y2) in zip(bpts, bpts[1:]):
                self._stamp_segment(LAYER_B, x1, y1, x2, y2, bit)
                self._add_segment_cells_to_tree(net, LAYER_B, x1, y1, x2, y2)
                bsegs.append({'x1': x1, 'y1': y1, 'x2': x2, 'y2': y2})
            self.routes.append({'net': net, 'segments': {'F.Cu': fsegs, 'B.Cu': bsegs},
                                'vias': [{'x': round(vix * GRID, 3), 'y': round(viy * GRID, 3)}],
                                'prerouted': True})
            self.fanout_tails[net] = bpts

    def _add_prerouted_control(self):
        """Hand-routed local connections around U2 (SSOP-28, 0.65 mm pitch).

        v2 compact layout (U2 at 71.74, 69.50; R1/R2/R3 left, C3 below, C5 right):
          +BAT : U2.2 -> via(66.50,65.25) -> B.Cu -> via(67.25,77.00) -> C3.1
          SHDN : U2.3 -> R1.1        INT : U2.4 -> R2.1
          GND  : U2.5 -> via(66.00,69.25) -> B.Cu zone
          R_EXT: U2.6 -> R3.1
          C_FILT: U2.16 -> C5.1
          GND  : U2.17, U2.18 -> via(77.00,72.00) -> B.Cu zone
          SCL lead: U2.20 -> endpoint (86.50,70.50)
          SDA lead: U2.19 -> endpoint (86.25,71.25)
        """
        def pad(ref, num):
            for p in self.pads:
                if p['ref'] == ref and p['num'] == str(num):
                    return p
            raise KeyError((ref, num))

        def add(net, layer, pts, vias=(), seed_tree=True):
            bit = self.bit[net]
            segs = []
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                self._stamp_segment(layer, x1, y1, x2, y2, bit)
                segs.append({'x1': round(x1, 3), 'y1': round(y1, 3),
                             'x2': round(x2, 3), 'y2': round(y2, 3)})
            vlist = []
            for (vx, vy) in vias:
                ix, iy = xy_cell(vx, vy)
                self._stamp_via(ix, iy, bit)
                vlist.append({'x': round(ix * GRID, 3), 'y': round(iy * GRID, 3)})
                if seed_tree:
                    self.tree[net][LAYER_F].add(idx_of(ix, iy))
                    self.tree[net][LAYER_B].add(idx_of(ix, iy))
            lname = LAYER_NAME[layer]
            self.routes.append({'net': net,
                                'segments': {'F.Cu': segs if lname == 'F.Cu' else [],
                                             'B.Cu': segs if lname == 'B.Cu' else []},
                                'vias': vlist, 'prerouted': True})

        def add_endpoint(net, pt):
            ix, iy = xy_cell(*pt)
            self.tree[net][LAYER_F].add(idx_of(ix, iy))

        def seed_pad(net, ref, num):
            for e in self.pad_by_net[net]:
                if e['pad']['ref'] == ref and e['pad']['num'] == str(num):
                    for l, cells in e['cells'].items():
                        self.tree[net][l].update(cells)
                    return
            raise KeyError((net, ref, num))

        u2 = pad('U2', 2); u3 = pad('U2', 3); u4 = pad('U2', 4)
        u5 = pad('U2', 5); u6 = pad('U2', 6)
        c31 = pad('C3', 1); r11 = pad('R1', 1); r21 = pad('R2', 1); r31 = pad('R3', 1)

        # +BAT: U2.2 -> via (66.75,65.25) -> B.Cu -> via (67.50,77.00) -> C3.1
        add('+BAT', LAYER_F, [(u2['x'], u2['y']), (66.90, 65.925), (66.50, 65.25)],
            vias=[(66.50, 65.25)])
        add('+BAT', LAYER_B, [(66.50, 65.25), (67.25, 77.00)])
        add('+BAT', LAYER_F, [(67.25, 77.00), (c31['x'], c31['y'])],
            vias=[(67.25, 77.00)])
        # SHDN: U2.3 -> R1.1
        add('SHDN', LAYER_F, [(u3['x'], u3['y']), (65.85, 66.575),
                              (65.85, 64.50), (r11['x'], r11['y'])])
        # INT: U2.4 -> R2.1
        add('INT', LAYER_F, [(u4['x'], u4['y']), (65.35, 67.225),
                             (65.35, 67.90), (r21['x'], r21['y'])])
        # GND: U2.5 -> via (66.00,69.25) -> B.Cu GND zone
        add('GND', LAYER_F, [(u5['x'], u5['y']), (66.00, 67.875), (66.00, 69.25)],
            vias=[(66.00, 69.25)])
        # R_EXT: U2.6 -> R3.1
        add('R_EXT', LAYER_F, [(u6['x'], u6['y']), (66.75, 68.525),
                               (66.75, 72.50), (r31['x'], r31['y'])])
        seed_pad('+BAT', 'C3', 1)
        seed_pad('SHDN', 'R1', 1)
        seed_pad('INT', 'R2', 1)
        seed_pad('R_EXT', 'R3', 1)

        # ---- right-side control leads ----
        u16 = pad('U2', 16); u17 = pad('U2', 17); u18 = pad('U2', 18)
        c5p1 = pad('C5', 1)
        # C_FILT: U2.16 -> C5.1 (F.Cu)
        add('C_FILT', LAYER_F, [(u16['x'], u16['y']), (78.55, 73.075),
                                (c5p1['x'], c5p1['y'])])
        # GND: U2.18 / U2.17 -> via (77.00,72.00); the router later bridges this
        # via to the main GND tree (the B.Cu zone pocket is isolated by the CA bus)
        add('GND', LAYER_F, [(u18['x'], u18['y']), (76.75, 71.775), (77.00, 72.00)],
            vias=[(77.00, 72.00)], seed_tree=False)
        add('GND', LAYER_F, [(u17['x'], u17['y']), (76.50, 72.425), (77.00, 72.00)])
        # SCL lead: U2.20 -> endpoint (86.50,70.50)
        u20 = pad('U2', 20); u19 = pad('U2', 19)
        add('SCL', LAYER_F, [(u20['x'], u20['y']), (86.25, 70.475), (86.50, 70.50)])
        add_endpoint('SCL', (86.50, 70.50))
        # SDA lead: U2.19 -> endpoint (86.25,71.25)
        add('SDA', LAYER_F, [(u19['x'], u19['y']), (86.00, 71.125), (86.25, 71.25)])
        add_endpoint('SDA', (86.25, 71.25))

        self.prerconnected = {('U2', '17'), ('U2', '18'), ('U2', '5')}
        self.prerouted_leads = {
            'SCL': {('U2', '20')}, 'SDA': {('U2', '19')},
            '+BAT': {('U2', '2'), ('C3', '1')},
            'SHDN': {('U2', '3'), ('R1', '1')},
            'INT': {('U2', '4'), ('R2', '1')},
            'R_EXT': {('U2', '6'), ('R3', '1')},
        }

    def _stamp_segment(self, layer, x1, y1, x2, y2, bit):
        R = R_TRACE_VIA
        ix0 = max(0, int(math.floor((min(x1, x2) - R) / GRID)))
        ix1 = min(NX - 1, int(math.ceil((max(x1, x2) + R) / GRID)))
        iy0 = max(0, int(math.floor((min(y1, y2) - R) / GRID)))
        iy1 = min(NY - 1, int(math.ceil((max(y1, y2) + R) / GRID)))
        ht_l = self.ht[layer]; hv_l = self.hv[layer]
        for iy in range(iy0, iy1 + 1):
            py = iy * GRID; row = iy * NX
            for ix in range(ix0, ix1 + 1):
                px = ix * GRID
                d = seg_point_dist(px, py, x1, y1, x2, y2)
                j = row + ix
                if d < R_TRACE_TRACE:
                    ht_l[j] |= bit; hv_l[j] |= bit
                elif d < R_TRACE_VIA:
                    hv_l[j] |= bit

    def _add_segment_cells_to_tree(self, net, layer, x1, y1, x2, y2):
        R = TRACK_W / 2 + 1e-6
        ix0 = max(0, int(math.floor((min(x1, x2) - R) / GRID)))
        ix1 = min(NX - 1, int(math.ceil((max(x1, x2) + R) / GRID)))
        iy0 = max(0, int(math.floor((min(y1, y2) - R) / GRID)))
        iy1 = min(NY - 1, int(math.ceil((max(y1, y2) + R) / GRID)))
        for iy in range(iy0, iy1 + 1):
            py = iy * GRID
            for ix in range(ix0, ix1 + 1):
                px = ix * GRID
                if seg_point_dist(px, py, x1, y1, x2, y2) <= R:
                    self.tree[net][layer].add(idx_of(ix, iy))

    # ---------------- stamping & allowed ----------------
    def _stamp_step(self, layer, ax, ay, bx, by, bit):
        """Stamp one grid step (cell coords) of a 0.25mm track."""
        x1, y1 = ax * GRID, ay * GRID
        x2, y2 = bx * GRID, by * GRID
        R = R_TRACE_VIA
        ix0 = max(0, min(ax, bx) - int(R / GRID) - 1)
        ix1 = min(NX - 1, max(ax, bx) + int(R / GRID) + 1)
        iy0 = max(0, min(ay, by) - int(R / GRID) - 1)
        iy1 = min(NY - 1, max(ay, by) + int(R / GRID) + 1)
        ht_l = self.ht[layer]; hv_l = self.hv[layer]
        for iy in range(iy0, iy1 + 1):
            py = iy * GRID
            row = iy * NX
            for ix in range(ix0, ix1 + 1):
                px = ix * GRID
                d = seg_point_dist(px, py, x1, y1, x2, y2)
                j = row + ix
                if d < R_TRACE_TRACE:
                    ht_l[j] |= bit
                    hv_l[j] |= bit
                elif d < R_TRACE_VIA:
                    hv_l[j] |= bit

    def _stamp_via(self, ix, iy, bit):
        cx, cy = ix * GRID, iy * GRID
        R = R_VIA_VIA
        ix0 = max(0, ix - int(R / GRID) - 1); ix1 = min(NX - 1, ix + int(R / GRID) + 1)
        iy0 = max(0, iy - int(R / GRID) - 1); iy1 = min(NY - 1, iy + int(R / GRID) + 1)
        for l in (LAYER_F, LAYER_B):
            ht_l = self.ht[l]; hv_l = self.hv[l]
            for yy in range(iy0, iy1 + 1):
                py = yy * GRID; row = yy * NX
                for xx in range(ix0, ix1 + 1):
                    px = xx * GRID
                    d = math.hypot(px - cx, py - cy)
                    j = row + xx
                    if d < R_TRACE_VIA:
                        ht_l[j] |= bit
                    if d < R_VIA_VIA:
                        hv_l[j] |= bit

    def _can_place_trace(self, layer, ix, iy, bit):
        j = iy * NX + ix
        ko = self.keepout_f if layer == LAYER_F else self.keepout_b
        if not self.edge_trace_ok[j] or ko[j]:
            return False
        if self.ht[layer][j] & ~bit:
            return False
        return True

    def _can_place_via(self, ix, iy, bit):
        j = iy * NX + ix
        if not self.edge_via_ok[j] or self.pad_any[j] or self.keepout_f[j] or self.keepout_b[j]:
            return False
        if (self.hv[LAYER_F][j] | self.hv[LAYER_B][j]) & ~bit:
            return False
        return True

    # ---------------- A* search ----------------
    def _astar(self, net, start_nodes, goal_nodes, goal_bbox):
        bit = self.bit[net]
        ht = self.ht
        edge = self.edge_trace_ok
        pad_any = self.pad_any
        hv = self.hv
        edge_via = self.edge_via_ok
        keepout_f = self.keepout_f
        keepout_b = self.keepout_b
        gx0, gx1, gy0, gy1 = goal_bbox
        is_goal = goal_nodes.__contains__
        CAN_DIAG = 1.41421356
        # precompute allowed cache per call? use direct checks
        heap = []
        gscore = {}
        parent = {}
        h0_cache = {}
        for s in start_nodes:
            l, j = divmod(s, N)
            gscore[s] = 0.0
            parent[s] = -1
            ix, iy = j % NX, j // NX
            dx = gx0 - ix if ix < gx0 else (ix - gx1 if ix > gx1 else 0)
            dy = gy0 - iy if iy < gy0 else (iy - gy1 if iy > gy1 else 0)
            h = max(dx, dy) + 0.4142 * min(dx, dy)
            heapq.heappush(heap, (h, 0.0, s))
        while heap:
            f, g, node = heapq.heappop(heap)
            if g > gscore.get(node, INF) + 1e-9:
                continue
            if is_goal(node):
                # reconstruct
                path = []
                cur = node
                while cur != -1:
                    path.append(cur)
                    cur = parent[cur]
                path.reverse()
                return path
            l, j = divmod(node, N)
            ix, iy = j % NX, j // NX
            ht_l = ht[l]
            ko_l = keepout_f if l == LAYER_F else keepout_b
            # neighbours
            for dx, dy, cost in ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
                                 (1, 1, CAN_DIAG), (1, -1, CAN_DIAG), (-1, 1, CAN_DIAG), (-1, -1, CAN_DIAG)):
                nx_ = ix + dx; ny_ = iy + dy
                if nx_ < 0 or ny_ < 0 or nx_ >= NX or ny_ >= NY:
                    continue
                nj = ny_ * NX + nx_
                if not edge[nj] or ko_l[nj] or (ht_l[nj] & ~bit):
                    continue
                if dx and dy:
                    # no corner cutting
                    j1 = iy * NX + nx_
                    j2 = ny_ * NX + ix
                    if (not edge[j1] or ko_l[j1] or (ht_l[j1] & ~bit) or
                            not edge[j2] or ko_l[j2] or (ht_l[j2] & ~bit)):
                        continue
                nn = l * N + nj
                ng = g + cost
                if ng < gscore.get(nn, INF) - 1e-9:
                    gscore[nn] = ng
                    parent[nn] = node
                    hdx = gx0 - nx_ if nx_ < gx0 else (nx_ - gx1 if nx_ > gx1 else 0)
                    hdy = gy0 - ny_ if ny_ < gy0 else (ny_ - gy1 if ny_ > gy1 else 0)
                    h = max(hdx, hdy) + 0.4142 * min(hdx, hdy)
                    heapq.heappush(heap, (ng + h, ng, nn))
            # via to other layer
            if (edge_via[j] and not pad_any[j] and not keepout_f[j] and not keepout_b[j]
                    and not ((hv[0][j] | hv[1][j]) & ~bit)):
                nn = (1 - l) * N + j
                ng = g + VIA_COST
                if ng < gscore.get(nn, INF) - 1e-9:
                    gscore[nn] = ng
                    parent[nn] = node
                    hdx = gx0 - ix if ix < gx0 else (ix - gx1 if ix > gx1 else 0)
                    hdy = gy0 - iy if iy < gy0 else (iy - gy1 if iy > gy1 else 0)
                    h = max(hdx, hdy) + 0.4142 * min(hdx, hdy)
                    heapq.heappush(heap, (ng + h, ng, nn))
        return None

    # ---------------- commit & connect ----------------
    def _commit_path(self, net, path, start_pad_entry, target_idx, target_pad_entry):
        bit = self.bit[net]
        segs_by_layer = {LAYER_F: [], LAYER_B: []}
        vias = []
        # split into runs per layer
        runs = []
        cur_layer = path[0] // N
        cur_run = [path[0]]
        for node in path[1:]:
            l = node // N
            if l == cur_layer:
                cur_run.append(node)
            else:
                runs.append((cur_layer, cur_run))
                vias.append(node % N)
                cur_layer = l
                cur_run = [node]
        runs.append((cur_layer, cur_run))
        for l, run in runs:
            cells = [node % N for node in run]
            # stamp each step & add to tree
            for a, b in zip(cells, cells[1:]):
                ax, ay = a % NX, a // NX
                bx, by = b % NX, b // NX
                self._stamp_step(l, ax, ay, bx, by, bit)
            for j in cells:
                self.tree[net][l].add(l * N + j if False else j)  # stored as cell idx per layer
            # merge into polyline segments (turn points)
            pts = [cell_xy(j) for j in cells]
            simp = [pts[0]]
            for k in range(1, len(pts) - 1):
                x0, y0 = simp[-1]; x1, y1 = pts[k]; x2, y2 = pts[k + 1]
                d1 = (round(x1 - x0, 3), round(y1 - y0, 3))
                d2 = (round(x2 - x1, 3), round(y2 - y1, 3))
                # same direction?
                if abs(d1[0] * d2[1] - d1[1] * d2[0]) > 1e-6 or (d1[0] * d2[0] + d1[1] * d2[1]) <= 0:
                    simp.append(pts[k])
            if pts[-1] != simp[-1]:
                simp.append(pts[-1])
            for a, b in zip(simp, simp[1:]):
                if a == b:
                    continue
                segs_by_layer[l].append({'x1': round(a[0], 3), 'y1': round(a[1], 3),
                                         'x2': round(b[0], 3), 'y2': round(b[1], 3)})
        for j in vias:
            ix, iy = j % NX, j // NX
            self._stamp_via(ix, iy, bit)
            self.tree[net][LAYER_F].add(j)
            self.tree[net][LAYER_B].add(j)
        # add pads to tree
        for entry in (start_pad_entry, target_pad_entry):
            if entry is not None:
                for l, cells in entry['cells'].items():
                    self.tree[net][l].update(cells)
        # save
        self.routes.append({
            'net': net,
            'segments': {LAYER_NAME[LAYER_F]: segs_by_layer[LAYER_F],
                         LAYER_NAME[LAYER_B]: segs_by_layer[LAYER_B]},
            'vias': [{'x': round((j % NX) * GRID, 3), 'y': round((j // NX) * GRID, 3)} for j in vias],
        })

    def _pad_cells_allowed(self, net, entry):
        bit = self.bit[net]
        starts = []
        for l, cells in entry['cells'].items():
            for j in cells:
                ix, iy = j % NX, j // NX
                if self._can_place_trace(l, ix, iy, bit):
                    starts.append(l * N + j)
        return starts

    def _pad_center(self, entry):
        return entry['pad']['x'], entry['pad']['y']

    def route_net(self, net):
        entries = self.pad_by_net[net]
        if len(entries) <= 1 or net == 'C_FILT':
            return True
        if net == 'GND':
            connected = [i for i, e in enumerate(entries)
                         if (e['pad']['ref'], e['pad']['num']) in self.prerconnected]
            remaining = [i for i in range(len(entries)) if i not in connected]
            # main root: U2.5 pad cells + via (66.00,69.25) already seeded
            for ci in connected:
                e = entries[ci]
                if (e['pad']['ref'], e['pad']['num']) == ('U2', '5'):
                    for l, cells in e['cells'].items():
                        self.tree[net][l].update(cells)
            # bridge the U2.17/18 via (77.00,72.00) to the main GND tree
            bix, biy = xy_cell(77.00, 72.00)
            bj = idx_of(bix, biy)
            goal_nodes = set()
            for l in (LAYER_F, LAYER_B):
                for j in self.tree[net][l]:
                    goal_nodes.add(l * N + j)
            ixs = [(gnode % N) % NX for gnode in goal_nodes]
            iys = [(gnode % N) // NX for gnode in goal_nodes]
            bbox = (min(ixs), max(ixs), min(iys), max(iys))
            bridge = self._astar(net, [bj, N + bj], goal_nodes, bbox)
            if bridge is None:
                print('  !! FAILED GND bridge from (77.00,72.00) to main tree')
                return False
            self._commit_path(net, bridge, None, None, None)
            print('  GND bridge (77.00,72.00)->main: %d nodes' % len(bridge))
            # seed pocket root cells now that it is connected
            for ci in connected:
                e = entries[ci]
                if (e['pad']['ref'], e['pad']['num']) in (('U2', '17'), ('U2', '18')):
                    for l, cells in e['cells'].items():
                        self.tree[net][l].update(cells)
            connected_pads = list(connected)
        elif net in getattr(self, 'prerouted_leads', {}):
            keys = self.prerouted_leads[net]
            connected = [i for i, e in enumerate(entries)
                         if (e['pad']['ref'], e['pad']['num']) in keys]
            remaining = [i for i in range(len(entries)) if i not in connected]
            connected_pads = list(connected)
        else:
            connected_pads = None
        bit = self.bit[net]
        if net != 'GND' and net not in getattr(self, 'prerouted_leads', {}):
          # terminal ordering: Prim-like nearest chain
          # start with specific pads if present
          start_guesses = {
            'CA1': 'U2', 'CA2': 'U2', 'CA3': 'U2', 'CA4': 'U2',
            'CA5': 'U2', 'CA6': 'U2', 'CA7': 'U2', 'CA8': 'U2',
            '+BAT': 'BT1', '+3V3': 'U3', 'GND': 'U2',
        }
          pref = start_guesses.get(net)
          if pref:
              idxs = [i for i, e in enumerate(entries) if e['pad']['ref'] == pref]
              connected = [idxs[0]] if idxs else [0]
          else:
              connected = [0]
          remaining = [i for i in range(len(entries)) if i not in connected]
          # add seeded pad cells to tree (CA nets: U2 pad is connected via the
          # manual fan-out; only the fan-out endpoint is a routing target)
          if not net.startswith('CA'):
              for ci in connected:
                  for l, cells in entries[ci]['cells'].items():
                      self.tree[net][l].update(cells)
        failures = 0
        while remaining:
            # pick nearest unconnected pad to any connected pad centre
            best = None
            for ri in remaining:
                ex, ey = self._pad_center(entries[ri])
                dmin = min(math.hypot(ex - self._pad_center(entries[ci])[0],
                                      ey - self._pad_center(entries[ci])[1]) for ci in connected)
                if best is None or dmin < best[0]:
                    best = (dmin, ri)
            ri = best[1]
            remaining.remove(ri)
            entry = entries[ri]
            starts = self._pad_cells_allowed(net, entry)
            if not starts:
                print('  !! no allowed start cells for %s.%s (%s)' % (entry['pad']['ref'], entry['pad']['num'], net))
                failures += 1
                continue
            # goal set: tree nodes
            goal_nodes = set()
            for l in (LAYER_F, LAYER_B):
                for j in self.tree[net][l]:
                    goal_nodes.add(l * N + j)
            # bbox of goals in cells
            ixs = []; iys = []
            for gnode in goal_nodes:
                j = gnode % N
                ixs.append(j % NX); iys.append(j // NX)
            bbox = (min(ixs), max(ixs), min(iys), max(iys))
            # goal set could be huge; use set; also goal pad = target tree (not tracked which pad)
            path = self._astar(net, starts, goal_nodes, bbox)
            if path is None:
                print('  !! FAILED %s: no path from %s.%s' % (net, entry['pad']['ref'], entry['pad']['num']))
                failures += 1
                # still mark pad cells connected? no
                continue
            self._commit_path(net, path, entry, ri, None)
            connected.append(ri)
        return failures == 0

    def _trim_fanout_tails(self):
        """Trim unused B.Cu fan-out tails beyond the furthest grid attachment."""
        for net, pts in self.fanout_tails.items():
            cum = [0.0]
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                cum.append(cum[-1] + math.hypot(x2 - x1, y2 - y1))
            total = cum[-1]
            attachments = []
            b_attach = False
            for g in self.routes:
                if g['net'] != net or g.get('prerouted'):
                    continue
                for lay in ('F.Cu', 'B.Cu'):
                    for s in g['segments'][lay]:
                        for (px, py) in ((s['x1'], s['y1']), (s['x2'], s['y2'])):
                            best = (1e9, 0.0)
                            for i in range(len(pts) - 1):
                                x1, y1 = pts[i]; x2, y2 = pts[i + 1]
                                dx, dy = x2 - x1, y2 - y1
                                L2 = dx * dx + dy * dy
                                t = ((px - x1) * dx + (py - y1) * dy) / L2 if L2 > 0 else 0.0
                                t = max(0.0, min(1.0, t))
                                qx, qy = x1 + t * dx, y1 + t * dy
                                d = math.hypot(px - qx, py - qy)
                                if d < best[0]:
                                    best = (d, cum[i] + t * (cum[i + 1] - cum[i]))
                            if best[0] <= 0.13:
                                # F.Cu grid copper only connects to the B.Cu tail
                                # through the fan-out via at pts[0] (s=0)
                                if lay == 'B.Cu':
                                    attachments.append(best[1])
                                    b_attach = True
                                elif best[1] <= 0.13:
                                    attachments.append(0.0)
                # a grid via sitting on the tail links both layers to it
                for v in g.get('vias', []):
                    px, py = v['x'], v['y']
                    for i in range(len(pts) - 1):
                        x1, y1 = pts[i]; x2, y2 = pts[i + 1]
                        dx, dy = x2 - x1, y2 - y1
                        L2 = dx * dx + dy * dy
                        t = ((px - x1) * dx + (py - y1) * dy) / L2 if L2 > 0 else 0.0
                        t = max(0.0, min(1.0, t))
                        d = math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))
                        if d <= 0.13:
                            attachments.append(cum[i] + t * (cum[i + 1] - cum[i]))
                            b_attach = True
            if not attachments:
                continue
            smax = max(attachments)
            if total - smax < 0.05:
                continue
            if smax < 0.05:
                newpts = [pts[0]]
            else:
                newpts = [pts[0]]
                for i in range(len(pts) - 1):
                    if cum[i + 1] <= smax + 1e-6:
                        newpts.append(pts[i + 1])
                    else:
                        t = (smax - cum[i]) / (cum[i + 1] - cum[i])
                        newpts.append((round(pts[i][0] + t * (pts[i + 1][0] - pts[i][0]), 3),
                                       round(pts[i][1] + t * (pts[i + 1][1] - pts[i][1]), 3)))
                        break
            for g in self.routes:
                if g['net'] == net and g.get('prerouted'):
                    g['segments']['B.Cu'] = [
                        {'x1': round(a[0], 3), 'y1': round(a[1], 3),
                         'x2': round(b[0], 3), 'y2': round(b[1], 3)}
                        for a, b in zip(newpts, newpts[1:])]
                    if smax < 0.05 and not b_attach:
                        # grid route meets the F.Cu lane directly at the would-be
                        # via point: the via and the B.Cu tail are both unnecessary
                        g['vias'] = []
                        print('  removed %s fan-out via+tail (F.Cu direct tap, %.2f mm saved)' % (net, total))
                        continue
            print('  trimmed %s B.Cu fan-out tail: %.2f -> %.2f mm' % (net, total, smax))

    def run(self):
        results = {}
        for net in self.nets:
            t0 = time.time()
            print('routing %s (%d pads) ...' % (net, len(self.pad_by_net[net])))
            ok = self.route_net(net)
            print('  %s  %.2fs' % ('ok' if ok else 'INCOMPLETE', time.time() - t0))
            results[net] = ok
        self._trim_fanout_tails()
        return results


def main():
    pads = json.load(open(os.path.join(C.PCB_DIR, 'scripts', 'pads.json')))
    # sanity: compare with common netlist
    seennet = set()
    for p in pads:
        if p['net']:
            seennet.add(p['net'])
    missing = set(C.NET_PINS) - seennet
    extra = seennet - set(C.NET_PINS)
    if missing or extra:
        print('WARNING net mismatch pads.json vs common:', missing, extra)
    r = Router(pads)
    # start-cell diagnostic per pad for tight footprints
    for net in r.nets:
        for e in r.pad_by_net[net]:
            sc = r._pad_cells_allowed(net, e)
            if not sc:
                print('NO START CELLS:', net, e['pad']['ref'], e['pad']['num'], e['pad']['x'], e['pad']['y'], e['pad']['shape'], e['pad']['sx'], e['pad']['sy'])
    res = r.run()
    out = os.path.join(C.PCB_DIR, 'scripts', 'routes.json')
    json.dump({'routes': r.routes, 'ok': res}, open(out, 'w'), indent=1)
    print('routes ->', out, 'total route groups', len(r.routes))
    print('all ok' if all(res.values()) else 'FAILURES: ' + str([k for k, v in res.items() if not v]))


if __name__ == '__main__':
    main()
