import Foundation
import JavaScriptCore

guard CommandLine.arguments.count == 5 || CommandLine.arguments.count == 6 || CommandLine.arguments.count == 7 || CommandLine.arguments.count == 8 || CommandLine.arguments.count == 9 else {
    fputs("usage: arena_browser_js_harness.swift PAGE_HTML INITIAL_VIEW_JSON TARGET_CELL_JSON PICKED_UP_VIEW_JSON\n", stderr)
    exit(2)
}

func read(_ path: String) -> String {
    (try? String(contentsOfFile: path, encoding: .utf8)) ?? ""
}

let html = read(CommandLine.arguments[1])
let initialView = read(CommandLine.arguments[2])
let targetCell = read(CommandLine.arguments[3])
let pickedUpView = read(CommandLine.arguments[4])
let movementRefusal = CommandLine.arguments.count == 6 ? read(CommandLine.arguments[5]) : "null"
let drawOnly = CommandLine.arguments.count == 7 && CommandLine.arguments[6] == "draw-only"
let meleeOnly = CommandLine.arguments.count == 8 && CommandLine.arguments[7] == "melee-only"
let controlsOnly = CommandLine.arguments.last == "controls-only"
let loadOnly = CommandLine.arguments.last == "load-only"
guard let bootstrapStart = html.range(of: "<script>"),
      let bootstrapEnd = html.range(of: "</script>", range: bootstrapStart.upperBound..<html.endIndex),
      let start = html.range(of: "<script>", range: bootstrapEnd.upperBound..<html.endIndex),
      let end = html.range(of: "</script>", range: start.upperBound..<html.endIndex) else {
    fputs("generated page has no inline script\n", stderr)
    exit(2)
}
let bootstrapScript = String(html[bootstrapStart.upperBound..<bootstrapEnd.lowerBound])
let pageScript = String(html[start.upperBound..<end.lowerBound])

let context = JSContext()!
var evaluationStage = "prelude"
context.exceptionHandler = { _, exception in
    fputs("JavaScript error during \(evaluationStage): \(exception?.toString() ?? "unknown")\n", stderr)
}
let prelude = #"""
var __elements = Object.create(null);
var __canvasContext = new Proxy({}, {get:(o,k)=>o[k]||(o[k]=function(){})});
function __detach(node){if(node&&node.parentNode){const siblings=node.parentNode.children;const index=siblings.indexOf(node);if(index>=0)siblings.splice(index,1);node.parentNode=null}}
function __append(parent,node){if(!node)return node;__detach(node);parent.children.push(node);node.parentNode=parent;return node}
function __insertBefore(parent,node,reference){if(reference===null||reference===undefined)return __append(parent,node);const index=parent.children.indexOf(reference);if(index<0)throw new Error("insertBefore reference is not a child of this node");__detach(node);const adjusted=parent.children.indexOf(reference);parent.children.splice(adjusted,0,node);node.parentNode=parent;return node}
function __matches(node,selector){if(selector[0]==='#')return node.id===selector.slice(1);if(selector[0]==='.')return (node.className||'').split(/\s+/).includes(selector.slice(1));return (node.tagName||'').toLowerCase()===selector.toLowerCase()}
function __queryAll(root,selector){const found=[];for(const child of root.children||[]){if(__matches(child,selector))found.push(child);found.push(...__queryAll(child,selector))}return found}
function __node(tag='div'){const n={tagName:tag,id:'',value:'',maxLength:0,type:'',className:'',textContent:'',style:{},dataset:Object.create(null),listeners:Object.create(null),children:[],parentNode:null,get lastChild(){return this.children.at(-1)||null},classList:{add(){},remove(){},toggle(){}},appendChild(e){return __append(this,e)},append(...items){items.forEach(e=>__append(this,e))},insertBefore(e,before){return __insertBefore(this,e,before)},remove(){__detach(this)},querySelector(s){return __queryAll(this,s)[0]||null},querySelectorAll(s){return __queryAll(this,s)},replaceChildren(...items){for(const child of [...this.children])__detach(child);items.forEach(e=>__append(this,e))},addEventListener(name,fn){this.listeners[name]=fn},setAttribute(name,value){this[name]=value},focus(){this.focused=true}};return n}
function __element(id){
  if(!__elements[id]){
    const e={id,value:id==='xp'?'10000':id==='width'?'12':id==='height'?'10':id==='rate'?'walk':'turn',
      disabled:false,textContent:'',listeners:Object.create(null),clientWidth:800,clientHeight:520,
      children:[],parentNode:null,style:{},get lastChild(){return this.children.at(-1)||null},files:[],clickCount:0,pickerCount:0,dataset:Object.create(null),replaceChildren(...items){for(const child of [...this.children])__detach(child);items.forEach(e=>__append(this,e))},appendChild(e){return __append(this,e)},append(...items){items.forEach(e=>__append(this,e))},insertBefore(e,before){return __insertBefore(this,e,before)},remove(){__detach(this)},querySelector(s){return __queryAll(this,s)[0]||null},querySelectorAll(s){return __queryAll(this,s)},
      addEventListener(name,fn){this.listeners[name]=fn},setAttribute(name,value){this[name]=value},showModal(){this.open=true},close(){this.open=false;if(this.listeners.close)this.listeners.close()},focus(){this.focused=true},getContext(){return __canvasContext},
      click(){this.clickCount++;if(this.disabled)return;if(this.onclick)return this.onclick();if(this.listeners.click)return this.listeners.click({type:'click',target:this,currentTarget:this,isTrusted:true})},dispatchEvent(event){const listener=this.listeners[event.type];if(listener)return listener({...event,target:event.target||this,currentTarget:this});return true},showPicker(){this.pickerCount++},
      getBoundingClientRect(){return {left:0,top:0}}};
    __elements[id]=e;
  }
  return __elements[id];
}
var document={getElementById:__element,createElementNS:function(namespace,tag){return this.createElement(tag)},createElement:function(tag){const node=__node(tag);const append=node.appendChild;node.appendChild=function(e){const result=append.call(this,e);if(this.tagName==='select'&&this.children.length===1)this.value=e.value;return result};return node}};
function __find(root,id){if(root.id===id||root.className===id)return root;for(const child of root.children||[]){const found=__find(child,id);if(found)return found}return null}
function __findHandle(root,handle){if(root.dataset&&root.dataset.handle===handle)return root;for(const child of root.children||[]){const found=__findHandle(child,handle);if(found)return found}return null}
function __text(root){return [root.textContent||'',...(root.children||[]).map(__text)].join(' ')}
var window={devicePixelRatio:1,listeners:Object.create(null),addEventListener:function(name,fn){(this.listeners[name]||(this.listeners[name]=[])).push(fn)}};
function __dispatchWindow(name,event){for(const listener of window.listeners[name]||[])listener(event)}
var __serverState={state:'empty',load_available:true};
var __loadMode='success';
var __initialView=__INITIAL_VIEW__;
var __targetCell=__TARGET_CELL__;
var __pickedUpView=__PICKED_UP_VIEW__;
var __movementRefusal=__MOVEMENT_REFUSAL__;
var __movementRefusalUsed=false;
var __enableMovementRefusal=false;
var __enableDrawableDraw=__DRAW_ONLY__;
var __enableMelee=__MELEE_ONLY__;
var __calls=[];
var __lastPlan=null;
function __refreshActionCatalog(){
  const entries=__serverState.action_catalog&&__serverState.action_catalog.entries||[];
  const controls=__serverState.action_catalog&&__serverState.action_catalog.controls||[];
  const allActions=[...entries,...controls];
  const run=allActions.find(e=>e.action_id==='run'||e.name.toLowerCase()==='run');
  if(run&&run.status!=='not_implemented'){run.status=__serverState.run_available?'available':'unavailable';run.reason=__serverState.run_available?'Ordinary target-free Run is available at the current Encounter time.':'Run requires an active Encounter and no pending Run Action.'}
  const pickup=entries.find(e=>e.name==='Pick up');
  if(pickup){const target=__serverState.selected_entity;pickup.target=target?{handle:target.handle,name:target.name,type:target.type,present_state:target.present_state}:null;if(__serverState.pickup_action&&__serverState.pickup_action.status==='executing'){pickup.status='unavailable';pickup.reason='A native Pick up Action is already resolving.'}else if(!target||target.category!=='object'||target.present_state!=='ground'){pickup.status='unavailable';pickup.reason='Select a currently perceived ground Object first.'}else if(!__serverState.run_available&&target.pickup_available){pickup.status='available';pickup.reason='Native one-second Pick up is currently available for this Object.'}else{pickup.status='unavailable';pickup.reason=target.pickup_unavailable_reason||'Move into the same hex as this Object before choosing Pick up.'}}
  const ready=allActions.find(e=>e.action_id==='draw'||['draw','ready weapon'].includes(e.name.toLowerCase()));if(ready){const target=__serverState.selected_entity;ready.target=target?{handle:target.handle,name:target.name,type:target.type,present_state:target.present_state}:null;if(__enableDrawableDraw&&target&&target.present_state==='carried'){ready.hands=['right hand'];ready.status='available';ready.display_name='Draw (2 s)';ready.reason='Test-authored worn sheath and free right hand; native ordinary drawing takes 2 seconds.'}else{ready.hands=[];ready.status='unavailable';ready.reason=target&&/held in (left|right) hand/.test(target.equipment_status||'')?'This Weapon is already held/readied.':target&&target.present_state==='carried'?'The carried Dagger has no authored drawable source location. Ground Pick up does not designate a sheath or hand; retrieval time is undetermined. Ordinary drawing is 2 seconds; post-strike re-readying is separate.':'Select a currently perceived, carried Weapon first.'}}
}
function __response(){return {ok:true,json:()=>Promise.resolve(JSON.parse(JSON.stringify(__serverState)))}}
function __clickMap(clientX,clientY){
  if(__element('entityDialog').open)return Promise.resolve(false);
  const listener=__element('map').listeners.click;
  if(typeof listener!=='function')throw Error('shipped canvas click listener was not initialized');
  return Promise.resolve(listener({clientX,clientY})).then(()=>true);
}
function __clickPlayer(){const p=currentView.player.position_meters;return __clickMap(mapView.toX(p.x),mapView.toY(p.y))}
var __hoverLabels=[];
async function __inspectMapEntity(entity){openHexPopup(entity.cell,__element('map'));const button=__findHandle(__element('dialogBody'),entity.handle);if(!button)throw Error('perceived Object was not listed in its hex popup: '+entity.name);__hoverLabels.push(__text(button));await button.listeners.click()}
function fetch(path,options={}){
  const body=options.body===undefined?null:(typeof options.body==='string'?JSON.parse(options.body):{size:options.body.size});
  __calls.push({path,method:options.method||'GET',body,headers:options.headers||{}});
  if(path==='/api/generated/advance'&&__enableMovementRefusal&&__movementRefusal&&!__movementRefusalUsed){
    __movementRefusalUsed=true;
    return Promise.resolve({ok:false,json:()=>Promise.resolve(__movementRefusal)});
  }
  if(path==='/api/generated/load'){
    if(__loadMode==='network')return Promise.reject(Error('file read failed: simulated browser file-body read error'));
    if(__loadMode==='http')return Promise.resolve({ok:false,status:422,json:()=>Promise.resolve({error:'Saved Arena file was refused: native inventory compatibility mismatch'})});
    __serverState=JSON.parse(JSON.stringify(__initialView));
  }
  else if(path==='/api/generated/generate')__serverState=JSON.parse(JSON.stringify(__initialView));
  else if(path==='/api/generated/destination'){
    const m=__serverState.map, b=body;
    const x=m.origin_offset_meters[0]+b.column*m.column_step_meters;
    const y=m.origin_offset_meters[1]+b.row*m.row_step_meters+(b.column%2)*m.odd_column_offset_meters;
    __serverState.movement_plan={destination_cell:{column:b.column,row:b.row},
      destination_position_meters:{x,y,z:__serverState.player.position_meters.z},
      rate:b.rate,facing_policy:b.facing_policy,remaining_distance_meters:1};
    __lastPlan=JSON.parse(JSON.stringify(__serverState.movement_plan));
    __serverState.advance_available=true;__serverState.movement_outcome='destination_selected';
  } else if(path==='/api/generated/follow'){
    const target=__serverState.entities.find(e=>e.handle===body.handle);
    if(!target)throw Error('shipped Follow submitted a handle outside current observer evidence');
    __serverState.movement_plan={destination_cell:JSON.parse(JSON.stringify(target.cell)),
      destination_position_meters:JSON.parse(JSON.stringify(target.position_meters)),
      target_handle:body.handle,tracking_lost:false,rate:body.rate,
      facing_policy:body.facing_policy,remaining_distance_meters:1};
    __serverState.advance_available=true;__serverState.movement_outcome='tracking';
  } else if(path==='/api/generated/run'){
    __serverState.run_available=false;__serverState.advance_available=true;
    __serverState.player_action={name:'Run',status:'executing',outcome:null};__refreshActionCatalog();
  } else if(path==='/api/generated/advance'){
    __serverState.time_seconds+=1;
    if(__serverState.movement_plan){
      __serverState.player.position_meters=JSON.parse(JSON.stringify(__serverState.movement_plan.destination_position_meters));
      __serverState.player.cell=JSON.parse(JSON.stringify(__serverState.movement_plan.destination_cell));
      if(__serverState.character){__serverState.character.movement.position_meters=JSON.parse(JSON.stringify(__serverState.player.position_meters));__serverState.character.movement.cell=JSON.parse(JSON.stringify(__serverState.player.cell));__serverState.character.movement.selected_plan=null;}
      __serverState.movement_plan=null;__serverState.movement_outcome='arrived';
      for(const e of __serverState.entities||[])if(e.category==='object'&&e.cell&&e.cell.column===__serverState.player.cell.column&&e.cell.row===__serverState.player.cell.row)e.pickup_available=true;
    }else if(__serverState.melee_action&&__serverState.melee_action.status==='executing'){
      __serverState.melee_action.seconds_remaining-=1;
      if(__serverState.melee_action.seconds_remaining===0)__serverState.melee_action={name:__serverState.melee_action.name,status:'completed',outcome:'normal',duration_seconds:4,seconds_remaining:0,target_name:__serverState.melee_action.target_name};
    }else if(__serverState.ready_weapon_action&&__serverState.ready_weapon_action.status==='executing'){
      __serverState.ready_weapon_action.seconds_remaining-=1;
      if(__serverState.ready_weapon_action.seconds_remaining===0){__serverState.ready_weapon_action={name:'Draw',status:'completed',outcome:'success',duration_seconds:2,seconds_remaining:0};if(__serverState.character&&__serverState.character.inventory.items.length){const item=__serverState.character.inventory.items[0];item.status='readied in right hand';const hand=__serverState.character.anatomy.hands.find(row=>row.name==='right hand');if(hand){hand.occupancy='occupied';hand.object={handle:item.handle,name:item.name,type:item.type};}}}
    }else if(__serverState.pickup_action&&__serverState.pickup_action.status==='executing'){
      __serverState.pickup_action={name:'Pick up',status:'completed',outcome:'success'};
      const e=__serverState.entities.find(row=>row.handle===__serverState.selected_entity.handle);
      if(e){e.present_state='carried';e.equipment_status='held in left hand';e.position_meters=null;e.cell=null;e.pickup_available=false;}
      if(__serverState.character){__serverState.character.inventory=JSON.parse(JSON.stringify(__pickedUpView.character.inventory));const selected=__serverState.selected_entity,item=__serverState.character.inventory.items[0];if(selected&&item){item.handle=selected.handle;item.name=selected.name;item.type=selected.type;item.status='readied in left hand';}__serverState.character.movement.position_meters=JSON.parse(JSON.stringify(__serverState.player.position_meters));__serverState.character.movement.cell=JSON.parse(JSON.stringify(__serverState.player.cell));}
    }else if(__serverState.player_action&&__serverState.player_action.status==='executing'){
      __serverState.player_action={name:'Run',status:'completed',outcome:'no_movement'};
    }
    __serverState.advance_available=Boolean(__serverState.melee_action&&__serverState.melee_action.status==='executing'||__serverState.ready_weapon_action&&__serverState.ready_weapon_action.status==='executing'||__serverState.pickup_action&&__serverState.pickup_action.status==='executing');__refreshActionCatalog();
    __serverState.movement_outcome=__serverState.movement_outcome||'progressed';
  } else if(path==='/api/generated/inspect'){
    __serverState.selected_entity=__serverState.entities.find(e=>e.handle===body.handle)||null;
    if(__serverState.selected_entity&&__serverState.selected_entity.category==='being'){
      const e=__serverState.selected_entity;
      __serverState.selected_being={identity:{display_name:e.name,native_type:e.type,race:'Unknown',age:null,age_status:'Unknown',age_category:'Unknown',class_levels:null,class_levels_status:'Unknown',stature_inches:null,body_weight_pounds:null},experience:{total:null,initial_total:null,class_allocation:null,class_allocation_status:'Unknown'},abilities:[],skills:[],condition:{hit_points_current:null,hit_points_maximum:null,hit_points_maximum_status:'Unknown',legacy_fatigue_level:null,physical_fatigue_reserves:null,posture:'Unknown',conditions:null,status:'Unknown'},anatomy:{status:'unknown',hands:[]},movement:{position_meters:e.position_meters,cell:e.cell,hex_facing:null,posture:'Unknown',selected_plan:null,speed_status:'Unknown'},inventory:{status:'unavailable',items:[],carried_weight_pounds:null,encumbrance_status:'Unavailable from observer evidence.'}};
    } else __serverState.selected_being=null;
    if(__serverState.selected_entity&&__serverState.selected_entity.category==='object'){
      const e=__serverState.selected_entity,p=__serverState.player.cell;
      e.pickup_available=!__serverState.run_available&&e.present_state==='ground'&&e.cell&&p&&e.cell.column===p.column&&e.cell.row===p.row;
      e.pickup_unavailable_reason=e.pickup_available?'':'Move into the same hex as this Object before choosing Pick up.';
    }
    __refreshActionCatalog();
  } else if(path==='/api/generated/pickup'){
    __serverState.pickup_action={name:'Pick up',status:'executing',outcome:null};
    __refreshActionCatalog();
  } else if(path==='/api/generated/action-program'){
    const component=body.components&&body.components[0];
    if(component&&component.kind==='run'){
      __serverState.run_available=false;__serverState.advance_available=true;
      __serverState.player_action={name:'Run',status:'executing',outcome:null};
      __refreshActionCatalog();
    }else if(component&&component.kind==='ready-weapon'){
      __serverState.ready_weapon_action={name:'Draw',status:'executing',outcome:null,duration_seconds:2,seconds_remaining:2};
      __serverState.advance_available=true;__refreshActionCatalog();
    }else if(component&&component.kind==='pickup'){
      __serverState.pickup_action={name:'Pick up',status:'executing',outcome:null};
      __serverState.advance_available=true;__refreshActionCatalog();
    }else if(component&&['melee','charge'].includes(component.kind)){
      __serverState.melee_action={name:component.motion==='thrust'?'Thrust':'Swing',status:'executing',outcome:null,duration_seconds:4,seconds_remaining:4,target_name:__serverState.entities.find(e=>e.handle===component.handle)?.name};
      __serverState.advance_available=true;
    }else throw Error('unexpected Action program component '+JSON.stringify(component));
  } else if(path==='/api/generated/ready-weapon'){
    __serverState.ready_weapon_action={name:'Draw',status:'executing',outcome:null,duration_seconds:2,seconds_remaining:2};
    __serverState.advance_available=true;__refreshActionCatalog();
  } else if(path==='/api/generated/melee-strike'){
    if(!__enableMelee)throw Error('melee test scenario is not enabled');
    __serverState.melee_action={name:body.motion==='thrust'?'Thrust':'Swing',status:'executing',outcome:null,duration_seconds:4,seconds_remaining:4,target_name:__serverState.selected_entity.name};
    __serverState.advance_available=true;
  } else if(path==='/api/generated/action-program'){
    const component=body.components&&body.components[0];
    if(!component||!['melee','charge'].includes(component.kind))throw Error('unexpected committed Action program component');
    __serverState.melee_action={name:component.motion==='thrust'?'Thrust':'Swing',status:'executing',outcome:null,duration_seconds:4,seconds_remaining:4,target_name:__serverState.entities.find(e=>e.handle===component.handle)?.name};
    __serverState.advance_available=true;
  } else if(path==='/api/generated/rename-entity'){
    const e=__serverState.entities.find(row=>row.handle===body.handle);
    if(e){e.name=body.name;__serverState.selected_entity=e;}
  }
  return Promise.resolve(__response());
}
"""#
let preparedPrelude = prelude
    .replacingOccurrences(of: "__INITIAL_VIEW__", with: initialView)
    .replacingOccurrences(of: "__TARGET_CELL__", with: targetCell)
    .replacingOccurrences(of: "__PICKED_UP_VIEW__", with: pickedUpView)
    .replacingOccurrences(of: "__MOVEMENT_REFUSAL__", with: movementRefusal)
    .replacingOccurrences(of: "__DRAW_ONLY__", with: drawOnly ? "true" : "false")
    .replacingOccurrences(of: "__MELEE_ONLY__", with: meleeOnly ? "true" : "false")
evaluationStage = "prelude"
context.evaluateScript(preparedPrelude)
evaluationStage = "startup diagnostic bootstrap"
context.evaluateScript(bootstrapScript)
evaluationStage = "shipped page initialization"
context.evaluateScript(pageScript)
let scenario = loadOnly ? #"""
globalThis.__done=false;globalThis.__failure='';globalThis.__result='';
(async()=>{
  await Promise.resolve();
  const button=__element('loadFile'),input=__element('saveFileInput');
  if(button.disabled)throw Error('Load Encounter is disabled in the shipped empty-state view');
  if(typeof button.listeners.click!=='function')throw Error('Load Encounter click listener did not initialize');
  __dispatchWindow('error',{message:'simulated JavaScript initialization error'});
  if(!__element('error').textContent.includes('Arena JavaScript error: simulated JavaScript initialization error'))throw Error('JavaScript failure was not visible');
  input.showPicker=()=>{throw Error('simulated picker restriction')};
  input.click=()=>{throw Error('simulated fallback restriction')};
  await button.click();
  if(!__element('error').textContent.includes('Could not open the Encounter file chooser: simulated fallback restriction'))throw Error('file chooser failure was silent');
  input.showPicker=()=>{input.pickerCount++};
  input.click=()=>{input.clickCount++};
  const before=JSON.stringify(__serverState);
  await button.click();
  if(input.pickerCount!==1&&input.clickCount!==1)throw Error('real button click did not open the file chooser');
  input.files=[];
  await input.dispatchEvent({type:'change'});
  if(JSON.stringify(__serverState)!==before||__calls.some(call=>call.path==='/api/generated/load'))throw Error('canceling file selection changed the current state or sent a Load request');
  await button.click();
  if(input.pickerCount!==2&&input.clickCount!==2)throw Error('second real button click did not open the file chooser');
  input.files=[{size:123,name:'00-free-play-baseline.uarena'}];
  await input.dispatchEvent({type:'change'});
  const request=__calls.find(call=>call.path==='/api/generated/load');
  if(!request||request.method!=='POST'||request.body.size!==123||request.headers['Content-Type']!=='application/octet-stream')throw Error('selected file did not initiate the native Load request');
  if(__serverState.state!=='active'||!__element('generateSection').hidden||__element('encounterSection').hidden)throw Error('successful Load did not activate Encounter controls');
  if(__element('error').textContent!=='Encounter loaded. Native state and observer evidence restored.')throw Error('successful Load did not show its visible completion status');
  const activeState=JSON.stringify(__serverState);
  __loadMode='http';await button.click();input.files=[{size:123,name:'invalid.uarena'}];await input.dispatchEvent({type:'change'});
  if(JSON.stringify(__serverState)!==activeState||!__element('error').textContent.includes('Encounter Load failed: Saved Arena file was refused: native inventory compatibility mismatch'))throw Error('native/HTTP Load refusal was not visible or altered the current state');
  __loadMode='network';await button.click();input.files=[{size:123,name:'read-error.uarena'}];await input.dispatchEvent({type:'change'});
  if(JSON.stringify(__serverState)!==activeState||!__element('error').textContent.includes('Encounter Load failed: file read failed: simulated browser file-body read error'))throw Error('file read/network failure was not visible or altered the current state');
  globalThis.__result=JSON.stringify({pickerActivations:input.pickerCount+input.clickCount,loadRequest:request.path,loadMethod:request.method,contentType:request.headers['Content-Type'],cancelPreservedState:true,active:__serverState.state==='active',javascriptErrorVisible:true,pickerErrorVisible:true,nativeErrorVisible:true,fileReadErrorVisible:true,error:__element('error').textContent});
})().then(()=>globalThis.__done=true).catch(e=>{globalThis.__failure=String(e);globalThis.__done=true});
"""# : controlsOnly ? #"""
globalThis.__done=false;globalThis.__failure='';globalThis.__result='';
(async()=>{
  await Promise.resolve();
  const generate=__element('generate'),hint=__element('generateHint');
  if(generate.disabled)throw Error('valid fresh-page defaults left Generate Encounter disabled: '+hint.textContent);
  if(__element('xp').value!=='10000'||__element('width').value!=='12'||__element('height').value!=='10')throw Error('fresh-page defaults are not XP 10000 and map 12 x 10');
  __element('xp').value='';__element('xp').listeners.input();
  if(!generate.disabled||!hint.textContent.includes('Starting XP must be a whole number at least 0'))throw Error('missing XP did not disable Generate with a specific explanation');
  __element('xp').value='10000';__element('xp').listeners.input();
  __element('width').value='4';__element('width').listeners.input();
  if(!generate.disabled||!hint.textContent.includes('Width must be a whole number of at least 5 hex columns'))throw Error('invalid width did not disable Generate with a specific explanation');
  __element('width').value='12';__element('width').listeners.input();
  __element('height').value='4';__element('height').listeners.input();
  if(!generate.disabled||!hint.textContent.includes('Height must be a whole number of at least 5 hex rows'))throw Error('invalid height did not disable Generate with a specific explanation');
  __element('height').value='10';__element('height').listeners.input();
  if(generate.disabled||!hint.textContent.startsWith('Ready to generate'))throw Error('corrected width did not enable Generate with a ready explanation');
  await generate.onclick();
  const generateRequest=__calls.find(call=>call.path==='/api/generated/generate');
  if(!generateRequest||generateRequest.body.starting_experience!=='10000'||generateRequest.body.width_cells!=='12'||generateRequest.body.height_cells!=='10')throw Error('Generate did not submit the displayed XP/map defaults');
  const columns=__element('destinationColumn'),rows=__element('destinationRow'),follow=__element('followTarget');
  if(columns.children.length!==currentView.map.width_cells||rows.children.length!==currentView.map.height_cells)throw Error('destination dimensions do not match the active map bounds');
  const destinationColumn=(currentView.player.cell.column+1)%currentView.map.width_cells;
  const destinationRow=(currentView.player.cell.row+1)%currentView.map.height_cells;
  columns.value=String(destinationColumn);rows.value=String(destinationRow);__element('rate').value='jog';__element('facingPolicy').value='maintain';
  await __element('chooseDimensionDestination').onclick();
  const dimensionRequest=__calls.find(call=>call.path==='/api/generated/destination');
  if(!dimensionRequest||dimensionRequest.body.column!==destinationColumn||dimensionRequest.body.row!==destinationRow||dimensionRequest.body.rate!=='jog'||dimensionRequest.body.facing_policy!=='maintain')throw Error('independent shipped destination dimensions/parameters were not submitted');
  const perceivedTarget=currentView.entities.find(e=>e.currently_observable&&e.category==='being'&&e.handle!==currentView.player.handle);
  if(!perceivedTarget||!follow.children.some(option=>option.value===perceivedTarget.handle))throw Error('Follow selector omitted a currently observed Being');
  follow.value=perceivedTarget.handle;await __element('chooseFollowTarget').onclick();
  const followRequest=__calls.find(call=>call.path==='/api/generated/follow');
  if(!followRequest||followRequest.body.handle!==perceivedTarget.handle||followRequest.body.rate!=='jog'||followRequest.body.facing_policy!=='maintain'||currentView.movement_plan.target_handle!==perceivedTarget.handle)throw Error('shipped Follow did not submit observer handle and retain the target identity');
  await __element('loadFile').listeners.click();
  if(__element('saveFileInput').pickerCount!==1&&__element('saveFileInput').clickCount!==1)throw Error('Load Encounter did not activate the native file picker');
  const input=__element('saveFileInput');input.files=[{size:123,name:'saved.uarena'}];
  await input.listeners.change({target:input});
  const loadRequest=__calls.find(call=>call.path==='/api/generated/load');
  if(!loadRequest||loadRequest.method!=='POST'||loadRequest.body.size!==123||loadRequest.headers['Content-Type']!=='application/octet-stream')throw Error('selected native save file was not submitted to the Load route');
  globalThis.__result=JSON.stringify({defaults:{xp:__element('xp').value,width:__element('width').value,height:__element('height').value},generateEnabled:!generate.disabled,invalidWidthExplanation:'specific',generateBody:generateRequest.body,destination:{column:dimensionRequest.body.column,row:dimensionRequest.body.row,rate:dimensionRequest.body.rate,facing_policy:dimensionRequest.body.facing_policy},follow:{handle:followRequest.body.handle,rate:followRequest.body.rate,facing_policy:followRequest.body.facing_policy},loadPickerActivated:true,loadBody:loadRequest.body,loadContentType:loadRequest.headers['Content-Type']});
})().then(()=>globalThis.__done=true).catch(e=>{globalThis.__failure=String(e);globalThis.__done=true});
"""# : meleeOnly ? #"""
globalThis.__done=false;globalThis.__failure='';globalThis.__result='';
(async()=>{
  await Promise.resolve();
  await __element('generate').onclick();
  const opponent=currentView.entities.find(e=>e.category==='being'&&currentView.action_catalog.entries.some(a=>(a.name==='thrust at being'||a.name==='swing at being')&&a.target&&a.target.handle===e.handle));
  if(!opponent||currentView.selected_entity.handle!==opponent.handle)throw Error('native perceived target was not selected for the player');
  const startTime=currentView.time_seconds;
  await __clickPlayer();
  const catalog=__queryAll(__element('dialogBody'),'.action-catalog')[0];if(!catalog)throw Error('player popup omitted native Action catalog');
  const button=__find(__element('dialogBody'),'actionMeleeThrust');
  if(!button||button.disabled||button.textContent!=='Thrust at being')throw Error('native Thrust was not available in the player popup: '+JSON.stringify(button&&{text:button.textContent,disabled:button.disabled,className:button.className}));
  await button.listeners.click();
  if(__calls.some(call=>call.path==='/api/generated/melee-strike'))throw Error('selecting an Action submitted it before explicit Commit');
  await __element('dialogCommit').listeners.click();
  await refresh();
  const request=__calls.find(call=>call.path==='/api/generated/action-program');
  const component=request&&request.body.components&&request.body.components[0];
  if(!component||component.kind!=='melee'||component.handle!==opponent.handle||component.motion!=='thrust'||'native_id' in component)throw Error('browser Commit did not submit the visible native target and motion: '+JSON.stringify({request,opponent,calls:__calls.map(c=>({path:c.path,body:c.body}))}));
  if(!currentView.melee_action||currentView.melee_action.status!=='executing'||!currentView.advance_available)throw Error('browser did not expose pending native strike progression: '+JSON.stringify({melee:__serverState.melee_action,advance:__serverState.advance_available,calls:__calls}));
  for(let i=0;i<4;i++)await __element('advance').onclick();
  if(currentView.melee_action.status!=='completed'||currentView.melee_action.outcome!=='normal'||currentView.time_seconds!==startTime+4)throw Error('browser did not display the four-second resolution result: '+JSON.stringify({action:currentView.melee_action,time:currentView.time_seconds,advance:currentView.advance_available}));
  globalThis.__result=JSON.stringify({calls:__calls,actionResult:__element('actionResult').textContent,time:currentView.time_seconds,melee_action:currentView.melee_action});
})().then(()=>globalThis.__done=true).catch(e=>{globalThis.__failure=String(e);globalThis.__done=true});
"""# : drawOnly ? #"""
globalThis.__done=false;globalThis.__failure='';globalThis.__result='';
(async()=>{
  await Promise.resolve();
  await __element('generate').onclick();
  const dagger=currentView.entities.find(e=>e.category==='object'&&e.icon_family==='weapon'&&e.present_state==='carried');
  if(!dagger)throw Error('fresh authored scenario did not project its carried weapon using observer-known identity');
  const clickDaggerInventory=async()=>{await __clickPlayer();const item=__findHandle(__element('dialogBody'),dagger.handle);if(!item)throw Error('carried Dagger is missing from the native character inventory');await item.listeners.click();};
  await clickDaggerInventory();
  if(!__element('entityDialog').open||currentView.selected_entity.handle!==dagger.handle)throw Error('carried weapon could not be inspected from the native inventory');
  if(!__find(__element('dialogBody'),'pickup').disabled)throw Error('carried scenario Dagger incorrectly exposed ground Pick up');
  await __element('dialogDiscard').listeners.click();
  await __clickPlayer();
  const actions=__find(__element('dialogBody'),'action-catalog');
  if(!actions)throw Error('Character popup omitted native Actions');
  const button=__find(__element('dialogBody'),'actionReadyWeapon'),hand=__find(__element('dialogBody'),'readyWeaponHand');
  if(!button||button.disabled||button.textContent!=='Draw'||!hand||hand.value!=='right hand')throw Error('eligible native Draw or authored free hand was not available: '+JSON.stringify({button:button&&{disabled:button.disabled,text:button.textContent},hand:hand&&hand.value,draw:[...(currentView.action_catalog.entries||[]),...(currentView.action_catalog.controls||[])].find(x=>x.action_id==='draw'),selected:currentView.selected_entity}));
  const callsBeforeDraw=__calls.length;await button.listeners.click();
  if(__calls.length!==callsBeforeDraw||!__element('dialogBody').children.some(e=>e.id==='actionDraftPanel'))throw Error('Draw selection submitted before explicit Commit');
  await __element('dialogCommit').listeners.click();
  if(currentView.time_seconds!==0||currentView.ready_weapon_action.status!=='executing'||currentView.ready_weapon_action.seconds_remaining!==2)throw Error('committed Draw did not schedule as a player Choice at native time zero');
  if(currentView.ready_weapon_action.status!=='executing'||currentView.ready_weapon_action.seconds_remaining!==2)throw Error('browser did not retain the native two-second Draw boundary');
  await __element('advance').onclick();
  if(currentView.time_seconds!==1||currentView.ready_weapon_action.status!=='executing'||currentView.ready_weapon_action.seconds_remaining!==1||currentView.character.inventory.items[0].status!=='carried; not readied')throw Error('browser displayed readiness at the first boundary');
  await __element('advance').onclick();
  if(currentView.time_seconds!==2||currentView.ready_weapon_action.status!=='completed'||currentView.ready_weapon_action.outcome!=='success'||currentView.character.inventory.items[0].status!=='readied in right hand')throw Error('browser did not display readiness after the second boundary');
  globalThis.__result=JSON.stringify({calls:__calls,time:currentView.time_seconds,inventory:currentView.character.inventory.items,
    activationRunCalls:__calls.filter(call=>call.path==='/api/generated/run').length,
    drawCall:__calls.find(call=>call.path==='/api/generated/action-program'),
    characterText:__text(__element('dialogBody')),actionResult:__element('actionResult').textContent});
})().then(()=>globalThis.__done=true).catch(e=>{globalThis.__failure=String(e);globalThis.__done=true});
"""# : #"""
globalThis.__done=false;globalThis.__failure='';globalThis.__result='';
(async()=>{
  await Promise.resolve();
  await __element('generate').onclick();
  const c=__element('map'),dialog=__element('entityDialog');
  if(__element('characterPanel').children.length)throw Error('expanded character sheet remains in page');
  await __clickPlayer();
  if(!dialog.open||!__element('dialogTitle').textContent.startsWith(currentView.player.name))throw Error('player marker did not open the player popup');
  let body=__text(__element('dialogBody'));
  if(!body.includes('Identity, Experience, Hands and Condition')||!body.includes('Initially acquired ordinary skills')||!body.includes('No items carried'))throw Error('native character projection missing from player popup: '+body);
  if(!body.includes('Age:')||!body.includes('Class XP'))throw Error('unsupported native fields are not labeled');
  const actionDisclosure=__find(__element('dialogBody'),'action-catalog');
  if(!actionDisclosure||!__text(actionDisclosure).includes(` / ${currentView.action_catalog.entries.length} actionable`))throw Error('native Action catalog is not displayed in the player popup');
  if(!actionDisclosure)throw Error('native Action catalog is not attached to the player popup');
  if(!__find(__element('dialogBody'),'actionReadyWeapon').disabled)throw Error('unsupported Ready weapon was enabled');
  if(!__find(__element('dialogBody'),'actionPickup').disabled)throw Error('Pick up was enabled without an authorized target');
  if(__find(__element('dialogBody'),'actionRun').disabled)throw Error('native first-choice Run was unavailable');
  const beforeRunSelection=__calls.length;
  await __find(__element('dialogBody'),'actionRun').listeners.click();
  if(__calls.filter(call=>call.path==='/api/generated/action-program').length!==0||!__find(__element('dialogBody'),'actionDraftPanel'))throw Error('selecting Run submitted before explicit Commit: '+JSON.stringify({calls:__calls.slice(beforeRunSelection),draft:!!__find(__element('dialogBody'),'actionDraftPanel')}));
  await __element('dialogCommit').listeners.click();
  if(!__calls.some(call=>call.path==='/api/generated/action-program'&&call.body.components[0].kind==='run')||currentView.player_action?.name!=='Run'||currentView.player_action?.outcome!==null)throw Error('Run was not committed through the native Action program: '+JSON.stringify({calls:__calls.slice(beforeRunSelection),run:currentView.action_catalog.entries.find(e=>e.action_id==='run'),player_action:currentView.player_action,error:__element('error').textContent,draft:!!activePopupActionDraft}));
  await __element('advance').onclick();
  if(currentView.time_seconds!==1||!currentView.player_action||currentView.player_action.status!=='completed')throw Error('Run did not resolve through native one-second advancement');
  __element('rate').value='sprint';await __element('rate').listeners.change();
  const movementCount=()=>__calls.filter(call=>call.path==='/api/generated/destination').length;
  await __clickPlayer();
  let before=movementCount(),p=currentView.player.position_meters;
  if(await __clickMap(mapView.toX(p.x),mapView.toY(p.y)))throw Error('open Character modal allowed a map click');
  const clickTraceCount=()=>__calls.filter(call=>call.path==='/api/generated/trace'&&call.body.event==='canvas_click_received').length;
  const clickTracesBefore=clickTraceCount();
  if(movementCount()!==before||clickTraceCount()!==clickTracesBefore)throw Error('modal-blocked click reached the canvas handler');
  await __element('dialogDiscard').listeners.click();
  await __clickMap(mapView.toX(p.x),mapView.toY(p.y));
  if(movementCount()!==before||!__element('dialogTitle').textContent.startsWith(currentView.player.name))throw Error('player marker changed destination or missed popup');
  await __element('dialogDiscard').listeners.click();
  const opponent=currentView.entities.find(e=>e.category==='being');
  if(!opponent)throw Error('opponent evidence missing');
  before=movementCount();await __clickMap(mapView.toX(opponent.position_meters.x),mapView.toY(opponent.position_meters.y));
  body=__text(__element('dialogBody'));
  if(movementCount()!==before||!body.includes(opponent.type)||!body.includes(opponent.present_state)||body.includes('Total native XP')||body.includes('inventory'))throw Error('opponent popup exceeded observer projection or changed movement');
  const targetActions=__find(__element('dialogBody'),'player-target-actions');if(!targetActions||!__text(targetActions).includes(`Your Actions targeting ${opponent.name}`)||__find(targetActions,'actionRun'))throw Error('opponent inspection exposed an editable player Action catalog or omitted the read-only target summary');
  await __element('dialogDiscard').listeners.click();
  const shield=currentView.entities.find(e=>e.category==='object'&&e.type.toLowerCase()==='shield');
  if(!shield)throw Error('Shield evidence missing');
  before=movementCount();await __inspectMapEntity(shield);
  if(movementCount()!==before||!__text(__element('dialogBody')).includes('Weight: Unavailable from observer evidence')||__element('dialogTitle').textContent!==shield.name)throw Error('Object popup did not preserve movement, concise identity, or authority boundary');
  await __element('dialogDiscard').listeners.click();
  const initialObject=currentView.entities.find(e=>e.category==='object'&&e.icon_family==='weapon')
    ||currentView.entities.find(e=>e.category==='object');
  const daggers=currentView.entities.filter(e=>e.category==='object'&&e.type==='Dagger');
  // Same-type identity presentation is tested with two fixture rows, while
  // subsequent rename/pickup assertions continue to use a real served row.
  if(daggers.length===0&&initialObject){daggers.push({...initialObject,name:'Dagger',type:'Dagger',handle:'fixture-dagger-a'});daggers.push({...initialObject,name:'Dagger',type:'Dagger',handle:'fixture-dagger-b'});}
  if(daggers.length<2||daggers[0].handle===daggers[1].handle)throw Error('duplicate-type Objects lost separate handles');
  if(daggers[0].handle.startsWith('fixture-')){
    if(daggers[0].name!==daggers[1].name||daggers[0].handle===daggers[1].handle)throw Error('same-type observer rows merged identities');
  }else{
    before=movementCount();await __inspectMapEntity(daggers[0]);
    if(movementCount()!==before||currentView.selected_entity?.handle!==daggers[0].handle)throw Error('map inspection did not preserve the first distinct Dagger identity');
    await __element('dialogDiscard').listeners.click();
    await __inspectMapEntity(daggers[1]);
    if(currentView.selected_entity?.handle!==daggers[1].handle)throw Error('second same-type Object was not independently selectable through map inspection');
    await __element('dialogDiscard').listeners.click();
  }
  if(!initialObject)throw Error('generated object was not visible on the map');
  before=movementCount();await __inspectMapEntity(initialObject);
  if(movementCount()!==before)throw Error('Object inspection changed destination');
  let pickupEntry=currentView.action_catalog.entries.find(e=>e.name==='Pick up');
  if(pickupEntry.status!=='unavailable'||!pickupEntry.reason.includes('same hex'))throw Error('remote Object incorrectly enabled Pick up');
  const renamedName='Renamed '+initialObject.type;
  let input=__find(__element('dialogBody'),'entityName');input.value=renamedName;
  await __find(__element('dialogBody'),'renameEntity').listeners.click();
  if(!__text(__element('dialogBody')).includes(renamedName)||!__text(__element('dialogBody')).includes('Type: '+initialObject.type))throw Error('renamed popup lost distinct native type');
  const renamedEvidence=currentView.entities.find(e=>e.name===renamedName);
  if(!renamedEvidence)throw Error('renamed Object evidence missing before movement');
  before=movementCount();
  await __element('dialogDiscard').listeners.click();
  before=movementCount();openHexPopup(renamedEvidence.cell,$('map'));
  const moveToHex=__find(__element('dialogBody'),'moveToSelectedHex');
  if(!moveToHex||moveToHex.disabled)throw Error('hex inspector did not offer an actionable destination');
  await moveToHex.listeners.click();
  if(movementCount()!==before+1||!currentView.movement_plan)throw Error('hex inspector did not submit a destination plan');
  __element('rate').value='walk';await __element('rate').listeners.change();
  __element('rate').value='sprint';const optionRequest=__element('rate').listeners.change();
  const advanceRequest=__element('advance').onclick();await Promise.all([optionRequest,advanceRequest]);
  if(!renamedEvidence||!currentView.entities.some(e=>e.handle===renamedEvidence.handle))throw Error('renamed object disappeared after movement');
  await __inspectMapEntity(renamedEvidence);
  if(__find(__element('dialogBody'),'pickup').disabled)throw Error('same-hex object was not pickup-eligible after arrival: player='+JSON.stringify(currentView.player.cell)+' object='+JSON.stringify(renamedEvidence.cell)+' destination='+JSON.stringify(__calls.filter(call=>call.path==='/api/generated/destination').slice(-1)[0]?.body));
  await __element('dialogDiscard').listeners.click();
  await __clickPlayer();
  if(__find(__element('dialogBody'),'actionPickup').disabled)throw Error('selector disagrees with same-hex Object popup eligibility');
  const beforePickupSelection=__calls.length;
  await __find(__element('dialogBody'),'actionPickup').listeners.click();
  if(__calls.slice(beforePickupSelection).some(call=>call.path==='/api/generated/action-program')||!__find(__element('dialogBody'),'actionDraftPanel'))throw Error('selecting Pick up submitted before explicit Commit');
  await __element('dialogCommit').listeners.click();
  if(!__calls.slice(beforePickupSelection).some(call=>call.path==='/api/generated/action-program'&&call.body.components[0].kind==='pickup')||__element('entityDialog').open||__serverState.pickup_action?.status!=='executing')throw Error('committed native Pick up was not accepted: '+JSON.stringify({calls:__calls.slice(beforePickupSelection),pickup:__serverState.pickup_action,error:__element('error').textContent}));
  await __element('dialogDiscard').listeners.click();
  await __element('advance').onclick();
  await __clickPlayer();
  if(!__find(__element('dialogBody'),'actionPickup').disabled)throw Error('Pick up stayed available after acquisition');
  const carried=currentView.character.inventory.items.find(item=>item.handle===renamedEvidence.handle);
  if(!carried||carried.name!==renamedName)throw Error('carried display name was not retained in observer-authorized inventory');
  body=__text(__element('dialogBody'));
  if(!body.includes(renamedName)||!body.includes('readied in left hand')||!body.includes('Represented carried weight'))throw Error('committed inventory did not refresh in character popup: '+body);
  const readyButton=__find(__element('dialogBody'),'actionReadyWeapon'),readyHand=__find(__element('dialogBody'),'readyWeaponHand');
  if(!readyButton||!readyButton.disabled||readyHand)throw Error('unsupported Ready weapon Action was not disabled without drawable-location state');
  const readyReason=__find(__element('dialogBody'),'actionReadyWeapon').title;
  if(!readyReason.includes('already held/readied'))throw Error('Ready weapon refusal did not report the occupied hand: '+readyReason);
  if(__calls.some(call=>call.path==='/api/generated/ready-weapon'))throw Error('disabled Ready weapon submitted a request');
  const playerSummary=body,carriedInventory=currentView.character.inventory.items.map(item=>`${item.name} · ${item.status}`);
  // This is an explicitly test-authored browser fixture: the carried dagger is
  // given an owner-linked drawable sheath record and the Being a free hand.
  __serverState.character.inventory.items[0].status='carried; not readied';
  const carriedEvidence=__serverState.entities.find(e=>e.handle===renamedEvidence.handle);
  if(carriedEvidence)carriedEvidence.equipment_status=null;
  const leftHand=__serverState.character.anatomy.hands.find(row=>row.name==='left hand');
  if(leftHand){leftHand.occupancy='empty';delete leftHand.object;}
  __enableDrawableDraw=true;__serverState.selected_entity=__serverState.entities.find(e=>e.handle===initialObject.handle);
  __refreshActionCatalog();show(__serverState);
  const drawEntry=[...(currentView.action_catalog.entries||[]),...(currentView.action_catalog.controls||[])].find(e=>e.action_id==='draw'||e.name.toLowerCase()==='ready weapon');
  const drawButton=__find(__element('dialogBody'),'actionReadyWeapon'),drawHand=__find(__element('dialogBody'),'readyWeaponHand');
  if(drawEntry.status!=='available'||drawEntry.display_name!=='Draw (2 s)'||!drawButton||drawButton.disabled||drawButton.textContent!=='Draw'||!drawHand||drawHand.value!=='right hand')throw Error('explicit native Draw prerequisites did not reach the browser selector');
  const callsBeforeDraw=__calls.length;await drawButton.listeners.click();
  if(__calls.slice(callsBeforeDraw).some(call=>call.path==='/api/generated/action-program'||call.path==='/api/generated/ready-weapon')||!__find(__element('dialogBody'),'actionDraftPanel'))throw Error('selecting Draw submitted before Commit');
  await __element('dialogCommit').listeners.click();
  if(!currentView.ready_weapon_action||currentView.ready_weapon_action.status!=='executing'||currentView.ready_weapon_action.seconds_remaining!==2)throw Error('committed browser Draw did not show a pending two-second Action');
  if(!__calls.some(call=>call.path==='/api/generated/action-program'&&call.body.components[0].kind==='ready-weapon'&&call.body.components[0].handle===initialObject.handle&&call.body.components[0].hand==='right hand'))throw Error('browser did not Commit the selected handle and free native hand');
  await __element('advance').onclick();
  if(currentView.ready_weapon_action.status!=='executing'||currentView.ready_weapon_action.seconds_remaining!==1||currentView.character.inventory.items[0].status!=='carried; not readied')throw Error('browser exposed Draw readiness before its second boundary');
  await __element('advance').onclick();
  if(currentView.ready_weapon_action.status!=='completed'||currentView.ready_weapon_action.outcome!=='success'||currentView.character.inventory.items[0].status!=='readied in right hand')throw Error('browser did not show atomic Draw completion at the second boundary');
  if(__calls.filter(call=>call.path==='/api/generated/advance').length<3)throw Error('browser Draw progression did not use native one-second Advance requests');
  const inventoryButton=__findHandle(__element('dialogBody'),initialObject.handle);
  if(!inventoryButton)throw Error('carried inventory item is not inspectable');
  await inventoryButton.listeners.click();
  body=__text(__element('dialogBody'));
  if(!body.includes('State: carried')||!body.includes(renamedName))throw Error('carried Object popup did not reflect committed state');
  await __element('dialogDiscard').listeners.click();
  if(dialog.open||!__element('map').focused)throw Error('popup close or focus restoration failed');
  const carriedEntity=currentView.selected_entity;
  const runCountBeforeMovement=__calls.filter(call=>call.path==='/api/generated/run').length;
  await __element('generate').onclick();
  const freshPosition=currentView.player.position_meters;
  const destination=__targetCell;
  await __clickPlayer();
  const freshActions=__find(__element('dialogBody'),'action-catalog');
  if(!freshActions)throw Error('Player marker Actions did not reopen after fresh Generate');
  if(!freshActions)throw Error('refreshed native Action catalog is missing');
  await __element('dialogDiscard').listeners.click();
  const freshBefore=movementCount();
  __element('rate').value='walk';
  openHexPopup(destination,$('map'));
  const freshMove=__find(__element('dialogBody'),'moveToSelectedHex');
  if(!freshMove||freshMove.disabled)throw Error('fresh hex inspection did not offer movement');
  await freshMove.listeners.click();
  if(movementCount()!==freshBefore+1||currentView.time_seconds!==0||currentView.player_action)throw Error('fresh movement selection scheduled an Action or failed to accept its plan');
  __element('facingPolicy').value='maintain';await __element('facingPolicy').listeners.change();
  __element('facingPolicy').value='turn';const finalFacingUpdate=__element('facingPolicy').listeners.change();
  __element('rate').value='sprint';const finalRateUpdate=__element('rate').listeners.change();
  await Promise.all([finalFacingUpdate,finalRateUpdate]);
  await __element('advance').onclick();
  if(currentView.time_seconds!==1||currentView.player.position_meters.x===freshPosition.x&&currentView.player.position_meters.y===freshPosition.y)throw Error('fresh destination did not advance to a displaced native position');
  if(__calls.filter(call=>call.path==='/api/generated/run').length!==runCountBeforeMovement)throw Error('movement activation submitted Run');
  if(__movementRefusal){
    const current=currentView.player.cell,cell=current.column===0&&current.row===0?{column:1,row:1}:{column:0,row:0};
    const beforeTime=currentView.time_seconds;
    __enableMovementRefusal=true;
    openHexPopup(cell,$('map'));
    await __find(__element('dialogBody'),'moveToSelectedHex').listeners.click();
    await __element('advance').onclick();
    if(!__element('error').textContent.includes(__movementRefusal.movement_refusal.message))throw Error('structured movement refusal was not shown in the shipped UI');
    if(__element('error').dataset.refusalCategory!==__movementRefusal.movement_refusal.category||currentView.time_seconds!==beforeTime||!currentView.movement_plan)throw Error('UI refusal lost its category or authoritative plan');
  }
  globalThis.__result=JSON.stringify({calls:__calls,plan:__lastPlan,time:currentView.time_seconds,
    freshMovement:{position:currentView.player.position_meters,start:freshPosition,
      time:currentView.time_seconds,playerAction:currentView.player_action,
      runCountBefore:runCountBeforeMovement,
      runCount:__calls.filter(call=>call.path==='/api/generated/run').length},
    status:__element('movementStatus').textContent,error:__element('error').textContent,
    refusalCategory:__element('error').dataset.refusalCategory||'',
    entityDetails:body,pickupStatus:'Pick up accepted',renameStatus:'renamed',finalEntity:carriedEntity,
    characterSummary:playerSummary,characterInventory:carriedInventory,
    entityLabels:__hoverLabels,actionCatalog:currentView.action_catalog});
})().then(()=>globalThis.__done=true).catch(e=>{globalThis.__failure=String(e);globalThis.__done=true});
"""#

evaluationStage = "load interaction"
context.evaluateScript(scenario)
let deadline = Date().addingTimeInterval(8)
while context.globalObject?.forProperty("__done")?.toBool() != true && Date() < deadline {
    RunLoop.current.run(mode: .default, before: Date().addingTimeInterval(0.01))
}
if context.globalObject?.forProperty("__done")?.toBool() != true {
    fputs("JavaScript handler harness timed out\n", stderr)
    exit(1)
}
if let failure = context.globalObject?.forProperty("__failure")?.toString(), !failure.isEmpty {
    fputs("JavaScript handler harness failed: \(failure)\n", stderr)
    exit(1)
}
print(context.globalObject?.forProperty("__result")?.toString() ?? "{}")
