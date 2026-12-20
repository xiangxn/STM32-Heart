#!/usr/bin/env python3
"""Generate the KiCad schematic (heart_lamp.kicad_sch) and project files."""
import os, sys, math, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C

NS = uuid.UUID('3c1a6f5e-2a77-4a0e-9a39-9b1a3b3f6a11')
def uid(*parts):
    return str(uuid.uuid5(NS, '/'.join(str(p) for p in parts)))

KICAD_SYMDIR = '/Applications/KiCad/KiCad.app/Contents/SharedSupport/symbols'

# ---------------------------------------------------------------------------
# Symbol library helpers
# ---------------------------------------------------------------------------
def extract_symbol_text(lib_file, name):
    t = open(os.path.join(KICAD_SYMDIR, lib_file), encoding='utf-8').read()
    key = '(symbol "%s"' % name
    i = t.find(key)
    if i < 0:
        raise KeyError((lib_file, name))
    j = i; depth = 0
    while j < len(t):
        c = t[j]
        if c == '"':
            j += 1
            while j < len(t) and t[j] != '"':
                if t[j] == '\\': j += 1
                j += 1
        elif c == '(':
            depth += 1
        elif c == ')':
            depth -= 1
            if depth == 0:
                return t[i:j+1]
        j += 1
    raise ValueError(name)

def rename_symbol_text(text, old, new):
    return text.replace('(symbol "%s"' % old, '(symbol "%s"' % new, 1)

def symbol_pins_from_text(text):
    """Parse pin (number, name, x, y, angle, etype) from a symbol definition."""
    pins = []
    # find pin blocks at any nesting; simple scan for '(pin ' then balanced
    idx = 0
    while True:
        i = text.find('(pin ', idx)
        if i < 0: break
        # skip pin_names/pin_numbers
        if text[i:i+13].startswith('(pin_names') or text[i:i+14].startswith('(pin_numbers'):
            idx = i + 4; continue
        j = i; depth = 0
        while j < len(text):
            c = text[j]
            if c == '"':
                j += 1
                while j < len(text) and text[j] != '"':
                    if text[j] == '\\': j += 1
                    j += 1
            elif c == '(':
                depth += 1
            elif c == ')':
                depth -= 1
                if depth == 0: break
            j += 1
        block = text[i:j+1]
        toks = block.split()
        etype = toks[1]
        # at
        def grab(tag, count=1):
            k = block.find('(' + tag + ' ')
            if k < 0: return None
            # parse until balanced close
            m = k; d = 0
            while m < len(block):
                if block[m] == '(':
                    d += 1
                elif block[m] == ')':
                    d -= 1
                    if d == 0: break
                m += 1
            inner = block[k+len(tag)+2:m].strip()
            return inner
        at = grab('at').split()
        num = grab('number').split('"')[1]
        nm = grab('name').split('"')[1] if '"' in grab('name') else ''
        pins.append((num, nm, float(at[0]), float(at[1]), float(at[2]), etype))
        idx = j + 1
    return pins

def pin_transform(px, py, ang):
    a = math.radians(ang)
    bx = px * math.cos(a) + py * math.sin(a)
    by = -px * math.sin(a) + py * math.cos(a)
    return bx, -by   # screen offsets (y down)

# ---------------------------------------------------------------------------
# Custom symbol definitions (S-expression text)
# ---------------------------------------------------------------------------
FONT = '(effects (font (size 1.27 1.27)))'

def pin_line(etype, x, y, ang, length, name, number, name_size=1.0, num_size=1.0, hide_name=False):
    hn = '(hide yes)' if hide_name else ''
    return ('\t\t\t(pin %s line (at %s %s %s) (length %s)\n'
            '\t\t\t\t(name "%s" (effects (font (size %s %s))))\n'
            '\t\t\t\t(number "%s" (effects (font (size %s %s))))\n'
            '\t\t\t)\n') % (etype, x, y, ang, length, name, name_size, name_size,
                            number, num_size, num_size)

def custom_bleupill():
    name = 'BluePill_STM32F103C8T6'
    s = []
    a = s.append
    a('\t(symbol "%s"' % name)
    a('\t\t(pin_names (offset 0.508))')
    a('\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)')
    a('\t\t(property "Reference" "U" (at 0 30.48 0) %s)' % FONT)
    a('\t\t(property "Value" "%s" (at 0 -30.48 0) %s)' % (name, FONT))
    a('\t\t(property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))')
    a('\t\t(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))')
    a('\t\t(property "Description" "STM32F103C8T6 Blue Pill 40-pin module" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))')
    a('\t\t(symbol "%s_0_1"' % name)
    a('\t\t\t(rectangle (start -15.24 27.94) (end 15.24 -27.94) (stroke (width 0.254) (type default)) (fill (type background)))')
    a('\t\t)')
    a('\t\t(symbol "%s_1_1"' % name)
    # left: pads 1..20, right pins next to names
    for k in range(20):
        pad = k + 1
        nm = C.BP_TOP[k]
        y = round(24.13 - k * 2.54, 2)
        et = 'power_in' if nm in ('GND', '3V3') else ('bidirectional' if nm.startswith('P') else 'passive')
        s.append(pin_line(et, -17.78, y, 0, 2.54, nm, str(pad)))
    for k in range(20):
        pad = 21 + k
        nm = C.BP_BOTTOM[k]
        y = round(24.13 - k * 2.54, 2)
        et = 'power_in' if nm in ('GND', '3V3') else ('bidirectional' if nm.startswith('P') else 'passive')
        s.append(pin_line(et, 17.78, y, 180, 2.54, nm, str(pad)))
    a('\t\t)')
    a('\t)')
    return '\n'.join(s)

def custom_is31fl3731():
    name = 'IS31FL3731'
    s = []
    a = s.append
    a('\t(symbol "%s"' % name)
    a('\t\t(pin_names (offset 0.508))')
    a('\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)')
    a('\t\t(property "Reference" "U" (at 0 20.32 0) %s)' % FONT)
    a('\t\t(property "Value" "%s" (at 0 -20.32 0) %s)' % (name, FONT))
    a('\t\t(property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))')
    a('\t\t(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))')
    a('\t\t(property "Description" "IS31FL3731 16x9 Charlieplexed PWM LED driver, I2C, SSOP-28" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))')
    a('\t\t(symbol "%s_0_1"' % name)
    a('\t\t\t(rectangle (start -15.24 17.78) (end 15.24 -17.78) (stroke (width 0.254) (type default)) (fill (type background)))')
    a('\t\t)')
    a('\t\t(symbol "%s_1_1"' % name)
    etype = {2: 'power_in', 5: 'power_in', 3: 'input', 4: 'open_collector',
             19: 'bidirectional', 20: 'input', 18: 'input', 17: 'input'}
    for k in range(1, 15):
        y = round(16.51 - (k - 1) * 2.54, 2)
        s.append(pin_line(etype.get(k, 'passive'), -17.78, y, 0, 2.54, C.U2_PIN_NAMES[k], str(k)))
    for k in range(15, 29):
        y = round(-16.51 + (k - 15) * 2.54, 2)
        s.append(pin_line(etype.get(k, 'passive'), 17.78, y, 180, 2.54, C.U2_PIN_NAMES[k], str(k)))
    a('\t\t)')
    a('\t)')
    return '\n'.join(s)

def custom_mcp1700():
    name = 'MCP1700-3302E_TO'
    s = []
    a = s.append
    a('\t(symbol "%s"' % name)
    a('\t\t(pin_names (offset 0.508))')
    a('\t\t(exclude_from_sim no) (in_bom yes) (on_board yes)')
    a('\t\t(property "Reference" "U" (at 0 11.43 0) %s)' % FONT)
    a('\t\t(property "Value" "%s" (at 0 -12.7 0) %s)' % (name, FONT))
    a('\t\t(property "Footprint" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))')
    a('\t\t(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))')
    a('\t\t(property "Description" "MCP1700 3.3V 250mA LDO, TO-92 pin1=GND pin2=VIN pin3=VOUT" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))')
    a('\t\t(symbol "%s_0_1"' % name)
    a('\t\t\t(rectangle (start -10.16 7.62) (end 10.16 -7.62) (stroke (width 0.254) (type default)) (fill (type background)))')
    a('\t\t)')
    a('\t\t(symbol "%s_1_1"' % name)
    s.append(pin_line('power_in', -12.7, 0, 0, 2.54, 'VIN', '2'))
    s.append(pin_line('power_out', 12.7, 0, 180, 2.54, 'VOUT', '3'))
    s.append(pin_line('power_in', 0, -10.16, 90, 2.54, 'GND', '1'))
    a('\t\t)')
    a('\t)')
    return '\n'.join(s)

def custom_bat_power():
    t = extract_symbol_text('power.kicad_sym', '+3V3')
    t = t.replace('+3V3', '+BAT')
    return '\t' + t

# ---------------------------------------------------------------------------
# Schematic builder
# ---------------------------------------------------------------------------
GRID = 1.27
def g(v):
    return round(round(v / GRID) * GRID, 4)

class Sch:
    def __init__(self):
        self.root = uid('root')
        self.lib_symbols = {}
        self.items = []
        self.pwr_count = 0
        self.flg_count = 0
        self.sym_pin_cache = {}

    def register_lib(self, lib_id, text):
        self.lib_symbols[lib_id] = text

    def wires(self, pts):
        pts = [(g(x), g(y)) for x, y in pts]
        d = ' '.join('(xy %s %s)' % (x, y) for x, y in pts)
        self.items.append('\t(wire\n\t\t(pts %s)\n\t\t(stroke (width 0) (type default))\n\t\t(uuid "%s")\n\t)' % (d, uid('wire', d)))

    def wire(self, x1, y1, x2, y2):
        self.wires([(x1, y1), (x2, y2)])

    def label(self, name, x, y, rot=0, justify='left bottom', size=1.27):
        x, y = g(x), g(y)
        self.items.append('\t(label "%s"\n\t\t(at %s %s %s)\n\t\t(effects (font (size %s %s)) (justify %s))\n\t\t(uuid "%s")\n\t)' % (
            name, round(x, 4), round(y, 4), rot, size, size, justify, uid('label', name, str(x), str(y))))

    def no_connect(self, x, y):
        x, y = g(x), g(y)
        self.items.append('\t(no_connect (at %s %s) (uuid "%s"))' % (round(x, 4), round(y, 4), uid('nc', str(x), str(y))))

    def text(self, txt, x, y, size=1.5, bold=False, color=None, justify='left top', rot=0):
        # escape quotes/newlines
        t = txt.replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n')
        bold_s = '(thickness %s)' % (size * 0.2 if bold else size * 0.15)
        self.items.append('\t(text "%s"\n\t\t(exclude_from_sim no)\n\t\t(at %s %s %s)\n\t\t(effects (font (size %s %s) %s) (justify %s))\n\t\t(uuid "%s")\n\t)' % (
            t, x, y, rot, size, size, bold_s, justify, uid('text', t[:40], str(x), str(y))))

    def symbol_instance(self, lib_id, x, y, rot, ref, value, footprint='', datasheet='',
                        description='', ref_at=None, value_at=None, hide_value=False,
                        hide_ref=False, ref_justify=None, value_justify=None,
                        extra_props=None, in_bom=True):
        x, y = g(x), g(y)
        text = self.lib_symbols[lib_id]
        pins = self.sym_pin_cache.get(lib_id)
        if pins is None:
            pins = symbol_pins_from_text(text)
            self.sym_pin_cache[lib_id] = pins
        if ref_at is None:
            ref_at = (x + 2.54, y - 1.27, 0)
        if value_at is None:
            value_at = (x + 2.54, y + 1.27, 0)
        props = []
        def prop(name, val, at, effects):
            props.append('\t\t(property "%s" "%s"\n\t\t\t(at %s %s %s)\n\t\t\t%s\n\t\t)' % (
                name, str(val).replace('"', '\\"'), at[0], at[1], at[2], effects))
        ref_eff = '(effects (font (size 1.27 1.27))%s%s)' % (
            ' (justify %s)' % ref_justify if ref_justify else '',
            ' (hide yes)' if hide_ref else '')
        val_eff = '(effects (font (size 1.27 1.27))%s%s)' % (
            ' (justify %s)' % value_justify if value_justify else '',
            ' (hide yes)' if hide_value else '')
        prop('Reference', ref, ref_at, ref_eff)
        prop('Value', value, value_at, val_eff)
        prop('Footprint', footprint, (x, y, 0), '(effects (font (size 1.27 1.27)) (hide yes))')
        prop('Datasheet', datasheet, (x, y, 0), '(effects (font (size 1.27 1.27)) (hide yes))')
        prop('Description', description, (x, y, 0), '(effects (font (size 1.27 1.27)) (hide yes))')
        comp = C.COMPONENTS.get(ref)
        if comp and len(comp) > 3 and comp[3]:
            extra_props = dict(extra_props or {})
            extra_props.setdefault('MPN', comp[3])
        if extra_props:
            for k, v in extra_props.items():
                prop(k, v, (x, y, 0), '(effects (font (size 1.27 1.27)) (hide yes))')
        pin_lines = '\n'.join('\t\t(pin "%s" (uuid "%s"))' % (p[0], uid('pin', ref, p[0])) for p in pins)
        block = (
            '\t(symbol\n'
            '\t\t(lib_id "%s")\n'
            '\t\t(at %s %s %s)\n'
            '\t\t(unit 1)\n'
            '\t\t(exclude_from_sim no)\n'
            '\t\t(in_bom %s)\n'
            '\t\t(on_board yes)\n'
            '\t\t(dnp no)\n'
            '\t\t(uuid "%s")\n'
            '%s\n%s\n'
            '\t\t(instances\n'
            '\t\t\t(project "%s"\n'
            '\t\t\t\t(path "/%s"\n'
            '\t\t\t\t\t(reference "%s")\n'
            '\t\t\t\t\t(unit 1)\n'
            '\t\t\t\t)\n'
            '\t\t\t)\n'
            '\t\t)\n'
            '\t)'
        ) % (lib_id, x, y, rot, 'yes' if in_bom else 'no', uid('sym', ref), '\n'.join(props), pin_lines, C.PROJECT, self.root, ref)
        self.items.append(block)
        # return absolute pin positions
        out = {}
        for num, nm, px, py, ang, et in pins:
            dx, dy = pin_transform(px, py, rot)
            out[num] = (round(x + dx, 4), round(y + dy, 4), nm)
        return out

    def power(self, name, x, y, rot=0):
        """name in +3V3, GND, +BAT, PWR_FLAG"""
        lib_id = 'heart_lamp:+BAT' if name == '+BAT' else 'power:' + name
        if name == 'PWR_FLAG':
            self.flg_count += 1
            ref = '#FLG%02d' % self.flg_count
        else:
            self.pwr_count += 1
            ref = '#PWR%02d' % self.pwr_count
        # power symbols: value position & visibility
        if name == 'GND':
            val_at = (x, y + 3.81, 0)
        elif name == 'PWR_FLAG':
            val_at = (x, y - 3.81, 0)
        else:
            val_at = (x, y - 3.556, 0)
        self.symbol_instance(lib_id, x, y, rot, ref, name,
                             ref_at=(x, y - (5.08 if name == 'GND' else 1.27), 0),
                             value_at=val_at, hide_ref=True,
                             description='')
        return x, y

    def render(self):
        libs = '\n'.join(self.lib_symbols[k] for k in sorted(self.lib_symbols))
        header = (
            '(kicad_sch\n'
            '\t(version 20250114)\n'
            '\t(generator "eeschema")\n'
            '\t(generator_version "9.0")\n'
            '\t(uuid "%s")\n'
            '\t(paper "A2")\n'
            '\t(title_block\n'
            '\t\t(title "STM32 心形灯 v1 — PCB 原理图 (Blue Pill 40P + IS31FL3731 + 52x3AR2UD)")\n'
            '\t\t(date "2026-12-20")\n'
            '\t\t(rev "v1-pcb")\n'
            '\t\t(comment 1 "52 LED 布局严格按 diagram.json 坐标，1 px = 0.2 mm")\n'
            '\t\t(comment 2 "U2 VCC=+BAT (LED 电源); +3V3 仅逻辑/上拉/SHDN/INTB")\n'
            '\t\t(comment 3 "无板载电源开关：BT1 接电池盒开关后的 +BAT / GND")\n'
            '\t)\n'
            '\t(lib_symbols\n%s\n\t)\n'
        ) % (self.root, libs)
        footer = (
            '\t(sheet_instances\n\t\t(path "/" (page "1"))\n\t)\n'
            '\t(embedded_fonts no)\n'
            ')\n'
        )
        return header + '\n'.join(self.items) + '\n' + footer


def build():
    s = Sch()
    # --- standard library symbols (embedded) ---
    for lib_id, (libfile, name) in [
        ('Device:R', ('Device.kicad_sym', 'R')),
        ('Device:C', ('Device.kicad_sym', 'C')),
        ('Device:C_Polarized', ('Device.kicad_sym', 'C_Polarized')),
        ('Device:LED', ('Device.kicad_sym', 'LED')),
        ('power:+3V3', ('power.kicad_sym', '+3V3')),
        ('power:GND', ('power.kicad_sym', 'GND')),
        ('power:PWR_FLAG', ('power.kicad_sym', 'PWR_FLAG')),
        ('Connector_Generic:Conn_01x02', ('Connector_Generic.kicad_sym', 'Conn_01x02')),
        ('Connector_Generic:Conn_01x04', ('Connector_Generic.kicad_sym', 'Conn_01x04')),
        ('Switch:SW_Push', ('Switch.kicad_sym', 'SW_Push')),
    ]:
        txt = extract_symbol_text(libfile, name)
        txt = rename_symbol_text(txt, name, lib_id)
        # indent the embedded symbol definition by one tab
        txt = '\n'.join('\t' + ln for ln in txt.splitlines())
        s.register_lib(lib_id, txt)
    # custom symbols (unprefixed text is also written to heart_lamp.kicad_sym)
    custom_texts = {
        '+BAT': custom_bat_power(),
        'BluePill_STM32F103C8T6': custom_bleupill(),
        'IS31FL3731': custom_is31fl3731(),
        'MCP1700-3302E_TO': custom_mcp1700(),
    }
    for nm, txt in custom_texts.items():
        emb = rename_symbol_text(txt, nm, 'heart_lamp:' + nm)
        s.register_lib('heart_lamp:' + nm, emb)
    # project symbol library + sym-lib-table
    symlib = ('(kicad_symbol_lib\n\t(version 20251024)\n\t(generator "kicad_symbol_editor")\n\t(generator_version "10.0")\n'
              + '\n'.join(custom_texts[k] for k in sorted(custom_texts)) + '\n)\n')
    with open(os.path.join(C.PCB_DIR, 'heart_lamp.kicad_sym'), 'w', encoding='utf-8') as f:
        f.write(symlib)
    with open(os.path.join(C.PCB_DIR, 'sym-lib-table'), 'w') as f:
        f.write('(sym_lib_table\n  (version 7)\n  (lib (name "heart_lamp")(type "KiCad")(uri "${KIPRJMOD}/heart_lamp.kicad_sym")(options "")(descr "Project-local symbols"))\n)\n')

    # ------------------------------------------------------------------
    # section headers / notes
    # ------------------------------------------------------------------
    s.text('STM32 心形灯 v1 — 原理图', 20, 8, size=4.0, bold=True)
    s.text('电源 / Power', 20, 20, size=2.6, bold=True)
    s.text('主控 U1 — Blue Pill 40-pin 模块', 20, 118, size=2.6, bold=True)
    s.text('LED 驱动 U2 — IS31FL3731 + 控制外围', 200, 20, size=2.6, bold=True)
    s.text('LED 矩阵 A — 52 × 3AR2UD', 355, 20, size=2.6, bold=True)
    for _c in range(1, 8):
        s.text('列 %d' % _c, 375.92 + (_c - 1) * 30.48, 30, size=1.8)
    for r in range(1, 9):
        s.text('R%d' % r, 357, 41.91 + (r - 1) * 22.86 - 2, size=1.8)

    # ------------------------------------------------------------------
    # Power section
    # ------------------------------------------------------------------
    # BT1: 2-pin terminal (battery box after its switch)
    pins = s.symbol_instance('Connector_Generic:Conn_01x02', 45, 52, 0, 'BT1',
                             C.COMPONENTS['BT1'][1], footprint=':'.join(C.FP_BT),
                             description=C.COMPONENTS['BT1'][2],
                             ref_at=(45, 45, 0), value_at=(45, 59, 0))
    # pin1 (+BAT) at (39.92,52), pin2 GND at (39.92,54.54)
    x1, y1, _ = pins['1']; x2, y2, _ = pins['2']
    s.wire(x1, y1, 30, y1); s.power('+BAT', 30, y1)
    s.wire(x2, y2, 30, y2); s.power('GND', 30, y2)
    # PWR_FLAGs
    s.power('PWR_FLAG', 45, 66)
    s.wire(45, 66, 45, 70); s.power('+BAT', 45, 70)
    s.power('PWR_FLAG', 60, 66)
    s.wire(60, 66, 60, 70); s.power('GND', 60, 70)
    # U3 MCP1700
    pins = s.symbol_instance('heart_lamp:MCP1700-3302E_TO', 110, 52, 0, 'U3',
                             C.COMPONENTS['U3'][1], footprint=':'.join(C.FP_U3),
                             description=C.COMPONENTS['U3'][2],
                             ref_at=(110, 38, 0), value_at=(110, 63, 0))
    x, y, _ = pins['2']; s.wire(x, y, x - 14, y); s.power('+BAT', x - 14, y)
    x, y, _ = pins['3']; s.wire(x, y, x + 14, y); s.power('+3V3', x + 14, y)
    x, y, _ = pins['1']; s.wire(x, y, x, y + 12); s.power('GND', x, y + 12)
    # C1 / C2
    for ref, cpos, top_net in [('C1', (78, 88), '+BAT'),
                               ('C2', (100, 88), '+3V3')]:
        pins = s.symbol_instance('Device:C', cpos[0], cpos[1], 0, ref, C.COMPONENTS[ref][1],
                                 footprint=':'.join(C.COMPONENTS[ref][0]),
                                 description=C.COMPONENTS[ref][2],
                                 ref_at=(cpos[0] + 2.54, cpos[1] - 1.27, 0),
                                 value_at=(cpos[0] + 2.54, cpos[1] + 1.27, 0))
        x, y, _ = pins['1']; s.wire(x, y, x, y - 5); s.power(top_net, x, y - 5)
        x, y, _ = pins['2']; s.wire(x, y, x, y + 5); s.power('GND', x, y + 5)
    s.text('BT1 接线端子: 电池盒(已带开关) 直接接 +BAT / GND；板上不设电源开关。', 20, 78, size=1.3)
    s.text('U3: MCP1700-3302E/TO  TO-92  1=GND, 2=VIN, 3=VOUT', 20, 95, size=1.3)
    s.text('C1=1uF/≥10V X7R (VIN), C2=4.7uF/≥10V X7R (VOUT)', 20, 101, size=1.3)

    # ------------------------------------------------------------------
    # U1 Blue Pill section
    # ------------------------------------------------------------------
    u1x, u1y = 95, 195
    pins = s.symbol_instance('heart_lamp:BluePill_STM32F103C8T6', u1x, u1y, 0, 'U1',
                             C.COMPONENTS['U1'][1], footprint=':'.join(C.FP_U1),
                             description=C.COMPONENTS['U1'][2], ref_at=(u1x, u1y - 31.5, 0),
                             value_at=(u1x, u1y + 31.5, 0))
    # connect used pins with stubs, NC the rest
    for pad in range(1, 41):
        num = str(pad); px, py, nm = pins[num]
        net = C.PIN_NET.get(('U1', num))
        side_left = pad <= 20
        stub = 8.89
        ex = px - stub if side_left else px + stub
        if net is None:
            s.no_connect(px, py)
            continue
        s.wire(px, py, ex, py)
        if net in ('+BAT', '+3V3', 'GND'):
            s.power(net, ex, py)
        else:
            if side_left:
                s.label(net, ex, py, 180, 'right bottom')
            else:
                s.label(net, ex, py, 0, 'left bottom')
    s.text('U1 = Blue Pill 40-foot module (2×20, 2.54mm). 仅 3V3/GND + I2C(PB6/PB7)/SHDN(PB5)/INT(PA1)/BTN(PA0)/UART(PA9/PA10) 连接。', 20, 235, size=1.35)
    s.text('3V3 仅由 U3 MCP1700 供电；VIN/5V/USB 不接；PB5=高电平使能 U2 SDB。', 20, 242, size=1.35)
    s.text('I2C1: PB6=SCL, PB7=SDA, 400kHz, 地址 0x74 (AD=GND)。', 20, 249, size=1.35)

    # ------------------------------------------------------------------
    # U2 IS31FL3731 section
    # ------------------------------------------------------------------
    u2x, u2y = 265, 105
    pins = s.symbol_instance('heart_lamp:IS31FL3731', u2x, u2y, 0, 'U2',
                             C.COMPONENTS['U2'][1], footprint=':'.join(C.FP_U2),
                             description=C.COMPONENTS['U2'][2], ref_at=(u2x, u2y - 21.0, 0),
                             value_at=(u2x, u2y + 21.0, 0))
    for pin in range(1, 29):
        num = str(pin); px, py, nm = pins[num]
        net = C.PIN_NET.get(('U2', num))
        left = pin <= 14
        stub = 11.43
        ex = px - stub if left else px + stub
        if net is None:
            s.no_connect(px, py)
            continue
        s.wire(px, py, ex, py)
        if net in ('+BAT', '+3V3', 'GND'):
            s.power(net, ex, py)
        elif left:
            s.label(net, ex, py, 180, 'right bottom')
        else:
            s.label(net, ex, py, 0, 'left bottom')
    s.text('U2 = IS31FL3731-SALS2 (SSOP-28, 0.65mm); VCC(+BAT)=LED 恒流电源；逻辑/SHDN/INTB 3.3V。', 200, 128, size=1.35)
    s.text('R_EXT = 20kΩ 1% → 单颗平均 3.2mA, 52 颗约 168mA；CA9/CB1-CB9 不接。', 200, 135, size=1.35)

    # helper for vertical 2-pin passives (R/C)
    def two_pin(lib_id, ref, cx, cy, top_net, bot_net, value, desc, sign=None):
        # Device:R/C pins: pin1 at lib y=+3.81 (top), pin2 at -3.81 (bottom)
        pins = s.symbol_instance(lib_id, cx, cy, 0, ref, C.COMPONENTS[ref][1],
                                 footprint=':'.join(C.COMPONENTS[ref][0]),
                                 description=C.COMPONENTS[ref][2],
                                 ref_at=(cx + 2.54, cy - 1.27, 0),
                                 value_at=(cx + 2.54, cy + 1.27, 0),
                                 value_justify='left')
        x, y, _ = pins['1']; s.wire(x, y, x, y - 3.81)
        if sign == '+': s.text('+', x + 1.0, y - 1.5, size=1.6, bold=True)
        if top_net in ('+BAT', '+3V3', 'GND'):
            s.power(top_net, x, y - 3.81)
        else:
            s.label(top_net, x, y - 3.81, 0, 'left bottom')
        x, y, _ = pins['2']; s.wire(x, y, x, y + 3.81)
        if bot_net in ('+BAT', '+3V3', 'GND'):
            s.power(bot_net, x, y + 3.81)
        else:
            s.label(bot_net, x, y + 3.81, 0, 'left bottom')

    # control peripherals around U2
    two_pin('Device:R', 'R1', 210, 145, 'SHDN', 'GND', '100k 1%', 'SDB pull-down')
    two_pin('Device:R', 'R2', 232, 145, 'INT', '+3V3', '2.2k 1%', 'INTB pull-up')
    two_pin('Device:R', 'R3', 254, 145, 'R_EXT', 'GND', '20k 1%', 'R_EXT set current')
    two_pin('Device:C', 'C5', 300, 160, 'C_FILT', 'GND', '100nF/16V X7R', 'C_FILT capacitor')
    two_pin('Device:C_Polarized', 'C3', 300, 135, '+BAT', 'GND', '22uF/16V Tantalum', 'U2 VCC bulk (+ to +BAT)', sign='+')
    two_pin('Device:C', 'C4', 325, 135, '+BAT', 'GND', '100nF/16V X7R', 'U2 VCC HF decoupling')
    two_pin('Device:R', 'R4', 215, 205, '+3V3', 'SDA', '2.2k 1%', 'SDA pull-up')
    two_pin('Device:R', 'R5', 235, 205, '+3V3', 'SCL', '2.2k 1%', 'SCL pull-up')
    # SW2 + C6
    pins = s.symbol_instance('Switch:SW_Push', 290, 200, 0, 'SW2', C.COMPONENTS['SW2'][1],
                             footprint=':'.join(C.FP_SW),
                             description=C.COMPONENTS['SW2'][2],
                             ref_at=(290, 193, 0), value_at=(290, 207, 0))
    x, y, _ = pins['1']; s.wire(x, y, x - 7.62, y); s.label('BTN', x - 7.62, y, 180, 'right bottom')
    x, y, _ = pins['2']; s.wire(x, y, x + 7.62, y); s.power('GND', x + 7.62, y)
    two_pin('Device:C', 'C6', 325, 200, 'BTN', 'GND', '100nF/16V X7R', 'BTN debounce')
    # J1 debug UART
    pins = s.symbol_instance('Connector_Generic:Conn_01x04', 315, 245, 0, 'J1',
                             C.COMPONENTS['J1'][1], footprint=':'.join(C.FP_J1),
                             description=C.COMPONENTS['J1'][2],
                             ref_at=(315, 237, 0), value_at=(315, 259, 0))
    jnets = {'1': '+3V3', '2': 'GND', '3': 'TX', '4': 'RX'}
    for num, net in jnets.items():
        x, y, _ = pins[num]
        s.wire(x, y, x - 10.16, y)
        if net in ('+BAT', '+3V3', 'GND'):
            s.power(net, x - 10.16, y)
        else:
            s.label(net, x - 10.16, y, 180, 'right bottom')
    s.text('J1 调试串口: 1=+3V3, 2=GND, 3=TX/PA9, 4=RX/PA10 (可选)', 280, 266, size=1.3)

    # ------------------------------------------------------------------
    # LED matrix 8x7
    # ------------------------------------------------------------------
    col_x0, row_y0 = 375.92, 41.91
    dx, dy = 30.48, 22.86
    for n in range(1, 53):
        d = f'D{n}'
        r, c = C.LED_MATRIX[d]
        cx = col_x0 + (c - 1) * dx
        cy = row_y0 + (r - 1) * dy
        knet, anet = C.LED_KA[d]
        pins = s.symbol_instance('Device:LED', cx, cy, 0, d, C.COMPONENTS[d][1],
                                 footprint=':'.join(C.FP_LED),
                                 description=C.COMPONENTS[d][2],
                                 ref_at=(cx, cy - 4.2, 0), value_at=(cx, cy + 4.2, 0))
        x, y, _ = pins['1']  # K, left
        s.wire(x, y, cx - 8.89, y)
        s.label(knet, cx - 8.89, y, 180, 'right bottom')
        x, y, _ = pins['2']  # A, right
        s.wire(x, y, cx + 8.89, y)
        s.label(anet, cx + 8.89, y, 0, 'left bottom')
    # empty matrix cells R8C1, R8C2, R8C6, R8C7
    for c in (1, 2, 6, 7):
        cx = col_x0 + (c - 1) * dx
        cy = row_y0 + 7 * dy
        s.text('空位\n(不装)', cx - 5, cy - 5, size=1.3)
    s.text('接线规则: K=阴极→CA(行), A=阳极→除本行外的第 y 个 CA 引脚 (升序 CA1..CA8)。\n'
           'LED 索引 = (列-1) + 16×(行-1); PWM 地址 = 0x24 + 索引; 未用位置 PWM=0。\n'
           'R8C1/R8C2/R8C6/R8C7 空位不装; 位号 D1-D52 与 diagram.json / 固件一致。',
           355, 222, size=1.4)
    s.text('原理图说明:\n'
           '1. 52 颗 LED 全部按 design_is31fl3731.md 4.2 节接线表连接; 无串联限流电阻。\n'
           '2. 电源: 3×AAA(4.5V, 电池盒开关后) → +BAT → U2 VCC 与 U3 VIN; U3 → +3V3 → U1 3V3。\n'
           '3. U2 地址 0x74 (AD=GND); IN=GND; C_FILT 经 C5 接地; R_EXT=20k 到 GND。\n'
           '4. 板载不设电源开关; 电池正/负直接接 BT1 接线端子 (+BAT / GND)。\n'
           '5. C3 钽电容 + 接 +BAT; C4 紧贴 U2 pin2/5; U1 只从 3V3 引脚供电, 不接 5V/VIN/USB。',
           20, 300, size=1.5)

    out = os.path.join(C.PCB_DIR, C.PROJECT + '.kicad_sch')
    with open(out, 'w', encoding='utf-8') as f:
        f.write(s.render())
    print('wrote', out)

    # project file (minimal; KiCad fills defaults)
    pro_path = os.path.join(C.PCB_DIR, C.PROJECT + '.kicad_pro')
    if not os.path.exists(pro_path):
        import json
        pro = {
            "board": {"design_settings": {"rules": {}}},
            "meta": {"filename": C.PROJECT + '.kicad_pro', "version": 1},
            "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
            "sheets": [["00000000-0000-0000-0000-000000000000", ""]],
            "text_variables": {}
        }
        json.dump(pro, open(pro_path, 'w'), indent=2)
        print('wrote', pro_path)


if __name__ == '__main__':
    build()
