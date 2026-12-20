#!/usr/bin/env python3
"""Write heart_lamp.kicad_pro with the board's design rules / netclass."""
import os, sys, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C

pro = {
  "board": {
    "3dviewports": [],
    "design_settings": {
      "defaults": {},
      "diff_pair_dimensions": [],
      "drc_exclusions": [],
      # Intentional: the elevated Blue Pill's back silk outline and four LED
      # silk arcs cross THT pads of the other side where the module sits over
      # the LED matrix. Fabs clip silkscreen at exposed pads, so this is benign.
      "rule_severities": {
        "silk_over_copper": "ignore"
      },
      "rules": {
        "allow_blind_buried_vias": False,
        "allow_microvias": False,
        "max_error": 0.005,
        "min_clearance": 0.2,
        "min_connection": 0.0,
        "min_copper_edge_clearance": 0.5,
        "min_groove_width": 0.0,
        "min_hole_clearance": 0.25,
        "min_hole_to_hole": 0.25,
        "min_microvia_diameter": 0.2,
        "min_microvia_drill": 0.1,
        "min_resolved_spokes": 2,
        "min_silk_clearance": 0.0,
        "min_text_height": 0.8,
        "min_text_thickness": 0.08,
        "min_through_hole_diameter": 0.3,
        "min_track_width": 0.2,
        "min_via_annular_width": 0.1,
        "min_via_diameter": 0.5,
        "solder_mask_to_copper_clearance": 0.0,
        "use_height_for_length_calcs": True
      },
      "track_widths": [0.0, 0.25, 0.4, 0.6],
      "via_dimensions": [{"diameter": 0.0, "drill": 0.0},
                          {"diameter": 0.6, "drill": 0.3},
                          {"diameter": 0.8, "drill": 0.4}],
      "zones_allow_external_fillets": False,
      "zones_use_no_outline": True
    },
    "ipc2581": {},
    "layer_pairs": [],
    "layer_presets": [],
    "viewports": []
  },
  "boards": [],
  "cvpcb": {},
  "erc": {},
  "libraries": {"pinned_footprint_libs": [], "pinned_symbol_libs": []},
  "meta": {"filename": "heart_lamp.kicad_pro", "version": 3},
  "net_settings": {
    "classes": [
      {
        "bus_width": 12,
        "clearance": 0.2,
        "diff_pair_gap": 0.25,
        "diff_pair_via_gap": 0.25,
        "diff_pair_width": 0.2,
        "line_style": 0,
        "microvia_diameter": 0.3,
        "microvia_drill": 0.1,
        "name": "Default",
        "pcb_color": "rgba(0, 0, 0, 0.000)",
        "priority": 2147483647,
        "schematic_color": "rgba(0, 0, 0, 0.000)",
        "track_width": 0.25,
        "via_diameter": 0.6,
        "via_drill": 0.3,
        "wire_width": 6
      }
    ],
    "meta": {"version": 4},
    "net_colors": None,
    "netclass_assignments": None,
    "netclass_patterns": []
  },
  "pcbnew": {"last_paths": {"gencad": "", "idf": "", "netlist": "", "specctra_dsn": "", "step": "", "vrml": ""},
             "page_layout_descr_file": ""},
  "schematic": {"legacy_lib_dir": "", "legacy_lib_list": []},
  "sheets": [["00000000-0000-0000-0000-00000000c0de", ""]],
  "text_variables": {}
}
out = os.path.join(C.PCB_DIR, 'heart_lamp.kicad_pro')
json.dump(pro, open(out, 'w'), indent=2)
print('wrote', out)
