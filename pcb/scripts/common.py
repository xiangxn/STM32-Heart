"""Single source of truth for the heart-lamp PCB project.

- LED positions come strictly from ../diagram.json (Wokwi `left`/`top`).
- Mapping: 1 px = 0.143 mm (compact v2, uniform scale of diagram.json), Wokwi Y-down -> KiCad Y-down.
- Schematic and PCB generators both import this module.
"""
import json
import math
import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
PCB_DIR = os.path.dirname(HERE)
REPO_DIR = os.path.dirname(PCB_DIR)
PROJECT = "heart_lamp"

# ---------------------------------------------------------------------------
# LED layout (diagram.json)
# ---------------------------------------------------------------------------
# v2 compact board (<= 100 x 100 mm for JLCPCB free-coupon size class):
# the whole diagram.json LED layout is scaled uniformly from 0.2 to 0.143 mm/px
# (x0.715 about the heart centre) so the board becomes 99.17 x 92.25 mm.
# The Blue Pill (U1) moves to the BACK side on raised female headers, so the
# heart interior no longer has to hold the 53.34 x 22.86 mm module body.
SCALE_MM_PER_PX = 0.143
X_MIN_PX = 461.3          # D25 left
Y_MIN_PX = -294.4         # D5/D29 top
# margins chosen so that new = heart_centre + (old(0.2 mm/px, 8 mm) - centre) * 0.715
MARGIN_X_MM = 26.1659
MARGIN_Y_MM = 24.5129


def wokwi_to_pcb(left_px, top_px):
    """Map a Wokwi LED origin (left, top) to the LED body-centre on the PCB.

    Uniform 1 px = 0.143 mm mapping of diagram.json (Y-down in both systems).
    """
    return (
        round((left_px - X_MIN_PX) * SCALE_MM_PER_PX + MARGIN_X_MM, 4),
        round((top_px - Y_MIN_PX) * SCALE_MM_PER_PX + MARGIN_Y_MM, 4),
    )


def load_diagram_leds():
    with open(os.path.join(REPO_DIR, "diagram.json"), encoding="utf-8") as f:
        d = json.load(f)
    leds = {}
    for p in d["parts"]:
        if p["type"] == "wokwi-led":
            leds[p["id"]] = (p["left"], p["top"])
    return leds


DIAGRAM_LEDS = load_diagram_leds()
LED_POS = {name: wokwi_to_pcb(x, y) for name, (x, y) in DIAGRAM_LEDS.items()}

# ---------------------------------------------------------------------------
# LED K/A nets (design_is31fl3731.md section 4.2)
# ---------------------------------------------------------------------------
_K_ROWS = [
    (1, range(1, 8)),    # D1-D7   K=CA1
    (2, range(8, 15)),   # D8-D14  K=CA2
    (3, range(15, 22)),  # D15-D21 K=CA3
    (4, range(22, 29)),  # D22-D28 K=CA4
    (5, range(29, 36)),  # D29-D35 K=CA5
    (6, range(36, 43)),  # D36-D42 K=CA6
    (7, range(43, 50)),  # D43-D49 K=CA7
    (8, range(50, 53)),  # D50-D52 K=CA8
]
LED_KA = {}
for krow, nums in _K_ROWS:
    knet = f"CA{krow}"
    # matrix row krow has 7 cells (R8C1,R8C2,R8C6,R8C7 empty); D50..D52 occupy C3..C5
    if krow <= 7:
        cols = list(range(1, 8))
    else:
        cols = [3, 4, 5]
    for num, col in zip(nums, cols):
        # anode = the col-th CA pin excluding own K net, ascending CA1..CA8
        others = [f"CA{i}" for i in range(1, 9) if i != krow]
        LED_KA[f"D{num}"] = (knet, others[col - 1])

# matrix position of each LED (row, col) 1-based, for schematic matrix layout
LED_MATRIX = {}
for num in range(1, 53):
    if num <= 49:
        r = (num - 1) // 7 + 1
        c = (num - 1) % 7 + 1
    else:
        r = 8
        c = (num - 50) + 3
    LED_MATRIX[f"D{num}"] = (r, c)

CA_NETS = [f"CA{i}" for i in range(1, 9)]

# ---------------------------------------------------------------------------
# Components / footprints
# ---------------------------------------------------------------------------
FP_LED = ("heart_lamp", "LED_D3.0mm")
FP_U1 = ("heart_lamp", "BluePill_STM32F103C8T6")
FP_U2 = ("Package_SO", "SSOP-28_5.3x10.2mm_P0.65mm")
FP_U3 = ("Package_TO_SOT_THT", "TO-92_Inline")
FP_R = ("Resistor_THT", "R_Axial_DIN0207_L6.3mm_D2.5mm_P7.62mm_Horizontal")
FP_C0805 = ("Capacitor_SMD", "C_0805_2012Metric")
FP_C1206 = ("Capacitor_SMD", "C_1206_3216Metric")
FP_C3 = ("Capacitor_Tantalum_SMD", "CP_EIA-6032-28_Kemet-C")
FP_SW = ("Button_Switch_THT", "SW_PUSH_6mm")
FP_BT = ("TerminalBlock_Phoenix",
        "TerminalBlock_Phoenix_MKDS-1-2-3.81_1x02_P3.81mm_Horizontal")
FP_J1 = ("Connector_PinHeader_2.54mm", "PinHeader_1x04_P2.54mm_Vertical")

# Blue Pill 40-pin module, physical pin names per pad number (see README).
# Measured from the standard STM32F103C8T6 Blue Pill board: 53.34 x 22.86 mm,
# two 1x20 headers 2.54 mm pitch, rows 15.24 mm apart, USB connector at -X.
# pads 1..20  = top row  (y=-7.62), left(USB)->right(SWD)
# pads 21..40 = bottom row (y=+7.62), left(USB)->right(SWD)
BP_TOP = ["GND", "GND", "3V3", "NRST", "PB11", "PB10", "PB1", "PB0",
          "PA7", "PA6", "PA5", "PA4", "PA3", "PA2", "PA1", "PA0",
          "PC15", "PC14", "PC13", "VBAT"]
BP_BOTTOM = ["PB12", "PB13", "PB14", "PB15", "PA8", "PA9", "PA10", "PA11",
             "PA12", "PA15", "PB3", "PB4", "PB5", "PB6", "PB7", "PB8",
             "PB9", "5V", "GND", "3V3"]
BP_PAD_NAMES = {i + 1: n for i, n in enumerate(BP_TOP)}
BP_PAD_NAMES.update({21 + i: n for i, n in enumerate(BP_BOTTOM)})
BP_NAME_TO_PADS = {}
for _pad, _name in BP_PAD_NAMES.items():
    BP_NAME_TO_PADS.setdefault(_name, []).append(_pad)

# U2 IS31FL3731 SSOP-28 pin names
U2_PIN_NAMES = {
    1: "CA9", 2: "VCC", 3: "SDB", 4: "INTB", 5: "GND", 6: "R_EXT",
    7: "CB1", 8: "CB2", 9: "CB3", 10: "CB4", 11: "CB5", 12: "CB6",
    13: "CB7", 14: "CB8", 15: "CB9", 16: "C_FILT", 17: "IN", 18: "AD",
    19: "SDA", 20: "SCL", 21: "CA1", 22: "CA2", 23: "CA3", 24: "CA4",
    25: "CA5", 26: "CA6", 27: "CA7", 28: "CA8",
}

# ---------------------------------------------------------------------------
# Netlist (pin -> net), matching schematic_is31fl3731.svg / BOM section 5
# ---------------------------------------------------------------------------
NET_PINS = {
    "+BAT": [("BT1", "1"), ("U2", "2"), ("U3", "2"),
             ("C1", "1"), ("C3", "1"), ("C4", "1")],
    "+3V3": [("U3", "3"), ("U1", "3"), ("U1", "40"),
             ("R2", "2"), ("R4", "1"), ("R5", "1"), ("C2", "1"), ("J1", "1")],
    "GND": [("BT1", "2"), ("U2", "5"), ("U2", "17"), ("U2", "18"),
            ("U3", "1"), ("U1", "1"), ("U1", "2"), ("U1", "39"),
            ("R1", "2"), ("R3", "2"),
            ("C1", "2"), ("C2", "2"), ("C3", "2"), ("C4", "2"),
            ("C5", "2"), ("C6", "2"),
            ("SW2", "2"), ("J1", "2")],
    "SCL": [("U1", "34"), ("U2", "20"), ("R5", "2")],
    "SDA": [("U1", "35"), ("U2", "19"), ("R4", "2")],
    "SHDN": [("U1", "33"), ("U2", "3"), ("R1", "1")],
    "INT": [("U1", "15"), ("U2", "4"), ("R2", "1")],
    "BTN": [("U1", "16"), ("SW2", "1"), ("C6", "1")],
    "TX": [("U1", "26"), ("J1", "3")],
    "RX": [("U1", "27"), ("J1", "4")],
    "R_EXT": [("U2", "6"), ("R3", "1")],
    "C_FILT": [("U2", "16"), ("C5", "1")],
}
# SW2 SW_PUSH_6mm footprint has two pads numbered "1" and two numbered "2";
# schematic pin 1 (BTN) maps to both pad-1 holes, pin 2 (GND) to both pad-2.

for _i in range(1, 9):
    _net = f"CA{_i}"
    _pins = [("U2", str(20 + _i))]
    for _d, (_k, _a) in LED_KA.items():
        if _k == _net:
            _pins.append((_d, "1"))   # cathode pad
        if _a == _net:
            _pins.append((_d, "2"))   # anode pad
    NET_PINS[_net] = _pins

def pin_to_net():
    m = {}
    for net, pins in NET_PINS.items():
        for ref, pin in pins:
            m[(ref, pin)] = net
    return m


PIN_NET = pin_to_net()

# ---------------------------------------------------------------------------
# Component data (for schematic / BOM / placement)
# ---------------------------------------------------------------------------
# ref: (footprint tuple, value, description, MPN/notes)
COMPONENTS = {
    "U1": (FP_U1, "BluePill STM32F103C8T6",
           "STM32F103C8T6 Blue Pill 40-pin module (3V3 only)", "Blue Pill module"),
    "U2": (FP_U2, "IS31FL3731-SALS2",
           "IS31FL3731 16x9 Charlieplexed LED matrix driver, SSOP-28", "IS31FL3731-SALS2"),
    "U3": (FP_U3, "MCP1700-3302E/TO",
           "3.3V 250mA LDO, TO-92 (1=GND 2=VIN 3=VOUT)", "MCP1700-3302E/TO"),
    "R1": (FP_R, "100k 1%", "SDB pull-down (THT axial 1/4W)", ""),
    "R2": (FP_R, "2.2k 1%", "INTB pull-up to +3V3 (THT axial 1/4W)", ""),
    "R3": (FP_R, "20k 1%", "R_EXT, ILED(avg)=64.7/R_EXT[kOhm]mA (THT axial 1/4W)", ""),
    "R4": (FP_R, "2.2k 1%", "SDA pull-up to +3V3 (THT axial 1/4W)", ""),
    "R5": (FP_R, "2.2k 1%", "SCL pull-up to +3V3 (THT axial 1/4W)", ""),
    "C1": (FP_C0805, "1uF/10V X7R", "U3 input capacitor (SMD 0805)", ""),
    "C2": (FP_C1206, "4.7uF/10V X7R", "U3 output capacitor (SMD 1206)", ""),
    "C3": (FP_C3, "22uF/16V Tantalum", "U2 VCC bulk; + to +BAT (SMD tantalum EIA-6032)", ""),
    "C4": (FP_C0805, "100nF/16V X7R", "U2 VCC HF decoupling pin 2/5 (SMD 0805)", ""),
    "C5": (FP_C0805, "100nF/16V X7R", "C_FILT pin 16 (SMD 0805)", ""),
    "C6": (FP_C0805, "100nF/16V X7R", "PA0/BTN debounce (SMD 0805)", ""),
    "SW2": (FP_SW, "6x6mm Tactile", "Mode button BTN->GND", ""),
    "BT1": (FP_BT, "3xAAA 4.5V", "Battery terminal (+BAT/GND); battery box switch", ""),
    "J1": (FP_J1, "1x4 2.54mm", "Debug UART: 1=+3V3 2=GND 3=TX/PA9 4=RX/PA10", ""),
}
for _i in range(1, 53):
    _d = f"D{_i}"
    COMPONENTS[_d] = (FP_LED, "3AR2UD",
                      "3mm red LED (K=pin1/pad1, A=pin2/pad2)", "3AR2UD")

# ---------------------------------------------------------------------------
# PCB placement: ref -> (x_mm, y_mm, rotation_deg)
# For LED Dn the origin is placed so the LED body centre is LED_POS[Dn].
# ---------------------------------------------------------------------------
PLACEMENT = {
    # ---- v2 compact layout (99.17 x 92.25 mm heart) ----
    # Blue Pill: BACK side (B.Cu), elevated on raised female headers; 40 THT pads
    # clear every LED pad (checked by scripts/check_placement-equivalent rules).
    "U1": (71.74, 54.00, 0),
    # IS31FL3731 inside the lower heart interior, CA fan-out to the right.
    "U2": (71.74, 69.50, 0),
    # SDB pull-down / INT pull-up / R_EXT: THT axial left of U2, pin 1 on the right.
    "R1": (63.60, 64.50, 180),
    "R2": (63.60, 67.90, 180),
    "R3": (65.20, 72.50, 180),
    # VCC bulk tantalum + 0805 HF decoupling below U2; C_FILT cap right of U2.
    "C3": (71.74, 78.50, 0),      # EIA-6032 horizontal: pad1(+BAT) left, pad2(GND) right
    "C4": (63.80, 78.50, 0),      # 0805: pad1 62.85 (+BAT), pad2 64.75 (GND)
    "C5": (79.50, 74.00, 0),      # 0805: pad1 78.55 (C_FILT), pad2 80.45 (GND)
    # I2C pull-ups in the middle band right of the Blue Pill hole rows.
    "R4": (78.50, 55.80, 0),      # SDA pull-up to +3V3 (THT axial 1/4W)
    "R5": (78.50, 59.20, 0),      # SCL pull-up to +3V3 (THT axial 1/4W)
    # Connectors / power input in the ring corridors.
    "BT1": (35.00, 56.50, 0),     # BACK side, pad1 +BAT right, pad2 GND left
    "J1": (104.10, 56.00, 0),     # debug UART header, right corridor
    "U3": (38.00, 35.00, 0),      # MCP1700 TO-92 in the upper-left lobe
    "C1": (44.50, 34.50, 0),      # 0805: U3 input (+BAT / GND)
    "C2": (45.50, 39.00, 0),      # 1206: U3 output (+3V3 / GND)
    # Mode button + debounce in the middle band left of the Blue Pill holes.
    "SW2": (58.00, 53.80, 0),
    "C6": (70.00, 58.50, 0),      # 0805: pad1 69.05 (BTN), pad2 70.95 (GND)
}
# refs placed on the bottom side (flipped after loading)
PLACEMENT_SIDE = {"U1": "B", "BT1": "B"}
# Blue Pill on the back is elevated on female headers: its body may overlap LED
# footprints on the bottom side (LED solder joints are only ~2 mm high), but its
# own 40 THT pads must clear all copper and the board edge.
ELEVATED_ON_BACK = {"U1"}
for _i in range(1, 53):
    _d = f"D{_i}"
    _cx, _cy = LED_POS[_d]
    # LED_D3.0mm: pad1 (K) at origin (0,0), pad2 (A) at (2.54,0);
    # body centre is at (1.27, 0), same left-K/right-A orientation as Wokwi.
    PLACEMENT[_d] = (round(_cx - 1.27, 4), _cy, 0)

# PCB courtyard (used by placement check) relative to footprint origin
COURTYARD = {
    FP_LED: (-0.93, -1.60, 3.47, 1.60),   # compact LED_D3.0mm courtyard in heart_lamp.pretty
    FP_U2: (-4.72, -5.38, 4.72, 5.38),
    FP_U3: (-1.49, -2.75, 4.03, 2.04),
    FP_R: (-1.07, -1.52, 8.70, 1.52),
    FP_C0805: (-1.73, -1.00, 1.73, 1.00),
    FP_C1206: (-2.33, -1.18, 2.33, 1.18),
    FP_C3: (-3.79, -1.88, 3.79, 1.88),
    FP_SW: (-1.52, -1.52, 8.03, 6.03),
    FP_BT: (-2.42, -4.22, 6.24, 4.13),
    FP_J1: (-1.79, -1.79, 1.79, 9.41),
    FP_U1: (-25.2, -8.72, 25.2, 8.72),    # two header-row strips (elevated on back)
}

# ---------------------------------------------------------------------------
# Board outline: outward offset of the outer LED ring polygon (D1..D32)
# ---------------------------------------------------------------------------
OUTER_RING = [f"D{i}" for i in range(1, 33)]
OUTLINE_OFFSET_MM = 4.0


def _signed_area(poly):
    s = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % len(poly)]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def heart_outline_points(offset=OUTLINE_OFFSET_MM):
    """Offset the outer LED centre polygon outward, returning closed outline."""
    pts = [LED_POS[n] for n in OUTER_RING]
    # centroid of heart
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    n = len(pts)
    normals = []
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        dx, dy = x2 - x1, y2 - y1
        ln = math.hypot(dx, dy)
        nx, ny = -dy / ln, dx / ln   # perpendicular
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        if nx * (mx - cx) + ny * (my - cy) < 0:
            nx, ny = -nx, -ny
        normals.append((nx, ny))
    out = []
    for i in range(n):
        n1 = normals[(i - 1) % n]
        n2 = normals[i]
        bx, by = n1[0] + n2[0], n1[1] + n2[1]
        bl = math.hypot(bx, by)
        mx, my = bx / bl, by / bl
        cos_half = mx * n1[0] + my * n1[1]
        cos_half = max(cos_half, 0.35)
        d = offset / cos_half
        out.append((round(pts[i][0] + mx * d, 4), round(pts[i][1] + my * d, 4)))
    return out


if __name__ == "__main__":
    # sanity checks / diagnostics
    for n in range(1, 53):
        d = f"D{n}"
        k, a = LED_KA[d]
        assert k != a
    assert all(len(v) > 0 for v in NET_PINS.values())
    print("LEDs:", len(LED_POS), "pads in nets:", sum(len(v) for v in NET_PINS.values()))
    print("LED bbox mm:", min(x for x, _ in LED_POS.values()), max(x for x, _ in LED_POS.values()),
          min(y for _, y in LED_POS.values()), max(y for _, y in LED_POS.values()))
    outline = heart_outline_points()
    print("outline bbox:", min(x for x, _ in outline), max(x for x, _ in outline),
          min(y for _, y in outline), max(y for _, y in outline))

# ---------------------------------------------------------------------------
# Schematic/PCB linkage helpers
# ---------------------------------------------------------------------------
import uuid as _uuid
SCHEMATIC_NS = _uuid.UUID('3c1a6f5e-2a77-4a0e-9a39-9b1a3b3f6a11')


def symbol_uuid(ref):
    return str(_uuid.uuid5(SCHEMATIC_NS, 'sym/' + ref))


def pcb_net_name(net):
    """Net name as exported by eeschema: power nets keep their name, local
    labels get a leading '/' (root sheet)."""
    return net if net in ('+BAT', '+3V3', 'GND') else '/' + net
