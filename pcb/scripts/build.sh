#!/usr/bin/env bash
# Rebuild the KiCad schematic / PCB / fab outputs from the Python generators.
# Requires KiCad 10.app installed at /Applications/KiCad (override with KICAD_APP).
set -euo pipefail
cd "$(dirname "$0")/.."
KICAD_APP="${KICAD_APP:-/Applications/KiCad/KiCad.app}"
KC="$KICAD_APP/Contents/MacOS/kicad-cli"
KPY="$KICAD_APP/Contents/Frameworks/Python.framework/Versions/3.9/bin/python3.9"
PY="${PY:-python3}"

mkdir -p outputs/gerbers
echo "== [1/6] footprints / project / schematic"
"$PY" scripts/gen_footprints.py
"$PY" scripts/gen_project.py
"$PY" scripts/gen_schematic.py
echo "== [2/6] pad dump (pcbnew)"
"$KPY" scripts/dump_pads.py
echo "== [3/6] routing (grid router)"
"$PY" scripts/router.py
echo "== [4/6] board build + zone fill (pcbnew)"
"$KPY" scripts/gen_board.py
echo "== [5/6] ERC / DRC"
"$KC" sch erc --format json --severity-all -o outputs/erc_report.json heart_lamp.kicad_sch
"$KC" pcb drc --format json --schematic-parity --severity-all --exit-code-violations -o outputs/drc_report.json heart_lamp.kicad_pcb
echo "== [6/6] fabrication / documentation exports"
rm -rf outputs/gerbers && mkdir -p outputs/gerbers
"$KC" pcb export gerbers -o outputs/gerbers --layers "F.Cu,B.Cu,F.Mask,B.Mask,F.SilkS,B.SilkS,F.Paste,Edge.Cuts" heart_lamp.kicad_pcb
"$KC" pcb export drill -o outputs/gerbers/ --format excellon --excellon-units mm --excellon-zeros-format decimal --excellon-separate-th --generate-report --report-path outputs/gerbers/drill_report.txt heart_lamp.kicad_pcb
"$KC" pcb export pos -o outputs/heart_lamp_pos.csv --format csv --units mm --side both heart_lamp.kicad_pcb
"$KC" pcb export pdf -o outputs/heart_lamp_pcb.pdf --layers "F.Cu,B.Cu,Edge.Cuts,F.SilkS,B.SilkS" heart_lamp.kicad_pcb
"$KC" pcb export svg --layers "F.Cu,Edge.Cuts,F.Silkscreen" -o outputs/pcb_top.svg --mode-single --page-size-mode 2 --exclude-drawing-sheet --subtract-soldermask heart_lamp.kicad_pcb
"$KC" pcb export svg --layers "B.Cu,Edge.Cuts,B.Silkscreen" -o outputs/pcb_bottom.svg --mode-single --page-size-mode 2 --exclude-drawing-sheet --mirror heart_lamp.kicad_pcb
"$KC" sch export netlist --format kicadsexpr -o outputs/heart_lamp.net heart_lamp.kicad_sch
"$KC" sch export bom -o outputs/heart_lamp_bom.csv --fields "Reference,Value,Footprint,MPN,Description,QUANTITY" --labels "Refs,Value,Footprint,MPN,Description,Qty" --group-by "Value,Footprint,MPN,Description" --sort-field Reference heart_lamp.kicad_sch
"$KC" sch export pdf -o outputs/heart_lamp_schematic.pdf heart_lamp.kicad_sch
rm -rf outputs/schematic_svg && mkdir -p outputs/schematic_svg
"$KC" sch export svg -o outputs/schematic_svg heart_lamp.kicad_sch
cp outputs/schematic_svg/heart_lamp.svg outputs/heart_lamp_schematic.svg
rm -rf outputs/schematic_svg
"$PY" - <<'PYEOF'
import zipfile, glob, os
with zipfile.ZipFile('outputs/heart_lamp_gerbers.zip', 'w', zipfile.ZIP_DEFLATED) as z:
    for f in sorted(glob.glob('outputs/gerbers/*')):
        z.write(f, os.path.basename(f))
PYEOF
"$KPY" scripts/verify_board.py > outputs/verification.txt 2>/dev/null
echo "== done: $(tail -n 3 outputs/verification.txt | tr '\n' ' ')"
