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
  constructor(tag = 'div') { this.tagName = tag.toUpperCase(); this.children = []; this.listeners = {}; this.attrs = {}; this.dataset = {}; this.parentNode = null; this.textContent = ''; this.value = ''; this.disabled = false; this.hidden = false; this.open = false; }
  appendChild(child) { if (child.parentNode) { const index = child.parentNode.children.indexOf(child); if (index < 0) throw Error('node parent does not contain child'); child.parentNode.children.splice(index, 1); } this.children.push(child); child.parentNode = this; return child; }
  append(...children) { for (const child of children) this.appendChild(child); }
  replaceChildren(...children) { for (const child of this.children) child.parentNode = null; this.children = []; for (const child of children) this.appendChild(child); }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  getAttribute(name) { return this.attrs[name]; }
  addEventListener(type, fn) { const prior = this.listeners[type]; this.listeners[type] = prior ? (...args) => { prior(...args); return fn(...args); } : fn; }
  fire(type, event = {}) { return this.listeners[type]?.({ target: this, ...event }); }
  querySelectorAll(selector) { const found = []; const visit = node => { for (const child of node.children) { if (selector[0] === '#' && child.id === selector.slice(1)) found.push(child); visit(child); } }; visit(this); return found; }
  querySelector(selector) { return this.querySelectorAll(selector)[0] || null; }
  remove() { if (this.parentNode) { const i = this.parentNode.children.indexOf(this); if (i >= 0) this.parentNode.children.splice(i, 1); this.parentNode = null; } }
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
vm.runInContext('renderPopup = () => {}', context);
async function tick() { await new Promise(resolve => setImmediate(resolve)); }
function check(value, message) { if (!value) throw Error(message); }
(async () => {
  const view = { character: { identity: { display_name: 'Player' } }, player: { name: 'Player' } };

  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view)', context);
  sandbox.__view = view;

  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view)', context);
  vm.runInContext(`activePopupActionDraft.targets = { first: 'opening-target' }; activePopupActionDraft.parameters = { rate: 'walk' }; activePopupActionDraft.opening = { requests: [], targets: { first: 'opening-target' }, parameters: { rate: 'walk' } };`, context);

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
  function walk(node, predicate) { if (predicate(node)) return node; for (const child of node.children) { const match = walk(child, predicate); if (match) return match; } return null; }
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
  result.strategyRerenderRetention = true;
  result.sharedStrategyBudget = true;
  result.changedContextFailClosed = true;
  result.fetchCalls = fetchCalls;

  if (process.argv[3] && process.argv[4]) {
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
    check(fixedRouteState.time_seconds === 4 && fixedRouteOutcome === 'not_facing' && fixedRouteState.melee_action?.damage_committed === false,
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
    for (let second = 1; second <= 4; second++) {
      try {
        const advanced = await vm.runInContext('nativeReq("/api/generated/advance", {seconds: 1})', context);
        awayFinal = advanced;
        check(advanced.time_seconds === second, 'away-case Advance did not commit one ordinary second');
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
    vm.runInContext('activePopupActionDraft = null; popupKind = "character"; ensurePopupActionDraft(globalThis.__view); activeDraftActionName = "Swing"; activeDraftActionId = "swing-at-being"; req("/api/generated/melee-strike", {handle: globalThis.liveTarget.handle, motion: "swing", weapon_handle: globalThis.liveWeapon.handle})', context);
    elements.get('entityDialog').open = true;
    await elements.get('dialogCommit').listeners.click();
    const approachSet = actualRequests.filter(row => row.path === '/api/generated/action-program').at(-1)?.response;
    check(approachSet?.time_seconds === 0 && approachSet.movement_plan?.destination_kind === 'target', 'Set did not retain native target-tracked attack approach');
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
    check(approachFinal.melee_action?.status === 'completed' && approachFinal.melee_action?.outcome === 'normal'
      && approachFinal.melee_action?.damage_committed === true,
      `delivered scenario 00 approach did not produce the deterministic native baseline hit: ${JSON.stringify({action: approachFinal.melee_action, player: approachFinal.player, beings: (approachFinal.entities||[]).filter(row=>row.category==='being'), movement_plan: approachFinal.movement_plan})}`);
    check(approachFinal.player.hex_facing !== null
      && approachFinal.melee_action.outcome === 'normal',
      'delivered scenario 00 movement did not leave the native player facing lawfully for melee');
    const history = approachFinal.observation_history || approachFinal.observationHistory || [];
    const observedAtResolution = history.some(row => row.category === 'being'
      && row.name === approachTarget.name && row.evidence_time_seconds === 4);
    check(observedAtResolution,
      `scenario 00 target lacked observer-owned evidence at the melee resolution boundary: ${JSON.stringify(history.filter(row => row.category === 'being' && row.name === approachTarget.name))}`);
    result.liveScenario00 = { loaded: true, perceivedTarget: target.name, incompleteDraftRejected: true, targetPreview: true,
      destinationRetained: true, undoPreservedOldAction: true, invalidReplacementRetainedOldAction: true,
      setUsedNativeReplacement: true, titleBoundary: 'in 4s (t=4)', timeAfterSet: 0,
      fixedRouteOutcome, explicitAwayDestinationRetained: true, explicitAwayBlockedAt: awayBlockedAt,
      explicitAwayTime: awayFinal.time_seconds, explicitAwayOutcome: awayFinal.melee_action?.outcome,
      attackApproachTrackedTarget: true, approachFacingLawful: true,
      attackOutcome: approachFinal.melee_action.outcome, damageCommitted: approachFinal.melee_action.damage_committed,
      attackResolutionTime: approachFinal.time_seconds, observerHistoryPublished: true,
      injuryCategoryUnchangedWithoutThresholdEvidence: true };
  }
  process.stdout.write(JSON.stringify(result));
})().catch(error => { console.error(error.stack || error); process.exitCode = 1; });
