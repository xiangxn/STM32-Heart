// Run inside JLCEDA Pro via:
//   LCEDA-Pro invoke --session <id> --timeout 180000 --code-file pcb/scripts/eda/verify_eda.js
// Returns a compact verification summary: PCB primitive counts, DRC state,
// schematic DRC and schematic-vs-PCB netlist differences.
const out = { steps: [] };
const T = async (name, fn) => {
  try { const r = await fn(); out.steps.push([name, 'ok']); return r; }
  catch (e) { out.steps.push([name, 'ERR', String((e && (e.message || e.msg)) || e)]); return undefined; }
};
await eda.dmt_Project.waitForReady(undefined, 15000);

// ---- PCB ----
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const tabP = await T('openPcb', () => eda.dmt_EditorControl.openDocument(pcbs[0].uuid));
await T('waitPcb', () => eda.dmt_EditorControl.waitForDocumentReady(tabP, 30000));
const comps = await eda.pcb_PrimitiveComponent.getAll();
out.pcb = {
  components: comps ? comps.length : null,
  designators: (comps || []).map(c => c.getState_Designator()).sort(),
  layers: { top: (comps || []).filter(c => c.getState_Layer() === 1).length, bottom: (comps || []).filter(c => c.getState_Layer() === 2).length },
  tracks: (await eda.pcb_PrimitiveLine.getAll()).length,
  vias: (await eda.pcb_PrimitiveVia.getAll()).length,
  pours: (await eda.pcb_PrimitivePour.getAll()).length,
  pouredFills: await T('poured', async () => {
    const a = await eda.pcb_PrimitivePoured.getAll();
    return (a || []).map(p => (p.getState_PourFills ? (p.getState_PourFills() || []).length : null));
  }),
  texts: (await eda.pcb_PrimitiveString.getAll()).length,
  nets: await T('nets', () => eda.pcb_Net.getAllNetsName()),
};
out.drc = await T('drc', async () => {
  const r = await eda.pcb_Drc.checkDetailed({ includeGroups: true });
  const j = JSON.parse(JSON.stringify(r));
  return { state: j.state, totalCount: j.totalCount,
    violations: (j.violations || []).map(v => ({ rule: v.ruleName, type: v.errorType })) };
});
out.pcbNet = await T('pcbNet', () => eda.pcb_Net.getNetlist());

// ---- schematic ----
const schs = await eda.dmt_Schematic.getAllSchematicsInfo();
const page = schs[0].page[0];
const tabS = await T('openSch', () => eda.dmt_EditorControl.openDocument(page.uuid));
await T('waitSch', () => eda.dmt_EditorControl.waitForDocumentReady(tabS, 30000));
out.schDrc = await T('schDrc', () => eda.sch_Drc.check());
out.schNet = await T('schNet', () => eda.sch_Netlist.getNetlist());

// ---- netlist comparison (pin nets per designator) ----
if (out.pcbNet && out.schNet) {
  const sj = JSON.parse(String(out.schNet).trim());
  const pj = JSON.parse(String(out.pcbNet).trim());
  const byDes = (compsObj) => { const m = {}; for (const c of Object.values(compsObj || {})) m[c.props.Designator] = c; return m; };
  const S = byDes(sj.components), P = byDes(pj.components);
  let pinDiffs = 0, propDiffs = {};
  for (const des of Object.keys(S)) {
    const s = S[des], p = P[des];
    if (!p) { pinDiffs++; continue; }
    const sp = {}, pp = {};
    for (const [k, v] of Object.entries(s.pinInfoMap || {})) sp[k] = v.net;
    for (const [k, v] of Object.entries(p.pinInfoMap || {})) pp[k] = v.net;
    if (JSON.stringify(sp) !== JSON.stringify(pp)) pinDiffs++;
    for (const k of new Set([...Object.keys(s.props || {}), ...Object.keys(p.props || {})])) {
      if ((s.props || {})[k] !== (p.props || {})[k]) propDiffs[k] = (propDiffs[k] || 0) + 1;
    }
  }
  out.netlistCompare = {
    schComponents: Object.keys(S).length, pcbComponents: Object.keys(P).length,
    pinNetDiffs: pinDiffs, propDiffCounts: propDiffs,
  };
}
delete out.schNet; delete out.pcbNet;
return out;
