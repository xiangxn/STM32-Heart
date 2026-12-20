#!/usr/bin/env python3
"""Build heart_lamp.kicad_pcb (footprints, nets, tracks/vias, outline, zone).
Run with KiCad's bundled Python 3.9 (pcbnew)."""
import os, sys, json, math
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pcbnew
import common as C

FPDIR = '/Applications/KiCad/KiCad.app/Contents/SharedSupport/footprints'
CUSTOM_FP = os.path.join(C.PCB_DIR, 'heart_lamp.pretty')

def mm(v):
    return pcbnew.FromMM(v)

def v2(x, y):
    return pcbnew.VECTOR2I_MM(x, y)

def load_fp(ref):
    lib, name = C.COMPONENTS[ref][0]
    if lib == 'heart_lamp':
        fp = pcbnew.FootprintLoad(CUSTOM_FP, name)
    else:
        fp = pcbnew.FootprintLoad(os.path.join(FPDIR, lib + '.pretty'), name)
    if fp is None:
        raise RuntimeError('cannot load footprint %s:%s' % (lib, name))
    x, y, rot = C.PLACEMENT[ref]
    fp.SetPosition(v2(x, y))
    fp.SetOrientationDegrees(rot)
    fp.SetReference(ref)
    fp.SetValue(C.COMPONENTS[ref][1])
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    try:
        fp.SetField('Description', C.COMPONENTS[ref][2])
    except Exception as e:
        print('Description field error', ref, e)
    mpn = C.COMPONENTS[ref][3] if len(C.COMPONENTS[ref]) > 3 else ''
    if mpn:
        try:
            fp.SetField('MPN', mpn)
            for f in fp.GetFields():
                if f.GetName() == 'MPN':
                    f.SetVisible(False)
        except Exception as e:
            print('MPN field error', ref, e)
    return fp

def main():
    board = pcbnew.CreateEmptyBoard()
    try:
        board.SetCopperLayerCount(2)
    except Exception as e:
        print('layer count:', e)
    ds = board.GetDesignSettings()
    try:
        ds.SetBoardThickness(mm(1.6))
    except Exception:
        if hasattr(ds, 'm_BoardThickness'):
            ds.m_BoardThickness = mm(1.6)
    tb = board.GetTitleBlock()
    tb.SetTitle('STM32 Heart Lamp v1 - 52 LED charlieplex matrix (IS31FL3731)')
    tb.SetRevision('v2-compact')
    tb.SetDate('2026-12-20')
    tb.SetComment(0, 'Compact v2: diagram.json LED layout uniformly scaled (1 px = 0.143 mm); Blue Pill on back')

    # ---- nets ----
    netinfo = {}
    for net in C.NET_PINS:
        ni = pcbnew.NETINFO_ITEM(board, C.pcb_net_name(net))
        board.Add(ni)
        netinfo[net] = ni
    print('nets:', len(netinfo))

    # nets for schematic no-connect pins (e.g. unconnected-(U1-NRST-Pad4))
    def nc_net(ref, padnum):
        if ref == 'U1':
            nm = C.BP_PAD_NAMES[int(padnum)]
        elif ref == 'U2':
            nm = C.U2_PIN_NAMES[int(padnum)]
        else:
            return None
        name = 'unconnected-(%s-%s-Pad%s)' % (ref, nm, padnum)
        if name not in ncinfo:
            ni = pcbnew.NETINFO_ITEM(board, name)
            board.Add(ni)
            ncinfo[name] = ni
        return ncinfo[name]
    ncinfo = {}

    # ---- footprints ----
    fps = {}
    for ref in C.COMPONENTS:
        fp = load_fp(ref)
        # schematic link (symbol instance uuid)
        try:
            fp.SetPath(pcbnew.KIID_PATH('/' + C.symbol_uuid(ref)))
        except Exception as e:
            if ref == 'U1':
                print('SetPath error:', e)
        try:
            fp.SetSheetname('/')
            fp.SetSheetfile('heart_lamp.kicad_sch')
        except Exception:
            pass
        board.Add(fp)
        if C.PLACEMENT_SIDE.get(ref) == 'B':
            fp.Flip(fp.GetPosition(), False)
        fps[ref] = fp
        for pad in fp.Pads():
            net = C.PIN_NET.get((ref, pad.GetNumber()))
            if net:
                pad.SetNet(netinfo[net])
            else:
                ninfo = nc_net(ref, pad.GetNumber())
                if ninfo is not None:
                    pad.SetNet(ninfo)
    print('footprints:', len(fps))

    # ---- reference text tweaks ----
    def move_ref(ref, x, y, rot=0, size=1.0, thickness=0.15):
        f = fps[ref].Reference()
        f.SetPosition(v2(x, y))
        f.SetTextAngleDegrees(rot)
        f.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        f.SetTextThickness(mm(thickness))
    # ---- reference text positions (compact v2 layout) ----
    # U1 sits on the BACK side (elevated): reference on bottom silk below module body
    move_ref('U1', 71.74, 66.90, 0, 0.9, 0.14)
    # R1-R3 left of U2: refs to the left / below the bodies
    move_ref('R1', 53.30, 64.40, 0, 0.8, 0.12)
    move_ref('R2', 53.30, 67.80, 0, 0.8, 0.12)
    move_ref('R3', 65.20, 74.70, 0, 0.8, 0.12)
    # R4/R5 (I2C pull-ups) right of the Blue Pill hole rows: refs on the right
    move_ref('R4', 89.60, 55.80, 0, 0.8, 0.12)
    move_ref('R5', 89.60, 59.20, 0, 0.8, 0.12)
    # SMD caps / regulators
    move_ref('U2', 71.74, 75.75, 0, 0.8, 0.12)
    move_ref('U3', 36.20, 31.40, 0, 0.8, 0.12)
    move_ref('C1', 44.50, 32.30, 0, 0.8, 0.12)
    move_ref('C2', 45.50, 41.35, 0, 0.8, 0.12)
    move_ref('C3', 66.00, 75.90, 0, 0.8, 0.12)
    move_ref('C4', 63.80, 76.80, 0, 0.8, 0.12)
    move_ref('C5', 79.50, 75.90, 0, 0.8, 0.12)
    move_ref('C6', 70.00, 56.10, 0, 0.8, 0.12)
    move_ref('SW2', 61.25, 51.20, 0, 0.8, 0.12)
    move_ref('J1', 104.10, 53.70, 0, 0.8, 0.12)
    # LED refs that would sit on the Blue Pill header holes: move below the LED
    move_ref('D34', 79.10, 52.70, 0, 0.8, 0.12)
    move_ref('D37', 96.16, 53.65, 0, 0.8, 0.12)
    move_ref('D49', 47.32, 53.65, 0, 0.8, 0.12)
    move_ref('D52', 68.00, 49.70, 0, 0.8, 0.12)
    # BT1 on the back: ref below the terminal block
    move_ref('BT1', 33.80, 62.70, 0, 0.8, 0.12)

    # ---- board outline (Edge.Cuts) ----
    outline = C.heart_outline_points()
    n = len(outline)
    for i in range(n):
        x1, y1 = outline[i]; x2, y2 = outline[(i + 1) % n]
        sh = pcbnew.PCB_SHAPE(board)
        sh.SetShape(pcbnew.SHAPE_T_SEGMENT)
        sh.SetStart(v2(x1, y1)); sh.SetEnd(v2(x2, y2))
        sh.SetLayer(pcbnew.Edge_Cuts)
        sh.SetWidth(mm(0.1))
        board.Add(sh)

    # ---- tracks & vias ----
    routes = json.load(open(os.path.join(C.PCB_DIR, 'scripts', 'routes.json')))['routes']
    nseg = nvia = 0
    for group in routes:
        ni = netinfo[group['net']]
        for lname, segs in group['segments'].items():
            layer = pcbnew.F_Cu if lname == 'F.Cu' else pcbnew.B_Cu
            for s in segs:
                t = pcbnew.PCB_TRACK(board)
                t.SetStart(v2(s['x1'], s['y1']))
                t.SetEnd(v2(s['x2'], s['y2']))
                t.SetWidth(mm(0.25))
                t.SetLayer(layer)
                t.SetNet(ni)
                board.Add(t)
                nseg += 1
        for v in group['vias']:
            via = pcbnew.PCB_VIA(board)
            via.SetPosition(v2(v['x'], v['y']))
            via.SetWidth(mm(0.6))
            via.SetDrill(mm(0.3))
            via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            via.SetNet(ni)
            board.Add(via)
            nvia += 1
    print('tracks:', nseg, 'vias:', nvia)

    # ---- silkscreen text ----
    def silk_text(txt, x, y, size=0.8, thick=0.12, layer=pcbnew.F_SilkS, rot=0, mirror=False):
        t = pcbnew.PCB_TEXT(board)
        t.SetText(txt)
        t.SetLayer(layer)
        t.SetPosition(v2(x, y))
        t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
        t.SetTextThickness(mm(thick))
        t.SetHorizJustify(pcbnew.GR_TEXT_H_ALIGN_CENTER)
        t.SetTextAngleDegrees(rot)
        if mirror:
            t.SetMirrored(True)
        board.Add(t)
        return t
    # battery terminal polarity labels on the BACK side (terminal is on B.Cu)
    silk_text('GND', 32.60, 61.40, 0.8, 0.12, layer=pcbnew.B_SilkS, mirror=True)
    silk_text('+BAT', 36.60, 61.40, 0.8, 0.12, layer=pcbnew.B_SilkS, mirror=True)
    # board title on the back silkscreen (bottom corridor, clear of THT pads)
    silk_text('STM32 HEART LAMP v1', 71.74, 99.00, 1.5, 0.2, layer=pcbnew.B_SilkS, mirror=True)

    # ---- GND zone on B.Cu ----
    z = pcbnew.ZONE(board)
    z.SetLayer(pcbnew.B_Cu)
    z.SetNet(netinfo['GND'])
    z.SetLocalClearance(mm(0.3))
    z.SetMinThickness(mm(0.25))
    try:
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    except Exception as e:
        print('padconn:', e)
    try:
        z.SetThermalReliefGap(mm(0.3))
        z.SetThermalReliefSpokeWidth(mm(0.3))
    except Exception as e:
        print('thermal:', e)
    z.SetIslandRemovalMode(pcbnew.ISLAND_REMOVAL_MODE_ALWAYS)
    poly = z.Outline()
    poly.NewOutline()
    for (x, y) in C.heart_outline_points(C.OUTLINE_OFFSET_MM - 0.6):
        poly.Append(v2(x, y))
    board.Add(z)

    # fill zones
    board.BuildConnectivity()
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    print('zone filled area (mm^2):', round(sum(zz.GetFilledArea() for zz in board.Zones()) / 1e12, 1))

    out = os.path.join(C.PCB_DIR, C.PROJECT + '.kicad_pcb')
    pcbnew.SaveBoard(out, board)
    print('wrote', out)

if __name__ == '__main__':
    main()
