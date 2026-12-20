// Run inside JLCEDA Pro via:
//   LCEDA-Pro invoke --session <id> --code-file pcb/scripts/eda/post_sync.js
// Syncs PCB component metadata/netlist from the schematic (importChanges) and
// rebuilds copper pours. Positions, tracks, vias and pour outlines are untouched.
const out = { steps: [] };
const T = async (name, fn) => {
  try { const r = await fn(); out.steps.push([name, 'ok']); return r; }
  catch (e) { out.steps.push([name, 'ERR', String((e && (e.message || e.msg)) || e)]); return undefined; }
};
await eda.dmt_Project.waitForReady(undefined, 15000);
const pcbs = await eda.dmt_Pcb.getAllPcbsInfo();
const tabP = await T('openPcb', () => eda.dmt_EditorControl.openDocument(pcbs[0].uuid));
await T('waitPcb', () => eda.dmt_EditorControl.waitForDocumentReady(tabP, 30000));
const before = await eda.pcb_PrimitiveComponent.getAll();
const pos0 = {}; for (const c of before) pos0[c.getState_Designator()] = [c.getState_Layer(), c.getState_X(), c.getState_Y(), c.getState_Rotation()];
out.importChanges = await T('importChanges', () => eda.pcb_Document.importChanges(undefined, true));
await new Promise(r => setTimeout(r, 2000));
const after = await eda.pcb_PrimitiveComponent.getAll();
out.components = after ? after.length : null;
let moved = 0;
for (const c of (after || [])) {
  const k = c.getState_Designator();
  const p = [c.getState_Layer(), c.getState_X(), c.getState_Y(), c.getState_Rotation()];
  if (!pos0[k] || JSON.stringify(pos0[k]) !== JSON.stringify(p)) moved++;
}
out.movedOrMissing = moved;
await T('rebuildPour', () => eda.pcb_PrimitivePour.rebuildAllCopperRegions());
await new Promise(r => setTimeout(r, 1500));
out.poured = await T('poured', async () => {
  const a = await eda.pcb_PrimitivePoured.getAll();
  return (a || []).map(p => ({ fills: p.getState_PourFills ? (p.getState_PourFills() || []).length : null }));
});
out.drc = await T('drc', async () => {
  const r = await eda.pcb_Drc.checkDetailed({ includeGroups: true });
  const j = JSON.parse(JSON.stringify(r));
  return { state: j.state, totalCount: j.totalCount };
});
return out;
