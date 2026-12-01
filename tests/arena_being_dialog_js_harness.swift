import Foundation
import JavaScriptCore

guard CommandLine.arguments.count == 3 else {
    fputs("usage: arena_being_dialog_js_harness.swift PAGE_HTML ACTION_CATALOG_JSON\n", stderr)
    exit(2)
}
let html = (try? String(contentsOfFile: CommandLine.arguments[1], encoding: .utf8)) ?? ""
guard let start = html.range(of: "function renderEntities(s){"),
      let end = html.range(of: "\nfunction show(s){", range: start.lowerBound..<html.endIndex) else {
    fputs("shipped Being dialog code was not found\n", stderr)
    exit(2)
}
let shippedCode = String(html[start.lowerBound..<end.lowerBound])
let catalogData = try Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[2]))
let catalogJSON = String(data: catalogData, encoding: .utf8)!
let context = JSContext()!
context.exceptionHandler = { _, exception in
    fputs("JavaScript error: \(exception?.toString() ?? "unknown")\n", stderr)
}
let prelude = #"""
function __element(tag){return {tagName:tag.toUpperCase(),style:Object.create(null),children:[],dataset:Object.create(null),attrs:Object.create(null),listeners:Object.create(null),hidden:false,open:false,checked:false,disabled:false,value:'',textContent:'',appendChild(child){if(child.parentNode)child.parentNode.children=child.parentNode.children.filter(x=>x!==child);this.children.push(child);child.parentNode=this;return child},append(...items){for(const item of items)this.appendChild(item)},insertBefore(child,ref){if(ref!==null&&!this.children.includes(ref))throw new Error("Failed to execute 'insertBefore' on 'Node': The node before which the new node is to be inserted is not a child of this node.");if(child===ref)return child;let i=ref===null?this.children.length:this.children.indexOf(ref);if(child.parentNode){const parent=child.parentNode,old=parent.children.indexOf(child);if(old>=0)parent.children.splice(old,1);if(parent===this&&ref!==null&&old<i)i--;}this.children.splice(i,0,child);child.parentNode=this;return child},querySelectorAll(selector){const match=e=>selector==='.action-row[data-action-id]'?e.className==='action-row'&&!!e.dataset.actionId:selector==='.action-row'?e.className==='action-row':selector==='.action-category'?e.className==='action-category':selector==='.action-special-group'?e.className==='action-special-group':selector==='.action-catalog'?e.className==='action-catalog':false;const out=[];const walk=e=>{for(const c of e.children||[]){if(match(c))out.push(c);walk(c)}};walk(this);return out},querySelector(selector){return this.querySelectorAll(selector)[0]||null},setAttribute(name,value){this.attrs[name]=String(value)},getAttribute(name){return this.attrs[name]},get firstChild(){return this.children[0]},get lastChild(){return this.children[this.children.length-1]},addEventListener(name,fn){this.listeners[name]=fn},replaceChildren(...items){for(const child of this.children)child.parentNode=null;this.children=[];for(const item of items)this.appendChild(item)},remove(){if(this.parentNode){this.parentNode.children=this.parentNode.children.filter(x=>x!==this);this.parentNode=null}},focus(){},getBoundingClientRect(){return {left:0,top:0}}}}
var __body=__element('div'),__entities=__element('div'),__documentBody=__element('body');
var __elements=Object.create(null);var document={body:__documentBody,createElement:__element,getElementById:id=>id==='dialogBody'?__body:id==='entities'?__entities:(__elements[id]||(__elements[id]=__element('div')))};
var sessionStorage={values:Object.create(null),getItem(key){return Object.prototype.hasOwnProperty.call(this.values,key)?this.values[key]:null},setItem(key,value){this.values[key]=String(value)}};
function $(id){return document.getElementById(id)}
function appendFamilyIcon(){}
function conciseEntityLabel(entity){return entity.name||entity.type||'Object'}
var __inspected=null;function inspectEntity(handle){__inspected=handle}
var __dropHandle=null;function submitDrop(handle){__dropHandle=handle}
let currentView=null,mapView=null;
function __all(root,predicate,result=[]){if(predicate(root))result.push(root);for(const child of root.children||[])__all(child,predicate,result);return result}
function __assertTree(root){const seen=new Set();const walk=(node,parent)=>{if(parent&&node.parentNode!==parent)throw Error('DOM parentNode does not match containing child list');if(seen.has(node))throw Error('DOM child is attached more than once');seen.add(node);for(const child of node.children||[])walk(child,node)};walk(root,null)}
function beingActivitySuffix(activity){if(!activity)return '';const parts=[];if(Array.isArray(activity.actions)&&activity.actions.length)parts.push('Actions: '+activity.actions.join(', '));if(activity.movement_category)parts.push('Moving: '+activity.movement_category);return parts.length?' · '+parts.join(' · '):''}
function __text(root){return [root.textContent||'',...(root.children||[]).map(__text)].join(' ')}
"""#
context.evaluateScript(prelude)
context.evaluateScript("globalThis.__catalog = \(catalogJSON)")
context.evaluateScript(shippedCode)
context.evaluateScript("submitDrop = function(handle){globalThis.__dropHandle=handle}")
guard let hoverStart = html.range(of: "let mapBeingHoverHandle=null,mapBeingHoverTooltip=null;"),
      let hoverEnd = html.range(of: "let popupKind=null,popupTrigger=null;", range: hoverStart.lowerBound..<html.endIndex) else {
    fputs("shipped map hover code was not found\n", stderr)
    exit(2)
}
context.evaluateScript(String(html[hoverStart.lowerBound..<hoverEnd.lowerBound]))
if !html.contains("s.character.identity.display_name+beingActivitySuffix(s.player_apparent_activity)") {
    fputs("Being title does not include its current apparent activity projection\n", stderr)
    exit(2)
}
if !html.contains("position ('+formatMeters(p.x)+', '+formatMeters(p.y)+', '+formatMeters(p.z)+') m") ||
   !html.contains("formatMeters(s.movement_plan.remaining_distance_meters)+' m remaining") {
    fputs("Encounter positional readouts do not use one-decimal display formatting\n", stderr)
    exit(2)
}
if !html.contains("$('map').addEventListener('pointermove',updateMapBeingHover)") ||
   !html.contains("$('map').addEventListener('pointerleave',clearMapBeingHover)") {
    fputs("map marker hover and leave routes were not wired\n", stderr)
    exit(2)
}
let test = #"""
const identity={display_name:'Tobe (Arena)',native_type:'Human',race:'Human',age:24,age_category:'adult',class_levels:[],stature_inches:68.25,body_weight_pounds:160};
const character={identity,experience:{total:10000,initial_total:10000,class_allocation:[]},condition:{hit_points_current:10,hit_points_maximum:10,legacy_fatigue_level:0,physical_fatigue_reserves:null,posture:'standing',conditions:[]},anatomy:{status:'available',hands:[{name:'left hand',functional:true,occupancy:'empty'},{name:'right hand',functional:true,occupancy:'empty'}]},abilities:[{name:'STR',score:12}],skills:[{kind:'initial_ordinary',status:'available',skills:[]}],movement:{position_meters:{x:1.234,y:2.286,z:0},cell:{column:2,row:1},hex_facing:3,posture:'standing',selected_plan:null,speed_status:'native'},inventory:{status:'available',items:[],carried_weight_pounds:0,encumbrance_status:'No encumbrance'}};
const known=[{handle:'being-1',category:'being',name:'Tobe (Arena)',type:'Human',currently_observable:true,apparent_activity:{actions:['Grapple','Trip'],movement_category:'Hustle'}},{handle:'object-1',category:'object',name:'Dagger',type:'Dagger',currently_observable:true}];
renderCharacterSheet(character,__catalog,'Actions for Tobe (Arena)',true,known,{source:'test NPC profile'});__assertTree(__body);
const sections=__body.children.filter(e=>e.className==='being-section');
const delayRow=__all(sections[6],e=>e.className==='action-row'&&e.dataset.actionId==='delay')[0];if(!delayRow||sections[6].children[1].children[0]!==delayRow)throw Error('Delay is not first and standalone in IX. Actions: '+sections[6].children[1].children.map(e=>e.dataset.actionId||e.className||e.tagName).join('|'));if(!__text(delayRow).includes('Delay (1 s)')||!__text(delayRow).includes('Wait for one second.')||!__text(delayRow).includes('Defense allocation'))throw Error('Delay label, caption, or defensive allocation is unclear');
const targetSelector=__all(sections[6],e=>e.id==='actionTarget')[0];if(!targetSelector||targetSelector.children.length!==3||targetSelector.children[0].textContent!=='No target')throw Error('Action target selector omitted the no-target choice or perceived targets');

const expected=['I. Position and Movement','II. Identity, Experience and Condition','III. Abilities and Skills','V. Equipment and Objects','VI. Action program','VII. Generated NPC specification (cheating)','IX. Actions'];
if(sections.length!==7||sections.map(e=>e.children[0].textContent).join('|')!==expected.join('|'))throw Error('Being dialog does not have the seven required full-width sections in order');
if(sections[5].open!==false||!__text(sections[5]).includes('test NPC profile')||!__text(sections[5]).includes('Immutable generation-time source record'))throw Error('generated NPC specification content, information boundary, or default collapse is wrong');
if(__text(sections[4]).includes('Compose an ordered native Action program')||!__text(sections[4]).includes('Add component')||!__text(sections[4]).includes('Submit native program'))throw Error('Action program title or existing composer content is wrong: '+__text(sections[5]));
const firstGrid=__all(sections[1],e=>e.className==='being-section-grid')[0];
if(firstGrid.children.length!==2||firstGrid.children[0].children.map(e=>e.children[0].textContent).join(',')!=='Identity,Experience'||firstGrid.children[1].children.map(e=>e.children[0].textContent).join(',')!=='Hands,Condition')throw Error('Identity/Experience/Hands/Condition column order is wrong');
const skillGrid=__all(sections[2],e=>e.className==='being-section-grid')[0];if(skillGrid.children[0].children[0].children[0].textContent!=='Abilities'||skillGrid.children[1].children[0].children[0].textContent!=='Skills')throw Error('Abilities/Skills columns are wrong');
const movementText=__text(sections[0]);if(!movementText.includes('(1.2, 2.3, 0.0) m'))throw Error('Being position was not displayed to 0.1 m');
if(character.movement.position_meters.x!==1.234)throw Error('presentation rounded authoritative position');
const equipmentGrid=sections[3].children[1].children[0];if(equipmentGrid.children.length!==3||equipmentGrid.children[0].children[0].children[0].textContent!=='Carried Equipment'||equipmentGrid.children[1].children[0].children[0].textContent!=='Other Objects'||equipmentGrid.children[2].className!=='sheet-weight-total')throw Error('Equipment/Object columns or spanning weight row are wrong');
const catalogRoot=__all(sections[6],e=>e.className==='action-catalog')[0],categories=__all(catalogRoot,e=>e.className==='action-category');
const groupNames=categories.map(e=>e.children[0].textContent);
if(categories.some(e=>e.tagName!=='DETAILS'))throw Error('Action groups are not native collapsible details');if(groupNames.join('|')!=='Direct attacks|Special attacks|Missile weapons|Armed defenses|Unarmed and general defenses|Being and Object manipulation|Movement and positioning|Equipment handling and preparation|Perception')throw Error('Action categories are incomplete or out of order: '+groupNames.join('|'));
const rows=__all(__body,e=>e.className==='action-row');if(rows.length!==67||new Set(rows.filter(e=>e.dataset.actionId).map(e=>e.dataset.actionId)).size!==65)throw Error('canonical Action ids are missing or duplicated');const initiallyVisible=rows.filter(e=>!e.hidden);if(initiallyVisible.length!==5||categories.filter(e=>!e.hidden).map(e=>e.children[0].textContent).join('|')!=='Direct attacks')throw Error('actionable filtering hid available rows or changed category order');
const expectedIds=['delay','run','move','swing-at-being','thrust-at-being','two-handed-swing-at-being','two-handed-thrust-at-being','swing-at-object','thrust-at-object','two-handed-swing-at-object','two-handed-thrust-at-object','shield-bash','break-weapon-armed','break-weapon-unarmed','stun','subdue','coup-de-grace','disarm-armed','disarm-unarmed','shoot-object','shoot-fixed-location','throw','nock','span-crossbow','load-crossbow','block','parry','feint-armed','parry-unarmed','feint-unarmed','dodge','yield','deflect','touch','grab-being','grab-object','grapple','grapple-escape','break-hold','pin-from-above','pin-from-below','reverse','takedown','trip','wrest','pull','release-grip','charge','bull-rush','overrun','end-run','change-facing','change-posture','pick-up','draw','ready-object','drop','regrip','don-shield','remove-shield','plant-tower-shield','orient-tower-shield','spot','listen','search'];if(new Set(rows.filter(e=>e.dataset.actionId).map(e=>e.dataset.actionId)).size!==65||expectedIds.some(id=>!rows.some(e=>e.dataset.actionId===id)))throw Error('canonical Action ids are missing or duplicated');
const position=rows.findIndex(e=>e.dataset.actionId==='delay'),run=rows.findIndex(e=>e.dataset.actionId==='run'),move=rows.findIndex(e=>e.dataset.actionId==='move');
if(position<0||run<0||move<0)throw Error('Delay/Run/Move controls were not preserved');if(!__text(sections[0]).includes('Run')||!__text(sections[0]).includes('Move'))throw Error('Run and Move were not relocated to Position and Movement');if(__text(sections[6].children[1]).includes('General Actions'))throw Error('obsolete General Actions group remains');
const rowText=id=>__text(rows.find(e=>e.dataset.actionId===id));if(!rowText('swing-at-being').includes('Target: selected Being')||!rowText('deflect').includes('Defensive preparation or response')||!rowText('pick-up').includes('Equipment / possession management')||!rowText('search').includes('Perception Action'))throw Error('Action target and purpose categories are not clearly distinguished');
const labels=rows.filter(e=>['delay','run','move'].includes(e.dataset.actionId)).map(__text).join(' ');if(!labels.includes('does not target the selected Being'))throw Error('general Actions are described as targeting the selected Being');
if(__text(__body).includes('HIDDEN-OBJECTIVE-SENTINEL'))throw Error('hidden objective information reached the Being dialog');
const checkbox=__all(catalogRoot,e=>e.tagName==='INPUT')[0];checkbox.checked=false;checkbox.listeners.change();
if(rows.some(e=>e.hidden))throw Error('Action group filter did not unhide rows');
const expand=__all(__body,e=>e.tagName==='BUTTON'&&e.textContent==='Expand all')[0];expand.listeners.click();__assertTree(__body);if(sections.some(e=>!e.open)||categories.some(e=>!e.open))throw Error('Expand all did not open principal sections and nested Action groups');
const collapse=__all(__body,e=>e.tagName==='BUTTON'&&e.textContent==='Collapse all')[0];collapse.listeners.click();__assertTree(__body);if(sections.some(e=>e.open)||categories.some(e=>e.open))throw Error('Collapse all did not close principal sections and nested Action groups');
if(Object.keys(sessionStorage.values).filter(k=>k.startsWith(BEING_SECTION_STORAGE_PREFIX)).length!==7)throw Error('section expansion preference was not stored for this session');renderCharacterSheet(character,__catalog,'Actions for Tobe (Arena)',true,known,{source:'test NPC profile'});__assertTree(__body);const restoredSections=__body.children.filter(e=>e.className==='being-section');if(restoredSections.length!==7||restoredSections.some(e=>e.open))throw Error('browser-session section expansion preferences were not restored');const restoredCategories=__all(__body,e=>e.className==='action-category');if(restoredCategories.length!==9||restoredCategories.some(e=>e.open))throw Error('browser-session Action group preferences were not restored: '+restoredCategories.length+' '+restoredCategories.map(e=>e.open).join(','));
renderCharacterSheet(character,__catalog,'Your Actions targeting Tobe (Arena)',false,known,{source:'test NPC profile'});__assertTree(__body);const targetPanel=__body.children.find(e=>e.className==='player-target-actions'),targetSections=__body.children.filter(e=>e.className==='being-section'),targetActionSection=targetSections.find(e=>e.dataset.section==='actions');if(!targetPanel||__body.children.indexOf(targetPanel)!==__body.children.indexOf(targetActionSection)-1||!__text(targetPanel).includes('Your Actions targeting Tobe (Arena)'))throw Error('player targeting Actions do not immediately precede the inspected Being Actions');if(!__text(targetActionSection).includes('No current Action or movement category is represented by this observer evidence.'))throw Error('target Being Actions section does not distinguish the observer projection');
renderActionSelector({entries:[{action_id:'drop',name:'Drop',status:'available',reason:'Choose held Object',drop_options:[{handle:'held-dagger',name:'Dagger',hand:'right hand'},{handle:'held-rock',name:'Rock',hand:'left hand'}]}],controls:[]},null,__body,false,false);__assertTree(__body);const dropChoice=__all(__body,e=>e.tagName==='SELECT'&&e.attrs['aria-label']==='Held Object to Drop')[0],dropButton=__all(__body,e=>e.tagName==='BUTTON'&&e.id==='actionDrop')[0];if(!dropChoice||!dropButton)throw Error('available Drop did not offer held Objects in its Action selector');dropChoice.value='held-rock';dropButton.listeners.click();if(__dropHandle!=='held-rock')throw Error('Drop did not submit the selected held Object handle');
renderEntities({entities:[known[0]]});const beingButton=__all(__entities,e=>e.className==='entity-being')[0];beingButton.listeners.pointerenter();const tooltip=__all(beingButton,e=>e.getAttribute?e.getAttribute('role')==='tooltip':e.attrs.role==='tooltip')[0];if(!tooltip||tooltip.textContent!=='Tobe (Arena) · Human · Actions: Grapple, Trip · Moving: Hustle')throw Error('Being hover did not expose minimal observer-known identity');beingButton.listeners.pointerleave();if(__all(beingButton,e=>e.attrs&&e.attrs.role==='tooltip').length)throw Error('Being hover information persisted after pointer leave');beingButton.listeners.click();if(__inspected!=='being-1')throw Error('click no longer opens Being inspection');
currentView={entities:[{...known[0],position_meters:{x:10,y:10}}]};mapView={toX:x=>x,toY:y=>y};updateMapBeingHover({clientX:10,clientY:10});if(__documentBody.children.length!==1||__documentBody.children[0].textContent!=='Tobe (Arena) · Human · Actions: Grapple, Trip · Moving: Hustle')throw Error('map Being marker hover did not show observer-known identity');updateMapBeingHover({clientX:50,clientY:50});if(__documentBody.children.length!==0)throw Error('map hover information persisted after leaving the Being marker');
const unknown={...known[0],currently_observable:false,apparent_activity:{actions:['Hidden intent'],movement_category:'stationary'}};if(beingActivityText(unknown)!=='')throw Error('last-known evidence disclosed current activity');if(formatMeters(1.234)!=='1.2')throw Error('positional readout precision is incorrect');renderObservationHistory({state:'active',observation_history:[{name:'Sample',present_state:'present',currently_observable:true,time_seconds:0,position_meters:{x:1.234,y:2.286,z:0},observed_motion_interval:null}]});if(!__text(__elements.observationHistory.children[0]).includes('(1.2, 2.3, 0.0) m'))throw Error('observation-history position was not rounded for display');popupKind='character';renderPopup({character,action_catalog:__catalog,entities:known,player_apparent_activity:{actions:['Run'],movement_category:'Jog'}});__assertTree(__body);if(!$('dialogTitle').textContent.includes('Actions: Run'))throw Error('character popup did not render its current observer activity');renderPopup({character:{...character,identity:{...identity,display_name:'Second Encounter Being'}},action_catalog:__catalog,entities:[],player_apparent_activity:{actions:['Search']}});__assertTree(__body);if(!__text(__body).includes('Second Encounter Being')||__text(__body).includes('Tobe (Arena)'))throw Error('successive Encounter popup render retained stale Being content');popupKind='entity';renderPopup({selected_entity:{category:'object',handle:'object-1',name:'Rock',type:'Rock',present_state:'ground',position_meters:{x:1.234,y:2.286,z:0},currently_observable:true,cell:{column:1,row:2}},action_catalog:{entries:[],controls:[]},entities:[]});if(!__text(__body).includes('Position: (1.2, 2.3, 0.0) m'))throw Error('Object inspector position was not rounded for display');globalThis.__result=JSON.stringify({sections:sections.map(e=>e.children[0].textContent),categoryCount:categories.length,canonicalRows:rows.filter(e=>e.dataset.actionId).length,position:'1.2, 2.3, 0.0',tooltipRemoved:true,mapTooltipRemoved:true,clickPreserved:true,dropTarget:__dropHandle});
"""#
context.evaluateScript(test)
if let exception = context.exception?.toString(), !exception.isEmpty {
    fputs("Being dialog JavaScript harness failed: \(exception)\n", stderr)
    exit(1)
}
print(context.globalObject?.forProperty("__result")?.toString() ?? "{}")
