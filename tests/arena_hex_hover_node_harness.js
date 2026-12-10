const fs = require('fs');
const vm = require('vm');

const page = fs.readFileSync(process.argv[2], 'utf8');
const start = page.indexOf('let mapBeingHoverHandle=null,mapBeingHoverTooltip=null');
const end = page.indexOf('let popupKind=null,popupTrigger=null;', start);
if (start < 0 || end < 0) throw new Error('shipped hex-hover implementation was not found');

function node(tag) {
  return {
    tagName: tag.toUpperCase(), children: [], parentNode: null, attrs: {}, dataset: {}, style: {},
    _textContent: '',
    get textContent() { return this._textContent + this.children.map(child => child.textContent).join(''); },
    set textContent(value) { this._textContent = String(value); for (const child of this.children) child.parentNode = null; this.children = []; },
    className: '',
    setAttribute(name, value) { this.attrs[name] = String(value); },
    getAttribute(name) { return this.attrs[name]; },
    appendChild(child) {
      if (child.parentNode) child.remove();
      this.children.push(child); child.parentNode = this; return child;
    },
    replaceChildren(...children) { for (const child of this.children) child.parentNode = null; this.children = []; for (const child of children) this.appendChild(child); },
    insertBefore(child, before) {
      if (before !== null && before.parentNode !== this) {
        throw new Error("Failed to execute 'insertBefore' on 'Node': reference is not a child");
      }
      if (child.parentNode) child.remove();
      const index = before === null ? this.children.length : this.children.indexOf(before);
      this.children.splice(index, 0, child); child.parentNode = this; return child;
    },
    remove() {
      if (this.parentNode) {
        const siblings = this.parentNode.children;
        const index = siblings.indexOf(this);
        if (index < 0) throw new Error('parent-child relationship was inconsistent');
        siblings.splice(index, 1); this.parentNode = null;
      }
    },
    getBoundingClientRect() { return { left: 0, top: 0 }; },
  };
}

const body = node('body');
const map = node('canvas');
const controls = new Map(['destinationColumn', 'destinationRow', 'followTarget', 'chooseDimensionDestination', 'chooseFollowTarget'].map(id => [id, node('select')]));
const context = {
  Math, Number, Array, Map, Object, Infinity,
  document: { body, createElement: node, getElementById(id) { return id === 'map' ? map : controls.get(id) || null; } },
  currentView: null,
  mapView: {
    m: {
      width_cells: 2, height_cells: 2, origin_offset_meters: [0, 0],
      column_step_meters: 1, row_step_meters: 1, odd_column_offset_meters: 0.5,
      hex_vertex_offsets_meters: [[.5, 0], [.25, .433], [-.25, .433], [-.5, 0], [-.25, -.433], [.25, -.433]],
      column_row_ranges: [[0, [[0, 1]]], [1, [[0, 1]]]],
    }, h: 1, scale: 1, ox: 0, oy: 0, minX: 0, minY: 0,
  },
};
context.$ = id => context.document.getElementById(id);
vm.createContext(context);
const formatterStart = page.indexOf('function formatMeters(value){');
const formatterEnd = page.indexOf('function renderObservationHistory(s){', formatterStart);
if (formatterStart < 0 || formatterEnd < 0) throw new Error('shipped positional formatter was not found');
vm.runInContext(page.slice(formatterStart, formatterEnd), context);
const objectLabelStart = page.indexOf('function objectDesignationAndTypeLabel(entity){');
const objectLabelEnd = page.indexOf('\n', objectLabelStart);
if (objectLabelStart < 0 || objectLabelEnd < 0) throw new Error('shipped Object designation formatter was not found');
vm.runInContext(page.slice(objectLabelStart, objectLabelEnd), context);
const objectLabelCases = [
  [context.objectDesignationAndTypeLabel({ designation_state: 'unnamed', name: 'Ring mail', type: 'Ring mail' }), 'Ring mail'],
  [context.objectDesignationAndTypeLabel({ designation_state: 'named', name: 'Hand Weapons weapon', type: 'Hand Weapons weapon' }), 'Hand Weapons weapon'],
  [context.objectDesignationAndTypeLabel({ designation_state: 'designated', name: 'Sting', type: 'Short sword' }), 'Sting · Short sword'],
];
if (objectLabelCases.some(([actual, expected]) => actual !== expected)) throw new Error(`Object designation/type labels were not concise: ${JSON.stringify(objectLabelCases)}`);
vm.runInContext(page.slice(start, end), context);

const cell = { column: 0, row: 0 };
const state = () => ({
  time_seconds: 4,
  player: { handle: 'player', name: 'Player', hp_current: 20, hp_maximum: 22, cell, position_meters: { x: 0, y: 0, z: 0 }, hex_facing: 2, posture: 'standing' },
  character: { identity: { native_type: 'Human' }, condition: { observed_injury: null }, movement: { observed_motion_interval: null } },
  player_apparent_activity: { actions: [], movement_category: null },
  entities: [
    { handle: 'being-visible', category: 'being', name: 'Tobe (Arena)', type: 'Human', currently_observable: true, cell, hex_facing: 3, posture: 'standing', injury_category: 'slightly wounded', hp_current: 1, hp_maximum: 10, evidence_time_seconds: 4 },
    { handle: 'object-ground', category: 'object', name: 'Rock', type: 'Rock', currently_observable: true, cell, present_state: 'present' },
    { handle: 'object-held', category: 'object', name: 'Dagger', type: 'Dagger', currently_observable: true, owner_cell: cell, custody_label: 'held in right hand by Tobe (Arena)' },
    { handle: 'being-hidden', category: 'being', name: 'HIDDEN-OBJECTIVE-SENTINEL', type: 'Human', currently_observable: false, cell },
    { handle: 'object-stale', category: 'object', name: 'STALE-HIDDEN-OBJECT', type: 'Object', currently_observable: false, cell },
  ],
});

context.currentView = state();
const pointer = { clientX: 0, clientY: 1 };
context.updateMapBeingHover(pointer);
if (body.children.length !== 1) throw new Error('hover did not create one tooltip');
let tooltip = body.children[0];
let text = tooltip.textContent;
for (const phrase of ['Hex (0, 0)', 'Player', 'HP 20/22', 'Tobe (Arena)', 'Rock', 'Dagger', 'held in right hand by Tobe (Arena)']) {
  if (!text.includes(phrase)) throw new Error(`hex hover omitted ${phrase}: ${text}`);
}
if (text.includes('HIDDEN-OBJECTIVE-SENTINEL') || text.includes('STALE-HIDDEN-OBJECT')) {
  throw new Error('hex hover disclosed noncurrent observer evidence');
}
if (text.includes('HP 1/10')) throw new Error('hex hover disclosed exact non-player HP');
if (tooltip.parentNode !== body) throw new Error('tooltip parent was not the document body');
const injuryStatus = tooltip.children.find(child => child.className === 'injury-status');
if (!injuryStatus || !injuryStatus.children.some(child => child.className === 'injury-bar' && child.attrs['aria-label'] === 'Observed injury: slightly wounded')) throw new Error('perceived Being hover omitted its categorical injury bar');

context.currentView.entities = context.currentView.entities.filter(entity => entity.handle !== 'object-ground');
context.currentView.entities.push({ handle: 'object-new', category: 'object', name: 'Newly perceived Ale', type: 'Ale', currently_observable: true, cell });
context.updateMapBeingHover(pointer);
if (body.children.length !== 1 || body.children[0] !== tooltip) throw new Error('same-hex refresh duplicated the tooltip');
if (tooltip.textContent.includes('Rock') || !tooltip.textContent.includes('Newly perceived Ale')) {
  throw new Error('same-hex refresh retained stale evidence or omitted new evidence');
}

context.updateMapBeingHover({ clientX: 1, clientY: .5 });
if (body.children.length !== 1 || body.children[0] === tooltip || !body.children[0].textContent.includes('Hex (1, 0)')) {
  throw new Error('moving the pointer did not replace the hex listing');
}
context.clearMapBeingHover();
if (body.children.length !== 0) throw new Error('pointer leave did not remove the tooltip');

const selectorStart = page.indexOf('function updateDestinationSelectors(s){');
const selectorEnd = page.indexOf('function updateMovementStatus(', selectorStart);
if (selectorStart < 0 || selectorEnd < 0) throw new Error('shipped destination-selector implementation was not found');
vm.runInContext(page.slice(selectorStart, selectorEnd), context);
context.updateDestinationSelectors({
  state: 'active', movement_available: true,
  map: { width_cells: 4, height_cells: 5, column_row_ranges: [[0, [[0, 2]]], [1, [[1, 3]]], [3, [[4, 4]]]] },
  player: { cell: { column: 1, row: 2 } }, entities: [], movement_plan: null,
});
const column = controls.get('destinationColumn'), row = controls.get('destinationRow');
if (column.children.map(option => option.value).join(',') !== '0,1,3' || column.value !== '1') throw new Error("destination column selector included an invalid column or lost the player’s valid column");
if (row.children.map(option => option.value).join(',') !== '1,2,3' || row.value !== '2') throw new Error('destination row selector did not use the selected column’s valid rows');
column.value = '3'; column.onchange();
if (row.children.map(option => option.value).join(',') !== '4' || row.value !== '4') throw new Error('destination row selector retained rows outside the newly selected column');
console.log(JSON.stringify({ visibleEntities: 4, knownAssociation: true, hiddenEvidenceWithheld: true, sameHexRefresh: true, pointerMove: true, pointerLeave: true, strictDomParenting: true, validDestinationColumns: true, validDestinationRows: true, nonredundantObjectLabels: true }));
