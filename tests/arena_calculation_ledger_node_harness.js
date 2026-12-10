'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const page = fs.readFileSync(process.argv[2], 'utf8');
const start = page.indexOf('function displayResolutionValue(name,value){');
const end = page.indexOf('function appendCalculationLedgerRows(rows){', start);
if (start < 0 || end < 0) throw Error('shipped Calculation Ledger renderer was not found');
class Element {
  constructor(tag) { this.tagName = tag.toUpperCase(); this.children = []; this.parentNode = null; this._text = ''; this.open = false; }
  get textContent() { return this._text + this.children.map(child => child.textContent).join(''); }
  set textContent(value) { this._text = String(value); this.replaceChildren(); }
  appendChild(child) { if (child.parentNode) child.remove(); this.children.push(child); child.parentNode = this; return child; }
  replaceChildren(...children) { for (const child of this.children) child.parentNode = null; this.children = []; for (const child of children) this.appendChild(child); }
  remove() { if (!this.parentNode) return; const parent = this.parentNode, index = parent.children.indexOf(this); if (index < 0) throw Error('invalid DOM ancestry'); parent.children.splice(index, 1); this.parentNode = null; }
}
const root = new Element('ol');
const context = vm.createContext({
  document: { createElement: tag => new Element(tag) },
  $: id => id === 'calculationLedger' ? root : null,
  formatMeters: value => Number(value).toFixed(2), formatSeconds: value => String(value),
  formatWholeSeconds: value => String(Math.round(value)),
  resolutionComponentLabel: value => value, resolutionFactLabel: value => value,
  resolutionDrawLabel: draw => `${draw.purpose}: ${draw.value}`,
  displayResolutionValue: value => JSON.stringify(value),
  Math, Number, String, Array, Object, JSON,
});
vm.runInContext(page.slice(start, end), context);
vm.runInContext(`calculationLedgerRows = [{time_seconds:3, actor:'Player', action:'Swing', target:'Tobe (Arena)', instrument:'Dagger', outcome:'hit', calculation:{status:'available',strategy:{attack:1,defense:0,timing:1,extra_damage:0},timing:{points:1,seconds_saved:1},duration_seconds:3,draws:[{purpose:'1d20',value:4}],native_facts:[{name:'distance',value:1.1790405405405404},{name:'resolution_parameters',value:[['base_attack_dc',15],['effective_attack_dc',15],['final_modified_attack_roll',5]]}],declaration_inputs:{actor_id:'player-id',target_id:'arena-target'},diagnostic_targets:[{id:'player-id',name:'Player',hp_before:22,hp_after:22},{id:'arena-target',name:'Tobe',hp_before:25,hp_after:24}],native_effects:[]}}]; drawCalculationLedgerRows(calculationLedgerRows);`, context);
if (root.children.length !== 1) throw Error(`expected one numbered Action row, got ${root.children.length}`);
const action = root.children[0], disclosure = action.children[0];
if (!disclosure || disclosure.tagName !== 'DETAILS' || !disclosure.children[0] || disclosure.children[0].tagName !== 'SUMMARY') throw Error('Action details are not grouped in an expandable disclosure');
if (!disclosure.children[0].textContent.startsWith('1. [t=3 s]')) throw Error(`summary numbering/time is wrong: ${disclosure.children[0].textContent}`);
if (!disclosure.children[0].textContent.includes('Tobe (Arena) using Dagger · hit for 1 point')) throw Error(`diagnostic target identity did not supply actual HP loss: ${disclosure.children[0].textContent}`);
const fields = disclosure.children[1];
if (!fields || fields.tagName !== 'PRE' || !fields.textContent.includes('Strategy: attack 1, defense 0, timing −1 s (1 point), extra damage 0')) throw Error('hierarchical Strategy detail is missing');
if (!fields.textContent.includes('Objective HP') || !fields.textContent.includes('Hit parameters:')) throw Error('objective HP or native resolution group is missing');
if (!fields.textContent.includes('Distance to target: 1.18 m') || !fields.textContent.includes('Objective HP — Tobe (Arena): 25 → 24')) throw Error('target distance or identity-keyed objective HP is wrong');
if (!fields.textContent.includes('Objective HP — Player: 22 → 22')) throw Error('actor objective HP was not independently identified');
if (!fields.textContent.split('\n').slice(1).every(line => !line || /^ {2,}/.test(line))) throw Error('ledger indentation is not hierarchical');
if (action.parentNode !== root || disclosure.parentNode !== action || fields.parentNode !== disclosure) throw Error('ledger detail parent-child structure is invalid');
disclosure.open = true;
if (!disclosure.open || root.children.length !== 1) throw Error('expanding the Action changed numbering or group structure');
if (fields.textContent.includes('{"')) throw Error('raw native dictionary leaked into the owner ledger');
const dcAlias = vm.runInContext(`calculationLedgerEntryText({action:'Swing',outcome:'miss',calculation:{status:'available',native_facts:[{name:'resolution_parameters',value:[['effective_attack_dc',15],['effective_difficulty',15]]}]}})`, context);
if (dcAlias.includes('Effective attack difficulty')) throw Error('equivalent effective DC aliases were both rendered');
const distinctDifficulty = vm.runInContext(`calculationLedgerEntryText({action:'Swing',outcome:'miss',calculation:{status:'available',native_facts:[{name:'resolution_parameters',value:[['effective_attack_dc',15],['effective_difficulty',12]]}]}})`, context);
if (!distinctDifficulty.includes('Effective attack difficulty (distinct native field): 12')) throw Error('distinct native attack difficulty was silently discarded or mislabeled');
console.log(JSON.stringify({ actionRows: 1, expandableDetails: true, oneNumberPerAction: true, objectiveFacts: true, hierarchicalFormatting: true, strictDomParenting: true }));
