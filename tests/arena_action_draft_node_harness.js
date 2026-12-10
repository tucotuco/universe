'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const page = fs.readFileSync(process.argv[2], 'utf8');
function between(start, end) {
  const a = page.indexOf(start), b = page.indexOf(end, a);
  if (a < 0 || b < 0) throw Error(`missing shipped script range ${start} … ${end}`);
  return page.slice(a, b);
}
class Element {
  constructor(tag = 'div') { this.tagName = tag.toUpperCase(); this.children = []; this.listeners = {}; this.attrs = {}; this.dataset = {}; this.parentNode = null; this.textContent = ''; this.style = {}; this._value = ''; this.disabled = false; this.hidden = false; this.open = false; this.className=''; this.classList={add:value=>{this.className=[this.className,value].filter(Boolean).join(' ')}}; }
  get value() { if (this.tagName === 'SELECT') return this.children.some(child => String(child.value) === this._value) ? this._value : ''; return this._value; }
  set value(value) { const next = String(value); this._value = this.tagName === 'SELECT' && !this.children.some(child => String(child.value) === next) ? '' : next; }
  get lastChild() { return this.children.length ? this.children[this.children.length - 1] : null; }
  appendChild(child) { if (child.parentNode) { const index = child.parentNode.children.indexOf(child); if (index < 0) throw Error('node parent does not contain child'); child.parentNode.children.splice(index, 1); } this.children.push(child); child.parentNode = this; if (this.tagName === 'SELECT' && this._value === '' && this.children.length === 1) this._value = String(child.value); return child; }
  append(...children) { for (const child of children) this.appendChild(child); }
  insertBefore(child, reference) { if (reference !== null && reference.parentNode !== this) throw Error("Failed to execute 'insertBefore' on 'Node': reference is not a child"); if (child.parentNode) { const old = child.parentNode.children.indexOf(child); if (old < 0) throw Error('node parent does not contain child'); child.parentNode.children.splice(old, 1); child.parentNode = null; } const index = reference === null ? this.children.length : this.children.indexOf(reference); this.children.splice(index, 0, child); child.parentNode = this; return child; }
  replaceChildren(...children) { for (const child of this.children) child.parentNode = null; this.children = []; if (this.tagName === 'SELECT') this._value = ''; for (const child of children) this.appendChild(child); }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  getAttribute(name) { return this.attrs[name]; }
  addEventListener(type, fn) { const prior = this.listeners[type]; this.listeners[type] = prior ? (...args) => { prior(...args); return fn(...args); } : fn; }
  fire(type, event = {}) { return this.listeners[type]?.({ target: this, ...event }); }
  querySelectorAll(selector) { const found = []; const visit = node => { for (const child of node.children) { if (selector[0] === '#' && child.id === selector.slice(1)) found.push(child); visit(child); } }; visit(this); return found; }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  remove() { if (this.parentNode) { const i = this.parentNode.children.indexOf(this); if (i >= 0) this.parentNode.children.splice(i, 1); this.parentNode = null; } }
  showModal() { this.open = true; }
  focus() {}
  close() { this.open = false; this.listeners.close?.({ target: this }); }
}
const elements = new Map();
const body = new Element('div');
const document = { body, createElement: tag => new Element(tag), getElementById(id) { if (id === 'dialogBody') return body; if (!elements.has(id)) { const element = new Element(); element.id = id; elements.set(id, element); } return elements.get(id); } };
let fetchMode = 'ok', fetchCalls = 0, pendingFetchResolve = null, lastFetchPath = null, lastFetchBody = null;
const sandbox = {
  document, window: { addEventListener() {}, prompt() { return null; } },
  sessionStorage: { getItem() { return null; }, setItem() {} },
  console, Promise, Set, Map, Object, JSON, Error, String, Number, Array, Math,
  traceUI() { return 7; }, clearMapBeingHover() {}, show() {}, refresh: async () => {}, mutationQueue: Promise.resolve(),
  currentView: null,
  refreshGroundProfiles: async () => ({ profiles: [], selected_profile_id: 'none' }),
  fetch(path, options) {
    fetchCalls++; lastFetchPath = path; lastFetchBody = options?.body ? JSON.parse(options.body) : null;
    if (fetchMode === 'pending') return new Promise(resolve => { pendingFetchResolve = () => resolve({ ok: true, json: async () => ({ time_seconds: 0, state: 'active' }) }); });
    return Promise.resolve(fetchMode === 'fail'
      ? { ok: false, json: async () => ({ error: 'native refusal fixture' }) }
      : { ok: true, json: async () => ({ time_seconds: 0, state: 'active' }) });
  }
};
sandbox.$ = id => document.getElementById(id);
const context = vm.createContext(sandbox);
vm.runInContext(between('async function nativeReq(path,body,sequence=null){', 'function draw(s){'), context);
vm.runInContext(between('let popupKind=null,popupTrigger=null;', 'function show(s){'), context);
vm.runInContext(between('function serializeMutation(operation){', 'function renderDisarmLanding(s){'), context);
const observationSection = page.indexOf('id="observationHistorySection"');
const objectiveRealitySection = page.indexOf('id="diagnosticDetails"');
check(observationSection >= 0 && objectiveRealitySection > observationSection,
  'Objective Reality diagnostic section must follow player Observation History');
check(page.includes('id="saveCalculationLedger"')
  && page.includes('href="/api/generated/calculation-ledger"')
  && page.includes('download="universe-arena-calculation-ledger.txt"'),
  'separate Calculation Ledger download control is missing');
vm.runInContext(between('function formatWholeSeconds(value){', 'const INJURY_BAR_CATEGORIES='), context);
vm.runInContext(between('function historyEntryText(e){', 'function renderObservationHistory'), context);
check(vm.runInContext("historyEntryText({kind:'action_outcome',time_seconds:1.6,actor:'A',action:'Swing',outcome:'miss'})", context)
  .startsWith('t=2 s'), 'shipped Observation History must display whole-second timestamps');
check(vm.runInContext("historyEntryText({kind:'observation',time_seconds:1.6,name:'B',changes:['movement'],observed_motion_interval:[1.6,2.4,0,0,0],currently_observable:true})", context)
  .includes('moving during 2–2 s'), 'shipped movement evidence must display whole-second interval endpoints');
vm.runInContext('globalThis.__shippedRenderPopup = renderPopup', context);
vm.runInContext('renderPopup = () => {}', context);
async function tick() { await new Promise(resolve => setImmediate(resolve)); }
function check(value, message) { if (!value) throw Error(message); }
(async () => {
  const view = { character: { identity: { display_name: 'Player' } }, player: { name: 'Player' } };

  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view)', context);
  sandbox.__view = view;

  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view)', context);
  vm.runInContext(`activePopupActionDraft.targets = { first: 'opening-target' }; activePopupActionDraft.parameters = { rate: 'walk' }; activePopupActionDraft.opening = { requests: [], targets: { first: 'opening-target' }, parameters: { rate: 'walk' }, designation: null };`, context);

  vm.runInContext("req('/api/generated/delay',{})", context);
  check(fetchCalls === 0, 'draft selection made a native request');
  vm.runInContext(`activePopupActionDraft.targets.first = 'changed-target'; activePopupActionDraft.parameters.rate = 'run';`, context);
  vm.runInContext('undoActionDraft()', context);
  check(vm.runInContext(`activePopupActionDraft.requests.length === 0 && activePopupActionDraft.targets.first === 'opening-target' && activePopupActionDraft.parameters.rate === 'walk'`, context), 'Undo did not restore the opening draft');


  vm.runInContext("req('/api/generated/delay',{})", context);
  elements.get('entityDialog').open = true;
  elements.get('dialogCommit').listeners.click();
  await tick();
  check(fetchCalls === 1, 'only Commit may submit the staged Action');
  await tick();
  check(vm.runInContext('activePopupActionDraft === null', context) && elements.get('entityDialog').open === false, 'successful Commit must close and clear the draft');


  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view)', context);

  vm.runInContext("req('/api/generated/delay',{})", context);
  fetchMode = 'fail';
  elements.get('entityDialog').open = true;

  await elements.get('dialogCommit').listeners.click();
  check(vm.runInContext('activePopupActionDraft.requests.length === 1', context) && elements.get('entityDialog').open, 'failed Commit must retain the open draft');
  fetchMode = 'ok';

  vm.runInContext("req('/api/generated/delay',{})", context);
  elements.get('dialogDiscard').listeners.click();
  check(vm.runInContext('activePopupActionDraft === null', context) && fetchCalls === 2, 'noncommitting closure submitted or retained a draft');


  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view)', context);

  vm.runInContext("req('/api/generated/delay',{})", context);
  fetchMode = 'pending';
  elements.get('entityDialog').open = true;

  const first = elements.get('dialogCommit').listeners.click();
  const second = elements.get('dialogCommit').listeners.click();
  await tick();
  check(fetchCalls === 3 && vm.runInContext('activePopupActionDraft.committing', context), 'duplicate Commit was not suppressed while pending');
  pendingFetchResolve();

  await Promise.all([first, second]);
  check(vm.runInContext('activePopupActionDraft === null', context), 'pending Commit did not close after native success');
  fetchMode = 'ok';

  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view); req("/api/generated/delay",{})', context);
  elements.get('entityDialog').open = true;
  elements.get('entityDialog').listeners.cancel({ target: elements.get('entityDialog') });
  elements.get('entityDialog').close();
  check(vm.runInContext('activePopupActionDraft === null', context) && fetchCalls === 3, 'Escape closure retained or submitted the draft');

  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view); req("/api/generated/delay",{})', context);
  elements.get('entityDialog').open = true;
  elements.get('entityDialog').listeners.click({ target: elements.get('entityDialog') });
  check(vm.runInContext('activePopupActionDraft === null', context) && fetchCalls === 3, 'backdrop closure retained or submitted the draft');

  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view); req("/api/generated/delay",{}); popupKind = \"entity\"; ensurePopupActionDraft({ selected_entity: { handle: \"object-1\" } })', context);
  check(vm.runInContext('activePopupActionDraft.requests.length === 0 && activePopupActionDraft.context === \"entity:object-1\"', context) && fetchCalls === 3, 'popup replacement carried the previous draft into an Object popup');
  elements.get('entityDialog').open = true;

  await elements.get('dialogCommit').listeners.click();
  check(vm.runInContext('activePopupActionDraft === null', context) && fetchCalls === 3, 'empty Commit invented an Action or Delay');
  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view); req("/api/generated/delay",{})', context);
  elements.get('entityDialog').open = true;

  await elements.get('dialogSet').listeners.click();
  check(fetchCalls === 4 && elements.get('entityDialog').open === true, 'Set did not use the native request and keep the dialog open');
  check(vm.runInContext('activePopupActionDraft.requests.length === 0 && activePopupActionDraft.opening.requests.length === 0', context), 'successful Set did not establish the post-commit Undo baseline');
  vm.runInContext('req("/api/generated/delay",{})', context);
  fetchMode = 'fail';

  await elements.get('dialogSet').listeners.click();
  check(fetchCalls === 5 && elements.get('entityDialog').open === true && vm.runInContext('activePopupActionDraft.requests.length === 1', context), 'failed Set did not preserve the draft and open dialog');
  fetchMode = 'ok';

  vm.runInContext('undoActionDraft()', context);
  sandbox.currentView = { action_catalog: { replacement_available: true }, time_seconds: 0 };
  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view); req("/api/generated/melee-strike",{handle:"target-1",motion:"swing",weapon_handle:"dagger-1"})', context);
  elements.get('entityDialog').open = true;
  await elements.get('dialogSet').listeners.click();
  check(lastFetchPath === '/api/generated/action-program' && lastFetchBody.replace_pending === true && lastFetchBody.components[0].kind === 'melee', 'ordinary Swing Set did not use implicit atomic replacement');
  check(elements.get('entityDialog').open === true && sandbox.currentView.time_seconds === 0, 'successful Set closed the popup or advanced time');
  const result = { draftNoSend: true, undo: true, commitSuccess: true, refusalRetainsDraft: true, discardNoSend: true, escapeDiscards: true, backdropDiscards: true, replacementDiscards: true, emptyCommitNoAction: true, setKeepOpen: true, setUndoBaseline: true, failedSetRetainsDraft: true, duplicateSuppressed: true, implicitReplacementSet: true, fetchCalls };

  const strategyLimits = { pool: 3, attack: 3, defense: 3, timing: 3, extra_damage: 3,
    attack_base_level: 1, defense_base_level: 0, base_duration_seconds: 4,
    timing_options: [{ points: 0, seconds_saved: 0 }, { points: 1, seconds_saved: 1 }, { points: 3, seconds_saved: 2 }],
    adjusted_duration_by_timing: { '0': 4, '1': 3, '3': 2 } };
  const makeCatalog = handle => ({ entries: [{ action_id: 'swing-at-being', name: 'swing at being',
    display_name: 'Swing at Being', status: 'available', motion: 'swing',
    target: { handle, name: 'Target', type: 'Being' },
    weapon_options: [{ handle: 'dagger-1', name: 'Dagger', strategy_limits: strategyLimits }] }] });
  sandbox.__catalog = makeCatalog('target-1');
  vm.runInContext('activePopupActionDraft = null; popupKind = "character"; ensurePopupActionDraft(globalThis.__view); globalThis.__body = $("dialogBody"); globalThis.__body.replaceChildren(); renderActionProgramComposer(globalThis.__catalog, globalThis.__body)', context);
  function walk(node, predicate) { if (!node) return null; if (predicate(node)) return node; for (const child of (node.children || [])) { const match = walk(child, predicate); if (match) return match; } return null; }
  const componentButton = walk(body, node => node.tagName === 'BUTTON' && node.textContent === 'Add component');
  check(!!componentButton, 'strategy component selector was not shipped');
  componentButton.fire('click');
  let timing = walk(body, node => node.tagName === 'SELECT' && node.attrs['aria-label']?.includes('Timing (4s) allocation'));
  let attack = walk(body, node => node.tagName === 'SELECT' && node.attrs['aria-label']?.includes('Attack allocation'));
  check(!!timing, 'strategy timing selector was not rendered from native metadata');
  check(timing.children.map(option => option.textContent).join('|') === 'No reduction (0 points)|−1s (1 point)|−2s (3 points)',
    'timing choices did not use the native nonlinear cost/duration metadata: '
      + JSON.stringify(timing.children.map(option => option.textContent)));
  timing.value = '1'; timing.fire('change');
  check(attack.children.map(option => option.value).join(',') === '0,1,2',
    'attack choices did not reserve points already allocated to Timing');
  attack.value = '2'; attack.fire('change');
  const defense = walk(body, node => node.tagName === 'SELECT' && node.attrs['aria-label']?.includes('Defense allocation'));
  check(defense.children.map(option => option.value).join(',') === '0',
    'exact pool exhaustion left points available to another Strategy category');
  attack.value = '0'; attack.fire('change');
  check(timing.children.some(option => option.value === '3'),
    'releasing Strategy points did not restore the native nonlinear Timing choice');
  body.replaceChildren();
  vm.runInContext('renderActionProgramComposer(globalThis.__catalog, globalThis.__body)', context);
  timing = walk(body, node => node.tagName === 'SELECT' && node.attrs['aria-label']?.includes('Timing (4s) allocation'));
  attack = walk(body, node => node.tagName === 'SELECT' && node.attrs['aria-label']?.includes('Attack allocation'));
  check(timing?.value === '1' && attack?.value === '0', 'valid Strategy allocations did not survive rerender');
  sandbox.__catalog = makeCatalog('target-2'); body.replaceChildren();
  vm.runInContext('renderActionProgramComposer(globalThis.__catalog, globalThis.__body)', context);
  check(body.children.some(node => node.className === 'action-program-composer'
    && walk(node, child => child.textContent?.includes('Saved Action context is no longer eligible'))),
    'changed target context was silently substituted');
  const beforeInvalidAdd = fetchCalls;
  const addProgram = walk(body, node => node.tagName === 'BUTTON' && node.textContent === 'Add program to draft');
  addProgram.fire('click');
  check(fetchCalls === beforeInvalidAdd && elements.get('error').textContent.includes('no longer eligible'),
    'stale component context reached native draft submission');
  // The actual Action-row editor must distinguish its loaded committed baseline
  // from a later explicit all-zero replacement allocation.
  sandbox.__view = { character: { identity: { display_name: 'Tobe' } }, player: { name: 'Tobe' }, action_programs: [{ status: 'executing', components: [{
    canonical_action_id: 'swing-at-being', target_handle: 'target-1',
    instrument_handle: 'dagger-1', resources: { attack: 1, defense: 0, timing: 1, extra_damage: 0 }
  }] }] };
  vm.runInContext('currentView = globalThis.__view; activePopupActionDraft = null; popupKind = "character"; ensurePopupActionDraft(globalThis.__view)', context);
  sandbox.strategyRow = new Element('div');
  sandbox.strategyWeapon = { handle: 'dagger-1', strategy_limits: { ...strategyLimits, pool: 2,
    attack: 2, defense: 2, timing: 1, extra_damage: 1,
    timing_options: [{ points: 0, seconds_saved: 0 }, { points: 1, seconds_saved: 1 }],
    adjusted_duration_by_timing: { '0': 4, '1': 3 } } };
  vm.runInContext('globalThis.zeroReplacementEditor=createCombatStrategyEditor(globalThis.strategyRow,()=>globalThis.strategyWeapon,"swing-at-being",()=>"target-1")', context);
  check(vm.runInContext('globalThis.zeroReplacementEditor.values().attack===1 && globalThis.zeroReplacementEditor.values().timing===1', context),
    'committed Strategy values were not loaded from native state');
  vm.runInContext('activeDraftActionName="Swing"; activeDraftActionId="swing-at-being"; req("/api/generated/melee-strike",{handle:"target-1",motion:"swing",weapon_handle:"dagger-1",strategy:{attack:1,timing:1}})', context);
  vm.runInContext('globalThis.zeroReplacementEditor.sync()', context);
  sandbox.strategyRow.children.filter(node=>node.className==='combat-strategy-allocation')
    .flatMap(node=>node.children).filter(node=>node.tagName==='SELECT');
  const zeroControls = sandbox.strategyRow.children[0].children.filter(node=>node.tagName==='LABEL').map(label=>label.children[1]);
  check(zeroControls[2].children.map(option=>option.textContent).join('|')
    === 'No reduction (0 points)|−1s (1 point)',
    'individual Action Timing selector did not show seconds saved and point cost');
  check(zeroControls[0].children.map(option=>option.value).join(',')==='0,1'
    && zeroControls[3].children.map(option=>option.value).join(',')==='0',
    'individual Action Strategy selectors did not share the native two-point budget');
  zeroControls[0].value='0';zeroControls[0].fire('change');
  check(zeroControls[3].children.map(option=>option.value).join(',')==='0,1',
    'released Action allocation did not immediately make Extra damage points available');
  zeroControls[0].value='1';zeroControls[0].fire('change');
  for (const select of zeroControls) { select.value='0'; select.fire('change'); }
  const stagedReplacement = vm.runInContext('activePopupActionDraft.requests.at(-1).body.strategy', context);
  check(zeroControls.every(select=>select.value==='0')
    && Object.values(stagedReplacement).every(value=>value===0),
    'explicit all-zero replacement restored the prior committed allocation');
  result.zeroStrategyReplacement = true;
  result.zeroStrategyReplacement = true;
  result.strategyRerenderRetention = true;
  result.sharedStrategyBudget = true;
  result.changedContextFailClosed = true;
  result.fetchCalls = fetchCalls;

  if (process.argv[3] && process.argv[4]) {
    const suffixStart = page.indexOf('function beingActivitySuffix(activity){');
    const suffixEnd = page.indexOf('function beingActivityText(entity){', suffixStart);
    vm.runInContext(page.slice(suffixStart, suffixEnd), context);
    vm.runInContext('renderPopup = globalThis.__shippedRenderPopup', context);
    const base = process.argv[3], archive = fs.readFileSync(process.argv[4]);
    const actualRequests = [];
    sandbox.fetch = async (path, options = {}) => {
      const response = await fetch(new URL(path, base), options);
      const record = { path: new URL(path, base).pathname, method: options.method || 'GET' };
      if (record.path === '/api/generated/action-program') {
        record.body = options.body ? JSON.parse(options.body) : null;
        const copy = response.clone();
        record.status = response.status;
        record.response = await copy.json();
      }
      actualRequests.push(record);
      return response;
    };
    const loadedResponse = await sandbox.fetch('/api/generated/load', { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: archive });
    const loaded = await loadedResponse.json();
    check(loadedResponse.ok && loaded.time_seconds === 0 && loaded.action_catalog.entries.length === 65, 'live scenario load did not produce an active time-zero 65-Action view');
    sandbox.show = state => { sandbox.currentView = state; sandbox.__view = state; };
    sandbox.currentView = loaded; sandbox.__view = loaded;
    const target = loaded.entities.find(row => row.category === 'being' && row.handle !== loaded.player.handle);
    check(!!target && target.currently_observable === true, 'scenario 00 did not expose its perceived opponent');
    sandbox.liveTarget = target;
    sandbox.currentView = loaded; sandbox.__view = loaded;
    vm.runInContext('activePopupActionDraft = null; popupKind = "character"; ensurePopupActionDraft(globalThis.__view); activeDraftActionName = "Swing"; activeDraftActionId = "swing-at-being"; req("/api/generated/melee-strike", {handle: null, motion: "swing"})', context);
    elements.get('entityDialog').open = true;
    const requestsBeforeIncompleteCommit = actualRequests.length;
    await elements.get('dialogCommit').listeners.click();
  check(actualRequests.length === requestsBeforeIncompleteCommit && vm.runInContext('activePopupActionDraft.requests.length === 1', context) && elements.get('entityDialog').open && elements.get('error').textContent.includes('Choose an opposing Being'), 'incomplete Swing was submitted or its draft was not retained');
    vm.runInContext('undoActionDraft()', context);
    const preview = await vm.runInContext('nativeReq("/api/generated/action-target-preview", {handle: globalThis.liveTarget.handle})', context);
    const swing = preview.action_catalog.entries.find(row => row.action_id === 'swing-at-being');
    const dagger = swing.weapon_options.find(row => row.type === 'Dagger');
    check(swing.status === 'available' && !!dagger, 'native target preview did not offer a lawful Dagger Swing');
    sandbox.liveWeapon = dagger;
    const approachColumn = target.cell.column;
    const approachRow = target.cell.row + 2;
    check(approachRow < loaded.map.height_cells && !loaded.entities.some(row => row.category === 'being' && row.cell.column === approachColumn && row.cell.row === approachRow), 'scenario 00 lacks a clear movement destination outside the opponent approach route');
    const destination = await vm.runInContext('nativeReq("/api/generated/destination", {column: globalThis.liveTarget.cell.column, row: globalThis.liveTarget.cell.row + 2, rate: "walk", facing_policy: "turn"})', context);
    check(destination.time_seconds === 0 && destination.movement_plan.destination_cell.column === approachColumn && destination.movement_plan.destination_cell.row === approachRow, 'lawful fixed destination was not retained at t=0');
    await vm.runInContext('nativeReq("/api/generated/delay", {})', context);
    const pendingBefore = await vm.runInContext('nativeReq("/api/generated/state")', context);
    check(pendingBefore.time_seconds === 0 && pendingBefore.action_catalog.replacement_available, 'live setup did not establish an unfinished Action for replacement');
    sandbox.currentView = pendingBefore; sandbox.__view = pendingBefore;
    const committedBeforeInvalidReplacement = JSON.stringify(pendingBefore.action_programs);
    vm.runInContext('popupKind = "character"; ensurePopupActionDraft(globalThis.__view); activeDraftActionName = "Swing"; activeDraftActionId = "swing-at-being"; req("/api/generated/melee-strike", {handle: globalThis.liveTarget.handle, motion: "swing", weapon_handle: "not-an-owned-weapon"})', context);
    elements.get('entityDialog').open = true;
    const beforeInvalidReplacement = actualRequests.length;
    await elements.get('dialogSet').listeners.click();
    const refusedReplacement = actualRequests.slice(beforeInvalidReplacement).find(row => row.path === '/api/generated/action-program');
    check(refusedReplacement?.status >= 400 && elements.get('entityDialog').open && elements.get('error').textContent.includes('Set refused'), `invalid replacement was not refused with the draft retained: status=${refusedReplacement?.status} path=${refusedReplacement?.path} open=${elements.get('entityDialog').open} error=${elements.get('error').textContent}`);
    const afterInvalidReplacement = await vm.runInContext('nativeReq("/api/generated/state")', context);
    check(afterInvalidReplacement.time_seconds === 0 && JSON.stringify(afterInvalidReplacement.action_programs) === committedBeforeInvalidReplacement && afterInvalidReplacement.action_catalog.replacement_available, 'invalid replacement changed or discarded the old committed Action');
    vm.runInContext('undoActionDraft()', context);
    vm.runInContext('popupKind = "character"; ensurePopupActionDraft(globalThis.__view)', context);
    vm.runInContext('activeDraftActionName = "Swing"; activeDraftActionId = "swing-at-being"; req("/api/generated/melee-strike", {handle: globalThis.liveTarget.handle, motion: "swing", weapon_handle: globalThis.liveWeapon.handle})', context);
    const stagedCount = actualRequests.length;
    vm.runInContext('undoActionDraft()', context);
    check(actualRequests.length === stagedCount && vm.runInContext('activePopupActionDraft.requests.length === 0', context), 'live Undo sent a request or retained the staged Swing');
    const afterUndo = await vm.runInContext('nativeReq("/api/generated/state")', context);
    check(afterUndo.time_seconds === 0 && afterUndo.action_catalog.replacement_available, 'Undo changed the old committed Action');
    vm.runInContext('activeDraftActionName = "Swing"; activeDraftActionId = "swing-at-being"; req("/api/generated/melee-strike", {handle: globalThis.liveTarget.handle, motion: "swing", weapon_handle: globalThis.liveWeapon.handle})', context);
    elements.get('entityDialog').open = true;
    const setResponseCount = actualRequests.filter(row => row.path === '/api/generated/action-program').length;
    await elements.get('dialogSet').listeners.click();
    const setRoute = actualRequests.filter(row => row.path === '/api/generated/action-program').slice(setResponseCount)[0];
    check(setRoute?.status === 200 && setRoute.body.replace_pending === true, 'shipped Set did not replace through the live native Action-program route');
    const setView = setRoute.response;
    check(setView.time_seconds === 0 && setView.movement_plan.destination_cell.column === approachColumn && setView.movement_plan.destination_cell.row === approachRow, 'Set advanced time or discarded the independent movement intention');
    check(setView.melee_action?.target_name === target.name && setView.melee_action.end_time === 4, 'Set response did not expose the committed target and native boundary');
    check(setView.player_apparent_activity.actions.some(text => text.includes('in 4s (t=4)')), 'live Set response did not refresh the exact Action title');
    let fixedRouteOutcome = null;
    for (let second = 1; second <= 4; second++) {
      try {
        const advanced = await vm.runInContext('nativeReq("/api/generated/advance", {seconds: 1})', context);
        check(advanced.time_seconds === second, 'live Advance did not commit exactly one ordinary second');
        if (second < 4) check(advanced.player_apparent_activity.actions.some(text => text.includes(`in ${4 - second}s (t=4)`)), 'live Action title did not count down from the scheduled boundary');
      } catch (error) {
        throw new Error(`scenario 00 explicit movement failed at t=${second}: ${error.message}`);
      }
    }
    const fixedRouteState = await vm.runInContext('nativeReq("/api/generated/state")', context);
    fixedRouteOutcome = fixedRouteState.melee_action?.outcome;
    check(fixedRouteState.time_seconds === 4 && fixedRouteOutcome !== 'uncertain_path' && typeof fixedRouteState.melee_action?.damage_committed === 'boolean',
      `scenario 00 explicit destination did not retain its lawful native result: ${JSON.stringify(fixedRouteState.melee_action)}`);
    sandbox.currentView = fixedRouteState;
    sandbox.__view = sandbox.currentView;
    vm.runInContext('activePopupActionDraft = null; popupKind = "character"; ensurePopupActionDraft(globalThis.__view); activeDraftActionName = "Delay"; activeDraftActionId = "delay"; req("/api/generated/delay", {})', context);
    elements.get('entityDialog').open = true;
    await elements.get('dialogCommit').listeners.click();
    const commitView = actualRequests.filter(row => row.path === '/api/generated/action-program').at(-1)?.response;
    check(commitView?.time_seconds === 4 && vm.runInContext('activePopupActionDraft === null', context), 'live Commit did not submit and close after the fixed-route Action resolved');
    const awayLoadResponse = await sandbox.fetch('/api/generated/load', { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: archive });
    const awayLoaded = await awayLoadResponse.json();
    check(awayLoadResponse.ok && awayLoaded.time_seconds === 0, 'independent explicit-movement case did not restart from scenario 00');
    const awayTarget = awayLoaded.entities.find(row => row.category === 'being' && row.handle !== awayLoaded.player.handle);
    sandbox.currentView = awayLoaded; sandbox.__view = awayLoaded; sandbox.liveTarget = awayTarget;
    const awayPreview = await vm.runInContext('nativeReq("/api/generated/action-target-preview", {handle: globalThis.liveTarget.handle})', context);
    const awaySwing = awayPreview.action_catalog.entries.find(row => row.action_id === 'swing-at-being');
    sandbox.liveWeapon = awaySwing.weapon_options.find(row => row.type === 'Dagger');
    const awayDestination = await vm.runInContext('nativeReq("/api/generated/destination", {column: globalThis.__view.player.cell.column, row: globalThis.__view.map.height_cells - 1, rate: "walk", facing_policy: "turn"})', context);
    check(awayDestination.movement_plan.destination_cell.row === awayLoaded.map.height_cells - 1, 'away destination was not selected through the native movement route');
    vm.runInContext('activePopupActionDraft = null; popupKind = "character"; ensurePopupActionDraft(globalThis.__view); activeDraftActionName = "Swing"; activeDraftActionId = "swing-at-being"; req("/api/generated/melee-strike", {handle: globalThis.liveTarget.handle, motion: "swing", weapon_handle: globalThis.liveWeapon.handle})', context);
    elements.get('entityDialog').open = true;
    await elements.get('dialogCommit').listeners.click();
    const awaySet = actualRequests.filter(row => row.path === '/api/generated/action-program').at(-1)?.response;
    check(awaySet?.time_seconds === 0 && awaySet.movement_plan.destination_cell.row === awayLoaded.map.height_cells - 1, 'explicit movement away did not coexist with committed melee');
    let awayBlockedAt = null;
    let awayRefusalState = null;
    let awayFinal = awaySet;
    const awayEvidence = [];
    for (let second = 1; second <= 4; second++) {
      try {
        const advanced = await vm.runInContext('nativeReq("/api/generated/advance", {seconds: 1})', context);
        awayFinal = advanced;
        check(advanced.time_seconds === second, 'away-case Advance did not commit one ordinary second');
        const targetNow = advanced.entities.find(row => row.handle === target.handle);
        awayEvidence.push({time: second, player_position_m: advanced.player.position_meters,
          target_position_m: targetNow?.position_meters, player_facing: advanced.player.hex_facing,
          target_facing: targetNow?.hex_facing, movement_outcome: advanced.movement_outcome,
          action_status: advanced.melee_action?.status, action_outcome: advanced.melee_action?.outcome,
          impact_distance_m: advanced.melee_action?.impact_distance_meters});
      } catch (error) {
        awayBlockedAt = second;
        awayRefusalState = await vm.runInContext('nativeReq("/api/generated/state")', context);
        check(error.message.includes('movement was not committed') && awayRefusalState.time_seconds === second - 1 && awayRefusalState.melee_action?.status === 'executing', 'away-case obstruction did not preserve native state');
        break;
      }
    }
    check(awayBlockedAt === null && awayFinal.time_seconds === 4,
      `delivered scenario 00 away route did not progress as its current archive specifies: ${awayBlockedAt}`);

    const approachLoadResponse = await sandbox.fetch('/api/generated/load', { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: archive });
    const approachLoaded = await approachLoadResponse.json();
    check(approachLoadResponse.ok && approachLoaded.time_seconds === 0, 'attack-associated approach did not restart from delivered scenario 00');
    const approachTarget = approachLoaded.entities.find(row => row.category === 'being' && row.handle !== approachLoaded.player.handle);
    sandbox.currentView = approachLoaded; sandbox.__view = approachLoaded; sandbox.liveTarget = approachTarget;
    const approachPreview = await vm.runInContext('nativeReq("/api/generated/action-target-preview", {handle: globalThis.liveTarget.handle})', context);
    const approachSwing = approachPreview.action_catalog.entries.find(row => row.action_id === 'swing-at-being');
    sandbox.liveWeapon = approachSwing.weapon_options.find(row => row.type === 'Dagger');
    vm.runInContext('activePopupActionDraft = null; popupKind = "character"; ensurePopupActionDraft(globalThis.__view); activeDraftActionName = "Swing"; activeDraftActionId = "swing-at-being"; req("/api/generated/melee-strike", {handle: globalThis.liveTarget.handle, motion: "swing", weapon_handle: globalThis.liveWeapon.handle, strategy:{attack:1,defense:0,timing:0,extra_damage:0}})', context);
    elements.get('entityDialog').open = true;
    await elements.get('dialogCommit').listeners.click();
    const approachSet = actualRequests.filter(row => row.path === '/api/generated/action-program').at(-1)?.response;
    check(approachSet?.time_seconds === 0 && approachSet.movement_plan?.destination_kind === 'target'
      && approachSet.action_programs?.[0]?.components?.[0]?.resources?.attack === 1,
      'Set did not retain target-tracked approach and nonzero Action-owned attack allocation');
    // The native target-tracked route correctly stops at the occupied-hex
    // boundary. Use the ordinary movement selector to flank into the target's
    // adjacent hex while the already committed Swing continues.
    sandbox.approachDestinationCell = {column: approachTarget.cell.column,
      row: approachTarget.cell.row + 1};
    const approachDestination = await vm.runInContext(
      'nativeReq("/api/generated/destination", {column: globalThis.approachDestinationCell.column, row: globalThis.approachDestinationCell.row, rate: "sprint", facing_policy: "turn"})', context);
    check(approachDestination.movement_plan?.destination_cell?.column === sandbox.approachDestinationCell.column
      && approachDestination.movement_plan?.destination_cell?.row === sandbox.approachDestinationCell.row,
      'scenario 00 ordinary movement did not accept the lawful flank destination');
    sandbox.currentView = approachDestination; sandbox.__view = approachDestination;
    let approachFinal = approachSet;
    for (let second = 1; second <= 4; second++) {
      if (second === 4) {
        const currentTarget = approachFinal.entities.find(row =>
          row.category === 'being' && row.handle === approachTarget.handle);
        sandbox.approachFacingCell = currentTarget?.cell && {
          column: currentTarget.cell.column - 1, row: currentTarget.cell.row};
        if (sandbox.approachFacingCell) {
          approachFinal = await vm.runInContext(
            'nativeReq("/api/generated/destination", {column: globalThis.approachFacingCell.column, row: globalThis.approachFacingCell.row, rate: "sprint", facing_policy: "turn"})', context);
          sandbox.currentView = approachFinal; sandbox.__view = approachFinal;
        }
      }
      approachFinal = await vm.runInContext('nativeReq("/api/generated/advance", {seconds: 1})', context);
      check(approachFinal.time_seconds === second, 'attack-associated approach did not commit one ordinary second');
    }
    check(approachFinal.melee_action?.status === 'completed' && approachFinal.melee_action?.outcome !== 'uncertain_path'
      && typeof approachFinal.melee_action?.damage_committed === 'boolean' && approachFinal.melee_action?.impact_distance_meters < 0.6,
      `delivered scenario 00 approach did not retain native fail-closed obstruction evidence: ${JSON.stringify({action: approachFinal.melee_action, player: approachFinal.player, beings: (approachFinal.entities||[]).filter(row=>row.category==='being'), movement_plan: approachFinal.movement_plan})}`);
    check(approachFinal.player.hex_facing !== null,
      'delivered scenario 00 did not preserve native facing state at melee resolution');
    const history = approachFinal.observation_history || approachFinal.observationHistory || [];
    const observedAtResolution = history.some(row => row.kind === 'action_outcome'
      && row.time_seconds === 4 && row.actor === approachLoaded.player.name
      && row.action === 'Swing' && row.target === approachTarget.name
      && typeof row.outcome === 'string' && row.outcome.length > 0);
    check(observedAtResolution,
      `scenario 00 target lacked observer-owned evidence at the melee resolution boundary: ${JSON.stringify(history)}`);
    sandbox.__view = approachFinal;
    vm.runInContext('renderObserverStreams(globalThis.__view)', context);
    const historyRoot = elements.get('observationHistory');
    elements.get('calculationLedgerDetails').open = true;
    vm.runInContext('drawCalculationLedgerRows()', context);
    const calculationRoot = elements.get('calculationLedger');
    const calculationSummary = walk(calculationRoot, node => node.tagName === 'SUMMARY'
      && node.textContent === 'Optional textual native calculation ledger');
    const collect = (node, predicate, rows = []) => { if (!node) return rows; if (predicate(node)) rows.push(node); for (const child of node.children || []) collect(child, predicate, rows); return rows; };
    const calculationItems = collect(calculationRoot, node => node.tagName === 'LI');
    // Native DOM textContent includes descendants; this harness stores only
    // explicitly assigned text on each node, so flatten the real tree here.
    const textContent = node => String(node?.textContent || '')
      + (node?.children || []).map(textContent).join('');
    const actionLedgerText = calculationItems.map(textContent).find(text => text.includes('Modified attack roll:')) || '';
    check(actionLedgerText.includes('Effective attack DC:')
      && actionLedgerText.includes('Objective HP — Tobe (Arena):')
      && actionLedgerText.includes('Objective HP — Tobe:')
      && !actionLedgerText.includes('Effective difficulty:'),
      `shipped separate calculation ledger omitted receipt-backed attack/HP facts or repeated an equivalent DC alias: ${JSON.stringify({items:calculationItems.map(textContent), children:calculationRoot.children.map(textContent), ledger:approachFinal.calculation_ledger?.length, rows:vm.runInContext('calculationLedgerRows.length',context)})}`);
    result.liveScenario00 = { loaded: true, perceivedTarget: target.name, incompleteDraftRejected: true, targetPreview: true,
      destinationRetained: true, undoPreservedOldAction: true, invalidReplacementRetainedOldAction: true,
      setUsedNativeReplacement: true, titleBoundary: 'in 4s (t=4)', timeAfterSet: 0,
      fixedRouteOutcome, explicitAwayDestinationRetained: true, explicitAwayBlockedAt: awayBlockedAt,
      explicitAwayTime: awayFinal.time_seconds, explicitAwayOutcome: awayFinal.melee_action?.outcome,
      explicitAwayEvidence: awayEvidence,
      attackApproachTrackedTarget: true, approachFacingLawful: true,
      attackOutcome: approachFinal.melee_action.outcome, damageCommitted: approachFinal.melee_action.damage_committed,
      attackResolutionTime: approachFinal.time_seconds, observerHistoryPublished: true,
      nativeCalculationRendered: true,
      attackAllocation: approachSet.action_programs[0].components[0].resources.attack,
      calculationPresentation: calculationItems.map(textContent),
      injuryCategoryUnchangedWithoutThresholdEvidence: true };

    const strategyLoad = await sandbox.fetch('/api/generated/load', { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: archive });
    const strategyStart = await strategyLoad.json();
    check(strategyLoad.ok && strategyStart.time_seconds === 0, 'Strategy display case did not load scenario 00 through production HTTP');
    const strategyTarget = strategyStart.entities.find(row => row.category === 'being' && row.handle !== strategyStart.player.handle);
    sandbox.strategyTarget = strategyTarget;
    const strategyPreview = await vm.runInContext('nativeReq("/api/generated/action-target-preview", {handle: globalThis.strategyTarget.handle})', context);
    sandbox.strategyWeapon = strategyPreview.action_catalog.entries.find(row => row.action_id === 'swing-at-being').weapon_options.find(row => row.type === 'Dagger');
    check(!!strategyTarget && !!sandbox.strategyWeapon, 'scenario 00 Strategy case lacked its perceived target or Dagger');
    sandbox.show(strategyStart);
    vm.runInContext('popupKind="character";activePopupActionDraft=null;renderPopup(globalThis.__view);ensurePopupActionDraft(globalThis.__view);activeDraftActionName="Swing";activeDraftActionId="swing-at-being";req("/api/generated/melee-strike", {handle:globalThis.strategyTarget.handle,motion:"swing",weapon_handle:globalThis.strategyWeapon.handle,strategy:{attack:1,timing:1}})', context);
    elements.get('entityDialog').open = true;
    await elements.get('dialogSet').listeners.click();
    const displaySet = sandbox.currentView;
    check(displaySet?.action_programs?.[0]?.components?.[0]?.resources?.attack === 1
      && displaySet.action_programs[0].components[0].resources.timing === 1,
      'native Set did not retain the committed nonzero Strategy allocation');
    function walkAll(root, predicate, rows = []) { if (!root) return rows; if (predicate(root)) rows.push(root); for (const child of (root.children || [])) walkAll(child, predicate, rows); return rows; }
    function committedStrategy(label) {
      const fields = walkAll(body, node => node.className === 'combat-strategy-allocation' && !!node.dataset?.commitmentId);
      if (fields.length !== 1) {
        const rows = walkAll(body, node => node.dataset?.actionId === 'swing-at-being').map(row => ({status:row.dataset.actionStatus, children:row.children.map(child=>({tag:child.tagName,label:child.attrs?.['aria-label'],value:child.value,disabled:child.disabled,className:child.className}))}));
        const entry = (sandbox.currentView.action_catalog.entries || []).find(row => row.action_id === 'swing-at-being');
        const stateShape = {popupKind:vm.runInContext('popupKind',context),hasCharacter:!!sandbox.currentView.character,keys:Object.keys(sandbox.currentView),draft:vm.runInContext('activePopupActionDraft&&activePopupActionDraft.requests.length',context)};
        throw Error(`committed Strategy fieldset missing or duplicated: ${fields.length}; popupChildren=${JSON.stringify(body.children.map(node=>({tag:node.tagName,id:node.id,className:node.className,childCount:node.children?.length,childClasses:node.children?.map(child=>child.className)})))}; popupText=${body.children.map(node=>node.textContent).join('|')}; catalog=${JSON.stringify(entry)}; state=${JSON.stringify(stateShape)}; rows=${JSON.stringify(rows)}`);
      }
      const actionRow = walkAll(body, node => node.dataset?.actionId === 'swing-at-being')[0];
      const actionButton = actionRow?.children.find(node => node.tagName === 'BUTTON');
      check(actionRow?.className.includes('is-committed') && !!actionRow.dataset.commitmentId
        && actionButton?.className.includes('selected'),
        `${label} did not highlight the committed Action row: ${JSON.stringify({row:actionRow?.className, commitment:actionRow?.dataset?.commitmentId, button:actionButton?.className})}`);
      const values = {};
      for (const label of fields[0].children.filter(node => node.tagName === 'LABEL')) {
        const input = label.children.find(node => node.tagName === 'SELECT');
        if (input) {
          const ariaLabel = input.attrs['aria-label'];
          const key = ariaLabel.startsWith('Timing') ? 'timing'
            : ariaLabel.replace(' allocation', '').replaceAll(' ', '_').toLowerCase();
          values[key] = { value: input.value, disabled: input.disabled };
        }
      }
      return values;
    }
    const assertCommittedStrategyDisplay = label => {
      const values = committedStrategy(label);
      const expected = { attack: '1', defense: '0', timing: '1', extra_damage: '0' };
      check(Object.keys(values).length === Object.keys(expected).length
        && Object.entries(expected).every(([key, value]) => values[key]?.value === value && values[key].disabled),
        `${label} did not display and lock every committed Strategy allocation: ${JSON.stringify(values)}`);
    };
    assertCommittedStrategyDisplay('immediately after Set');
    vm.runInContext('renderPopup(globalThis.__view)', context);
    assertCommittedStrategyDisplay('after popup rerender');
    vm.runInContext('closeEntityPopup();openCharacterPopup($("map"))', context);
    assertCommittedStrategyDisplay('after popup close and reopen');
    const advancedResponse = await sandbox.fetch('/api/generated/advance', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ seconds: 1 }) });
    const advancedView = await advancedResponse.json();
    check(advancedResponse.ok && advancedView.time_seconds === 1 && advancedView.action_programs[0].components[0].status === 'executing', 'Strategy Action did not remain pending through its first native boundary');
    sandbox.show(advancedView);
    vm.runInContext('renderPopup(globalThis.__view)', context);
    assertCommittedStrategyDisplay('after advancement while pending');
    const strategyArchiveResponse = await sandbox.fetch('/api/generated/save');
    const strategyArchive = Buffer.from(await strategyArchiveResponse.arrayBuffer());
    const strategyRestoreResponse = await sandbox.fetch('/api/generated/load', { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: strategyArchive });
    const strategyRestored = await strategyRestoreResponse.json();
    check(strategyArchiveResponse.ok && strategyRestoreResponse.ok && strategyRestored.time_seconds === 1
      && strategyRestored.action_programs[0].components[0].resources.attack === 1,
      'current-format Save/Load did not restore the pending Strategy allocation');
    sandbox.show(strategyRestored);
    vm.runInContext('renderPopup(globalThis.__view)', context);
    assertCommittedStrategyDisplay('after current-format Save/Load');
    const commitStartResponse = await sandbox.fetch('/api/generated/load', { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: archive });
    const commitStart = await commitStartResponse.json();
    const commitTarget = commitStart.entities.find(row => row.category === 'being' && row.handle !== commitStart.player.handle);
    sandbox.show(commitStart); sandbox.commitTarget = commitTarget;
    const commitPreview = await vm.runInContext('nativeReq("/api/generated/action-target-preview", {handle: globalThis.commitTarget.handle})', context);
    sandbox.commitWeapon = commitPreview.action_catalog.entries.find(row => row.action_id === 'swing-at-being').weapon_options.find(row => row.type === 'Dagger');
    vm.runInContext('popupKind="character";activePopupActionDraft=null;renderPopup(globalThis.__view);ensurePopupActionDraft(globalThis.__view);activeDraftActionName="Swing";activeDraftActionId="swing-at-being";req("/api/generated/melee-strike", {handle:globalThis.commitTarget.handle,motion:"swing",weapon_handle:globalThis.commitWeapon.handle,strategy:{attack:1,timing:1}})', context);
    elements.get('entityDialog').open = true;
    await elements.get('dialogCommit').listeners.click();
    check(elements.get('entityDialog').open === false && sandbox.currentView.action_programs[0].components[0].resources.attack === 1,
      'successful Commit did not close the draft after preserving actual Strategy allocations');
    vm.runInContext('openCharacterPopup($("map"))', context);
    assertCommittedStrategyDisplay('after Commit and popup reopening');
    result.liveScenario00.strategyAllocationAfterCommit = true;
    result.liveScenario00.strategyAllocationDisplayedAndLocked = true;
    result.liveScenario00.strategyAllocationSurvivesAdvanceAndSaveLoad = true;

    const exactArchive = fs.readFileSync(process.argv[6] || process.argv[4]);
    const exactLoadResponse = await sandbox.fetch('/api/generated/load', {
      method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: exactArchive });
    let exact = await exactLoadResponse.json();
    check(exactLoadResponse.ok && exact.time_seconds === 0,
      'exact owner-sequence scenario 00 Load failed');
    const exactTarget = exact.entities.find(row => row.category === 'being'
      && row.handle !== exact.player.handle);
    const exactTargetInitialPosition = exactTarget?.position_meters;
    sandbox.exactTarget = exactTarget;
    const exactPreview = await vm.runInContext(
      'nativeReq("/api/generated/action-target-preview", {handle: globalThis.exactTarget.handle})',
      context);
    const exactEntry = exactPreview.action_catalog.entries.find(row => row.action_id === 'swing-at-being');
    const exactWeapon = exactEntry.weapon_options.find(row => row.type === 'Dagger');
    check(!!exactWeapon && exactEntry.status === 'available',
      'exact owner-sequence Swing at Being was unavailable');
    sandbox.exactWeapon = exactWeapon;
    sandbox.show(exact);
    vm.runInContext('activePopupActionDraft=null;popupKind="character";renderPopup(globalThis.__view);ensurePopupActionDraft(globalThis.__view);activeDraftActionName="Swing";activeDraftActionId="swing-at-being";req("/api/generated/melee-strike", {handle:globalThis.exactTarget.handle,motion:"swing",weapon_handle:globalThis.exactWeapon.handle,strategy:{attack:1,timing:1}})', context);
    elements.get('entityDialog').open = true;
    await elements.get('dialogSet').listeners.click();
    const exactSet = sandbox.currentView;
    check(exactSet.time_seconds === 0 && exactSet.action_programs[0].components[0].resources.attack === 1
      && exactSet.action_programs[0].components[0].resources.timing === 1,
      'exact owner-sequence Set did not preserve Attack 1 / Timing -1');
    await elements.get('dialogCommit').listeners.click();
    check(elements.get('entityDialog').open === false && sandbox.currentView.time_seconds === 0,
      'exact owner-sequence Commit advanced time or failed to close');
    const exactEvidence = [];
    let previousPlayerPosition = exact.player.position_meters;
    let previousTargetPosition = exactTarget.position_meters;
    for (let second = 1; second <= 3; second++) {
      const opponentIntent = await (await sandbox.fetch('/__test/opponent-intent')).json();
      const response = await sandbox.fetch('/api/generated/advance', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({seconds: 1,
          history_cursor: exact.observation_history_cursor,
          calculation_cursor: exact.calculation_ledger_cursor,
          feedback_cursor: exact.audiovisual_events_cursor}) });
      exact = await response.json();
      check(response.ok && exact.time_seconds === second,
        `exact owner-sequence Advance failed at t=${second}: ${JSON.stringify(exact)}`);
      check(!Array.isArray(exact.observation_history)
        && !Array.isArray(exact.calculation_ledger)
        && !Array.isArray(exact.audiovisual_events)
        && Array.isArray(exact.observation_history_delta)
        && Array.isArray(exact.calculation_ledger_delta)
        && Array.isArray(exact.audiovisual_events_delta),
        `normal advancement retransmitted accumulated streams instead of returning deltas at t=${second}`);
      const targetNow = exact.entities.find(row => row.handle === exactTarget.handle);
      const p = exact.player.position_meters, q = targetNow.position_meters;
      const liveComponent = exact.action_programs?.flatMap(program => program.components || [])[0];
      const plan = exact.movement_plan;
      exactEvidence.push({time: second, player_position_m: p, target_position_m: q,
        player_actual_delta_m: {x:p.x-previousPlayerPosition.x,y:p.y-previousPlayerPosition.y,z:p.z-previousPlayerPosition.z},
        target_actual_delta_m: {x:q.x-previousTargetPosition.x,y:q.y-previousTargetPosition.y,z:q.z-previousTargetPosition.z},
        player_cell: exact.player.cell, target_cell: targetNow.cell,
        player_facing: exact.player.hex_facing, target_facing: targetNow.hex_facing,
        player_intended_target_cell: plan?.destination_cell || null,
        player_intended_rate: plan?.rate || null,
        player_facing_policy: plan?.facing_policy || null,
        opponent_intended: opponentIntent,
        opponent_controller_state: exact.opponent_activity,
        center_distance_m: Math.hypot(p.x-q.x, p.y-q.y, p.z-q.z),
        dagger_reach_m: exact.melee_action?.reach_meters,
        movement_outcome: exact.movement_outcome,
        committed: liveComponent?.status || exact.melee_action?.status || 'not-listed',
        attack_allocation: liveComponent?.resources?.attack ?? null,
        timing_allocation: liveComponent?.resources?.timing ?? null,
        action_outcome: exact.melee_action?.outcome,
        seconds_remaining: liveComponent?.seconds_remaining ?? 0});
      previousPlayerPosition = p;
      previousTargetPosition = q;
    }
    result.liveScenario00.exactOwnerSequence = exactEvidence;
    check(exactEvidence.every(row => JSON.stringify(row.player_cell) !== JSON.stringify(row.target_cell)),
      `reach-limited approach violated exclusive Being hex occupancy: ${JSON.stringify(exactEvidence)}`);
    check(exactEvidence[2].center_distance_m <= exactEvidence[2].dagger_reach_m + 1e-9
      && exactEvidence[2].action_outcome === 'miss'
      && exactEvidence[2].committed === 'completed',
      `exact owner sequence did not enter ordinary native combat resolution by t=3 with its autonomous opponent enabled: ${JSON.stringify(exactEvidence)}`);
    check(exactEvidence[0].movement_outcome === 'blocked_occupied_hex'
      && exactEvidence[1].center_distance_m <= exactEvidence[1].dagger_reach_m + 1e-9
      && exactEvidence.some(row => row.target_actual_delta_m.x !== 0 || row.target_actual_delta_m.y !== 0),
      `delivered-scene occupancy/controller interaction did not match the reproduced trace: ${JSON.stringify(exactEvidence)}`);
    result.liveScenario00.exactOwnerSettlement = {
      time: exact.time_seconds,
      outcome: exact.melee_action.outcome,
      impact_distance_m: exact.melee_action.impact_distance_meters,
      reach_m: exact.melee_action.reach_meters,
      movement_outcome: exact.movement_outcome,
      attack_allocation: exactEvidence[2].attack_allocation,
      timing_allocation: exactEvidence[2].timing_allocation};
    const saveBeforeLedger = await (await sandbox.fetch('/api/generated/save')).arrayBuffer();
    const ledgerResponse = await sandbox.fetch('/api/generated/calculation-ledger');
    const exportedLedger = await ledgerResponse.text();
    const saveAfterLedger = await (await sandbox.fetch('/api/generated/save')).arrayBuffer();
    check(ledgerResponse.ok && ledgerResponse.headers.get('Content-Disposition')
      === 'attachment; filename="universe-arena-calculation-ledger.txt"'
      && exportedLedger.startsWith('Universe Arena Calculation Ledger\n')
      && exportedLedger.includes('Swing')
      && exportedLedger.includes('t=3 s')
      && exportedLedger.includes('Effective attack DC')
      && !exportedLedger.includes('diagnostic_action_id')
      && !exportedLedger.includes(exactTarget.handle)
      && Buffer.compare(Buffer.from(saveBeforeLedger), Buffer.from(saveAfterLedger)) === 0
      && (await ledgerResponse.headers.get('Content-Type')).startsWith('text/plain'),
      'separate calculation-ledger download did not preserve the Arena Save or include the Swing receipt operands');
    result.liveScenario00.calculationLedgerDownload = true;

    // Repeat the same target-tracked melee Action from the delivered scene.
    // This exercises the native approach after the target's autonomous motion
    // has changed its position and bearing, without forcing a hit result.
    sandbox.show(exact);
    sandbox.exactTarget = exactTarget;
    sandbox.exactWeapon = exactWeapon;
    vm.runInContext('openCharacterPopup($("map"));activePopupActionDraft=null;ensurePopupActionDraft(globalThis.__view);activeDraftActionName="Swing";activeDraftActionId="swing-at-being";req("/api/generated/melee-strike", {handle:globalThis.exactTarget.handle,motion:"swing",weapon_handle:globalThis.exactWeapon.handle,strategy:{attack:1,timing:1}})', context);
    elements.get('entityDialog').open = true;
    await elements.get('dialogSet').listeners.click();
    await elements.get('dialogCommit').listeners.click();
    let repeated = sandbox.currentView;
    check(repeated.time_seconds === 3 && repeated.movement_plan?.target_handle === exactTarget.handle,
      'repeated Swing did not retain an attack-associated approach to the same observed target');
    const repeatedEvidence = [];
    for (let second = 4; second <= 6; second++) {
      repeated = await (await sandbox.fetch('/api/generated/advance', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({seconds:1, history_cursor:repeated.observation_history_cursor,
          calculation_cursor:repeated.calculation_ledger_cursor,
          feedback_cursor:repeated.audiovisual_events_cursor})})).json();
      const targetNow = repeated.entities.find(row => row.handle === exactTarget.handle);
      const p = repeated.player.position_meters, q = targetNow.position_meters;
      repeatedEvidence.push({time:second, player_position_m:p, target_position_m:q,
        player_cell:repeated.player.cell,target_cell:targetNow.cell,
        player_facing:repeated.player.hex_facing,target_facing:targetNow.hex_facing,
        distance_m:Math.hypot(p.x-q.x,p.y-q.y,p.z-q.z),
        reach_m:repeated.melee_action?.reach_meters,
        movement_outcome:repeated.movement_outcome,
        target_tracked:repeated.movement_plan?.target_handle===exactTarget.handle,
        outcome:repeated.melee_action?.outcome,
        status:repeated.melee_action?.status});
    }
    result.liveScenario00.repeatedTargetTrackedAttack = repeatedEvidence;
    check(repeated.time_seconds === 6 && repeated.melee_action?.status === 'completed'
      && repeated.melee_action?.outcome !== 'out_of_reach'
      && repeated.melee_action?.outcome !== 'not_facing',
      `repeated target-tracked Swing failed despite the delivered opponent remaining accessible: ${JSON.stringify(repeatedEvidence)}`);

    if (process.argv[5]) {
      const coupArchive = fs.readFileSync(process.argv[5]);
      const coupLoadResponse = await sandbox.fetch('/api/generated/load', {
        method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: coupArchive });
      let coupView = await coupLoadResponse.json();
      check(coupLoadResponse.ok && coupView.time_seconds === 0,
        'helpless-target Coup fixture did not load through production HTTP');
      const coupTarget = coupView.entities.find(row => row.category === 'being'
        && row.handle !== coupView.player.handle);
      check(!!coupTarget, 'Coup fixture lacks its perceived opposing Being');

      // Put an ordinary pending Swing on the same helpless target using the
      // production Action-program validator. The actual shipped popup then
      // stages and replaces it with Coup de grace.
      sandbox.coupTarget = coupTarget;
      sandbox.show(coupView);
      vm.runInContext('popupKind="character";activePopupActionDraft=null;ensurePopupActionDraft(globalThis.__view)', context);
      await vm.runInContext('previewPopupActionTarget("swing-at-being",globalThis.coupTarget.handle)', context);
      const swingPreview = vm.runInContext(
        'actionTargetProjectionCache.get(actionTargetCacheKey("swing-at-being",globalThis.coupTarget.handle))', context);
      const coupDagger = swingPreview?.weapon_options?.find(item => item.type === 'Dagger');
      check(swingPreview?.status === 'available' && !!coupDagger,
        'native Swing replacement setup lacks a currently eligible held Dagger');
      const swingResponse = await sandbox.fetch('/api/generated/melee-strike', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ handle: coupTarget.handle,
          motion: 'swing', weapon_handle: coupDagger.handle }) });
      coupView = await swingResponse.json();
      check(swingResponse.ok && coupView.melee_action?.status === 'executing',
        `native pending Swing fixture was not accepted: ${JSON.stringify(coupView.melee_action)}`);
      sandbox.coupTarget = coupView.entities.find(row => row.handle === coupTarget.handle);
      sandbox.show(coupView);
      vm.runInContext('currentView=globalThis.__view', context);
      vm.runInContext('popupKind="character";activePopupActionDraft=null;openCharacterPopup($("map"))', context);
      const coupTargetSelector = walk(body, node => node.tagName === 'SELECT'
        && node.attrs['aria-label'] === 'Coup de grace target');
      check(!!coupTargetSelector,
        'actual shipped Coup target selector did not include the perceived Being');
      coupTargetSelector.value = coupTarget.handle;
      coupTargetSelector.fire('change');
      for (let attempt = 0; attempt < 100; attempt++) {
        const ready = walkAll(body,node=>node.dataset?.actionId==='coup-de-grace')
          .some(node=>node.dataset.actionStatus==='available'&&!node.hidden);
        if (ready) break;
        await new Promise(resolve => setTimeout(resolve, 10));
      }
      const coupEntry = vm.runInContext(
        'actionTargetProjectionCache.get(actionTargetCacheKey("coup-de-grace",globalThis.coupTarget.handle))', context);
      check(coupEntry?.status === 'available' && coupEntry.motions?.length,
        `native target preview did not offer Coup de grace: ${JSON.stringify(coupEntry)}`);
      const coupRow = walk(body, node => node.className === 'action-row'
        && node.dataset?.actionId === 'coup-de-grace');
      const coupButton = walk(coupRow, node => node.tagName === 'BUTTON' && node.id === 'actionCoupDeGrace');
      const coupMotion = walk(coupRow, node => node.tagName === 'SELECT'
        && node.attrs['aria-label'] === 'Coup de grace weapon motion');
      const coupTiming = walk(coupRow, node => node.tagName === 'SELECT'
        && node.attrs['aria-label']?.startsWith('Timing (')
        && node.attrs['aria-label']?.endsWith(' allocation'));
      const coupRows = walkAll(body,node=>node.dataset?.actionId==='coup-de-grace')
        .map(node=>({status:node.dataset.actionStatus,hidden:node.hidden,text:node.textContent,
          children:node.children.map(child=>({tag:child.tagName,id:child.id,
            label:child.attrs?.['aria-label'],disabled:child.disabled,value:child.value}))}));
      check(!!coupButton && !coupButton.disabled && !!coupMotion && !!coupTiming,
        `actual shipped Coup row, motion selector, or native Strategy selectors were not rendered; flags=${JSON.stringify({button:!!coupButton,motion:!!coupMotion,timing:!!coupTiming})}; target=${JSON.stringify({value:coupTargetSelector.value,options:coupTargetSelector.children.map(node=>node.value),draft:vm.runInContext('activePopupActionDraft.targets["coup-de-grace"]',context),currentTime:vm.runInContext('currentView?.time_seconds',context),observable:vm.runInContext('currentView?.entities?.find(row=>row.handle===globalThis.coupTarget.handle)?.currently_observable',context)})}; rows=${JSON.stringify(coupRows)}; entry=${JSON.stringify(coupEntry)}`);
      coupMotion.value = 'thrust'; coupMotion.fire('change');
      coupTiming.value = '1'; coupTiming.fire('change');
      check(coupTiming.value === '1',
        `Coup Timing selector did not retain its native one-point choice: ${coupTiming.value}`);
      await coupButton.fire('click');
      await tick();
      check(vm.runInContext('activePopupActionDraft.requests.length === 1'
        + ' && activePopupActionDraft.requests[0].action_id === "coup-de-grace"', context),
        'actual Coup click did not stage exactly one native Coup request');
      const beforeCoupSet = actualRequests.filter(row => row.path === '/api/generated/action-program').length;
      await elements.get('dialogSet').listeners.click();
      const coupSetRoute = actualRequests.filter(row => row.path === '/api/generated/action-program')
        .slice(beforeCoupSet).at(-1);
      check(coupSetRoute?.status === 200 && coupSetRoute.body.replace_pending === true
        && coupSetRoute.body.components.length === 1
        && coupSetRoute.body.components[0].kind === 'coup-de-grace'
        && coupSetRoute.body.components[0].strategy.timing === 1,
        `Coup Set did not make one timed replacement declaration: ${JSON.stringify(coupSetRoute)}`);
      const coupComponents = coupSetRoute.response.action_programs?.flatMap(program => program.components) || [];
      sandbox.__view = coupSetRoute.response;
      vm.runInContext('currentView=globalThis.__view', context);
      check(coupComponents.length === 1
        && coupComponents[0].canonical_action_id === 'coup-de-grace'
        && coupComponents[0].resources.timing === 1,
        `Coup Set produced duplicate or lost committed components: ${JSON.stringify(coupComponents)}`);
      check((coupSetRoute.response.action_programs || []).flatMap(program => program.components || [])
          .every(component => component.canonical_action_id !== 'swing-at-being')
        && coupComponents[0].target_handle === coupTarget.handle,
        'replacing the pending Swing retained the old live commitment');
      check(elements.get('dialogTitle').textContent.includes('Coup de grace')
        && !elements.get('dialogTitle').textContent.includes('(select an action)'),
        `Coup commitment left a stale title: ${elements.get('dialogTitle').textContent}`);
      const afterFirstSetCount = actualRequests.filter(row => row.path === '/api/generated/action-program').length;
      await elements.get('dialogSet').listeners.click();
      await elements.get('dialogSet').listeners.click();
      check(actualRequests.filter(row => row.path === '/api/generated/action-program').length === afterFirstSetCount,
        'repeated Set appended or resubmitted the already committed Coup');
      await elements.get('dialogCommit').listeners.click();
      check(elements.get('entityDialog').open === false
        && actualRequests.filter(row => row.path === '/api/generated/action-program').length === afterFirstSetCount,
        'Commit after Coup Set duplicated a component instead of closing the committed popup');

      const coupSaveResponse = await sandbox.fetch('/api/generated/save');
      const coupSave = Buffer.from(await coupSaveResponse.arrayBuffer());
      const coupRestoreResponse = await sandbox.fetch('/api/generated/load', {
        method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: coupSave });
      const coupRestored = await coupRestoreResponse.json();
      const restoredCoup = coupRestored.action_programs?.flatMap(program => program.components || []) || [];
      check(coupSaveResponse.ok && coupRestoreResponse.ok && restoredCoup.length === 1
        && restoredCoup[0].canonical_action_id === 'coup-de-grace'
        && restoredCoup[0].resources.timing === 1,
        'Coup pending declaration or allocation did not survive current-format Save/Load');
      result.coupThroughShippedPopup = {
        nativeFixture: 'current-format helpless target; generated source seed 20261208',
        priorAction: 'Swing replaced atomically', actionProgramComponents: restoredCoup.length,
        canonicalActionId: restoredCoup[0].canonical_action_id,
        timingAllocation: restoredCoup[0].resources.timing,
        repeatedSetAndCommitDuplicated: false, title: elements.get('dialogTitle').textContent,
        currentFormatSaveLoad: true
      };
    }
  }
  process.stdout.write(JSON.stringify(result));
})().catch(error => { console.error(error.stack || error); process.exitCode = 1; });
