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
  appendChild(child) { if (child.parentNode) child.parentNode.children.splice(child.parentNode.children.indexOf(child), 1); this.children.push(child); child.parentNode = this; return child; }
  append(...children) { for (const child of children) this.appendChild(child); }
  setAttribute(name, value) { this.attrs[name] = String(value); }
  getAttribute(name) { return this.attrs[name]; }
  addEventListener(type, fn) { const prior = this.listeners[type]; this.listeners[type] = prior ? (...args) => { prior(...args); return fn(...args); } : fn; }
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
vm.runInContext(between('let popupKind=null,popupTrigger=null;', 'function renderEntities(s){'), context);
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

  vm.runInContext("req('/api/generated/delay',{defense:0})", context);
  check(fetchCalls === 0, 'draft selection made a native request');
  vm.runInContext(`activePopupActionDraft.targets.first = 'changed-target'; activePopupActionDraft.parameters.rate = 'run';`, context);
  vm.runInContext('undoActionDraft()', context);
  check(vm.runInContext(`activePopupActionDraft.requests.length === 0 && activePopupActionDraft.targets.first === 'opening-target' && activePopupActionDraft.parameters.rate === 'walk'`, context), 'Undo did not restore the opening draft');


  vm.runInContext("req('/api/generated/delay',{defense:0})", context);
  elements.get('entityDialog').open = true;
  elements.get('dialogCommit').listeners.click();
  await tick();
  check(fetchCalls === 1, 'only Commit may submit the staged Action');
  await tick();
  check(vm.runInContext('activePopupActionDraft === null', context) && elements.get('entityDialog').open === false, 'successful Commit must close and clear the draft');


  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view)', context);

  vm.runInContext("req('/api/generated/delay',{defense:0})", context);
  fetchMode = 'fail';
  elements.get('entityDialog').open = true;

  await elements.get('dialogCommit').listeners.click();
  check(vm.runInContext('activePopupActionDraft.requests.length === 1', context) && elements.get('entityDialog').open, 'failed Commit must retain the open draft');
  fetchMode = 'ok';

  vm.runInContext("req('/api/generated/delay',{defense:0})", context);
  elements.get('dialogDiscard').listeners.click();
  check(vm.runInContext('activePopupActionDraft === null', context) && fetchCalls === 2, 'noncommitting closure submitted or retained a draft');


  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view)', context);

  vm.runInContext("req('/api/generated/delay',{defense:0})", context);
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

  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view); req("/api/generated/delay",{defense:0})', context);
  elements.get('entityDialog').open = true;
  elements.get('entityDialog').listeners.cancel({ target: elements.get('entityDialog') });
  elements.get('entityDialog').close();
  check(vm.runInContext('activePopupActionDraft === null', context) && fetchCalls === 3, 'Escape closure retained or submitted the draft');

  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view); req("/api/generated/delay",{defense:0})', context);
  elements.get('entityDialog').open = true;
  elements.get('entityDialog').listeners.click({ target: elements.get('entityDialog') });
  check(vm.runInContext('activePopupActionDraft === null', context) && fetchCalls === 3, 'backdrop closure retained or submitted the draft');

  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view); req("/api/generated/delay",{defense:0}); popupKind = \"entity\"; ensurePopupActionDraft({ selected_entity: { handle: \"object-1\" } })', context);
  check(vm.runInContext('activePopupActionDraft.requests.length === 0 && activePopupActionDraft.context === \"entity:object-1\"', context) && fetchCalls === 3, 'popup replacement carried the previous draft into an Object popup');
  elements.get('entityDialog').open = true;

  await elements.get('dialogCommit').listeners.click();
  check(vm.runInContext('activePopupActionDraft === null', context) && fetchCalls === 3, 'empty Commit invented an Action or Delay');
  vm.runInContext('popupKind = \"character\"; ensurePopupActionDraft(globalThis.__view); req("/api/generated/delay",{defense:0})', context);
  elements.get('entityDialog').open = true;

  await elements.get('dialogSet').listeners.click();
  check(fetchCalls === 4 && elements.get('entityDialog').open === true, 'Set did not use the native request and keep the dialog open');
  check(vm.runInContext('activePopupActionDraft.requests.length === 0 && activePopupActionDraft.opening.requests.length === 0', context), 'successful Set did not establish the post-commit Undo baseline');
  vm.runInContext('req("/api/generated/delay",{defense:0})', context);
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
  process.stdout.write(JSON.stringify({ draftNoSend: true, undo: true, commitSuccess: true, refusalRetainsDraft: true, discardNoSend: true, escapeDiscards: true, backdropDiscards: true, replacementDiscards: true, emptyCommitNoAction: true, setKeepOpen: true, setUndoBaseline: true, failedSetRetainsDraft: true, duplicateSuppressed: true, implicitReplacementSet: true, fetchCalls }));
})().catch(error => { console.error(error.stack || error); process.exitCode = 1; });
