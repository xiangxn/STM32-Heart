#!/usr/bin/env python3
"""Generate project-local footprints (currently the Blue Pill 40-pin module)."""
import os, sys, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C

KICAD_APP = os.environ.get('KICAD_APP', '/Applications/KiCad/KiCad.app')
FPDIR = os.path.join(KICAD_APP, 'Contents', 'SharedSupport', 'footprints')

NS = uuid.UUID('6f2c8c52-1d2e-4c45-9f0f-0d8f0a6c1b11')
def uid(*parts):
    return str(uuid.uuid5(NS, '/'.join(parts)))

def bluepill_footprint():
    lines = []
    a = lines.append
    a('(footprint "BluePill_STM32F103C8T6"')
    a('\t(version 20260206)')
    a('\t(generator "pcbnew")')
    a('\t(generator_version "10.0")')
    a('\t(layer "F.Cu")')
    a('\t(descr "STM32F103C8T6 Blue Pill 40-pin module socket: 2x20 pin headers 2.54mm pitch, 15.24mm row spacing, 53.34x22.86mm body. USB end = -X. Pads 1-20 top row (USB->SWD), 21-40 bottom row (USB->SWD).")')
    a('\t(tags "STM32 BluePill module 40pin")')
    a('\t(property "Reference" "U1"')
    a('\t\t(at 0 -12.6 0)')
    a('\t\t(layer "F.SilkS")')
    a('\t\t(uuid "{}")'.format(uid('bp','ref')))
    a('\t\t(effects (font (size 1 1) (thickness 0.15)))')
    a('\t)')
    a('\t(property "Value" "BluePill STM32F103C8T6"')
    a('\t\t(at 0 12.6 0)')
    a('\t\t(layer "F.Fab")')
    a('\t\t(uuid "{}")'.format(uid('bp','val')))
    a('\t\t(effects (font (size 1 1) (thickness 0.15)))')
    a('\t)')
    a('\t(property "Datasheet" "")')
    a('\t(property "Description" "Blue Pill STM32F103C8T6 40-pin module")')
    a('\t(attr through_hole)')
    a('\t(duplicate_pad_numbers_are_jumpers no)')

    def line(x1, y1, x2, y2, layer, width=0.15, kind='solid'):
        a('\t(fp_line')
        a('\t\t(start {} {})'.format(x1, y1))
        a('\t\t(end {} {})'.format(x2, y2))
        a('\t\t(stroke (width {}) (type {}))'.format(width, kind))
        a('\t\t(layer "{}")'.format(layer))
        a('\t\t(uuid "{}")'.format(uid('bp', layer, str(x1), str(y1), str(x2), str(y2))))
        a('\t)')

    def rect(x1, y1, x2, y2, layer, width=0.15):
        line(x1, y1, x2, y1, layer, width)
        line(x2, y1, x2, y2, layer, width)
        line(x2, y2, x1, y2, layer, width)
        line(x1, y2, x1, y1, layer, width)

    # Courtyard: two narrow header-row strips (the Blue Pill is elevated on
    # female headers on the BACK side, so bottom-side THT pads in the LED
    # matrix under the raised module are allowed; same strips as the board).
    for row_y in (-7.62, 7.62):
        rect(-25.2, row_y - 1.1, 25.2, row_y + 1.1, 'F.CrtYd', 0.05)
    # Fab outline + USB side marker
    rect(-26.67, -11.43, 26.67, 11.43, 'F.Fab', 0.1)
    line(-26.67, -4.0, -23.5, -4.0, 'F.Fab', 0.1)
    line(-26.67, 4.0, -23.5, 4.0, 'F.Fab', 0.1)
    line(-23.5, -4.0, -23.5, 4.0, 'F.Fab', 0.1)
    # Silk outline (keep clear of pads) + USB marker
    line(-26.67, -11.43, 26.67, -11.43, 'F.SilkS', 0.15)
    line(-26.67, 11.43, 26.67, 11.43, 'F.SilkS', 0.15)
    line(-26.67, -11.43, -26.67, -6.5, 'F.SilkS', 0.15)
    line(-26.67, 6.5, -26.67, 11.43, 'F.SilkS', 0.15)
    line(26.67, -11.43, 26.67, 11.43, 'F.SilkS', 0.15)
    line(-26.67, -6.5, -23.9, -4.5, 'F.SilkS', 0.15)
    line(-26.67, 6.5, -23.9, 4.5, 'F.SilkS', 0.15)
    line(-23.9, -4.5, -23.9, 4.5, 'F.SilkS', 0.15)

    def text(txt, x, y, layer, size=0.7, thick=0.12, rot=0, just=None):
        a('\t(fp_text user "{}"'.format(txt))
        a('\t\t(at {} {} {})'.format(x, y, rot))
        a('\t\t(layer "{}")'.format(layer))
        a('\t\t(uuid "{}")'.format(uid('bptext', layer, txt, str(x), str(y))))
        a('\t\t(effects (font (size {} {}) (thickness {})))'.format(size, size, thick))
        a('\t)')

    text('USB', -25.0, 0, 'F.SilkS', 0.8, 0.12, 90)
    text('40-PIN BLUE PILL', 0, 0, 'F.Fab', 1.0, 0.15)

    # Pads 1..20 top row (y=-7.62), 21..40 bottom row (y=+7.62), USB at -X
    for k in range(20):
        x = round(-24.13 + 2.54 * k, 3)
        # top row pad n = 1..20
        n_top = k + 1
        shape = 'rect' if n_top == 1 else 'circle'
        a('\t(pad "{}" thru_hole {}'.format(n_top, shape))
        a('\t\t(at {} -7.62)'.format(x))
        a('\t\t(size 1.7 1.7) (drill 1.0)')
        a('\t\t(layers "*.Cu" "*.Mask")')
        a('\t\t(uuid "{}")'.format(uid('bppad', str(n_top))))
        a('\t)')
        # bottom row pad n = 21..40
        n_bot = 21 + k
        a('\t(pad "{}" thru_hole circle'.format(n_bot))
        a('\t\t(at {} 7.62)'.format(x))
        a('\t\t(size 1.7 1.7) (drill 1.0)')
        a('\t\t(layers "*.Cu" "*.Mask")')
        a('\t\t(uuid "{}")'.format(uid('bppad', str(n_bot))))
        a('\t)')
        # pin name on F.Fab and F.SilkS inside the outline (readable before module is plugged)
        tn = C.BP_TOP[k]
        bn = C.BP_BOTTOM[k]
        text(tn, x, -9.4, 'F.Fab', 0.75, 0.12)
        text(bn, x, 9.4, 'F.Fab', 0.75, 0.12)
    a('\t(embedded_fonts no)')
    a(')')
    return '\n'.join(lines) + '\n'

def led_footprint():
    """LED_D3.0mm with the compact 4.40 x 3.20 mm courtyard used by the board."""
    src = os.path.join(FPDIR, 'LED_THT.pretty', 'LED_D3.0mm.kicad_mod')
    txt = open(src).read()
    old = '(start -1.15 -2.21)\n\t\t(end 3.69 2.21)'
    new = '(start -0.93 -1.6)\n\t\t(end 3.47 1.6)'
    if old not in txt:
        raise RuntimeError('LED_D3.0mm courtyard block not found in ' + src)
    return txt.replace(old, new)


def main():
    lib = os.path.join(C.PCB_DIR, 'heart_lamp.pretty')
    os.makedirs(lib, exist_ok=True)
    with open(os.path.join(lib, 'BluePill_STM32F103C8T6.kicad_mod'), 'w') as f:
        f.write(bluepill_footprint())
    with open(os.path.join(lib, 'LED_D3.0mm.kicad_mod'), 'w') as f:
        f.write(led_footprint())
    with open(os.path.join(C.PCB_DIR, 'fp-lib-table'), 'w') as f:
        f.write('(fp_lib_table\n  (version 7)\n  (lib (name "heart_lamp")(type "KiCad")(uri "${KIPRJMOD}/heart_lamp.pretty")(options "")(descr "Project-local footprints"))\n)\n')
    print('wrote heart_lamp.pretty/BluePill_STM32F103C8T6.kicad_mod, LED_D3.0mm.kicad_mod and fp-lib-table')

if __name__ == '__main__':
    main()
