import Foundation
import JavaScriptCore

guard CommandLine.arguments.count == 2 else {
    fputs("usage: arena_action_filter_js_harness.swift PAGE_HTML\n", stderr)
    exit(2)
}
let html = (try? String(contentsOfFile: CommandLine.arguments[1], encoding: .utf8)) ?? ""
guard let start = html.range(of: "const ACTION_FILTER_STORAGE_KEY="),
      let end = html.range(of: "\nfunction submitPickup", range: start.lowerBound..<html.endIndex) else {
    fputs("shipped Action filter code was not found\n", stderr)
    exit(2)
}
let shippedCode = String(html[start.lowerBound..<end.lowerBound])

func context(savedPreference: String? = nil) -> JSContext {
    let context = JSContext()!
    context.exceptionHandler = { _, exception in
        fputs("JavaScript error: \(exception?.toString() ?? "unknown")\n", stderr)
    }
    let initialPreference = savedPreference.map { "'\($0)'" } ?? "null"
    let prelude = #"""
    var __elements = Object.create(null);
    function __element(tag){
      return {tagName:tag.toUpperCase(),children:[],dataset:Object.create(null),attrs:Object.create(null),listeners:Object.create(null),hidden:false,
        appendChild(child){if(child.parentNode)child.parentNode.children=child.parentNode.children.filter(x=>x!==child);this.children.push(child);child.parentNode=this;return child},
        insertBefore(child,ref){if(ref!==null&&!this.children.includes(ref))throw Error('insertBefore reference is not a child');if(child===ref)return child;let i=ref===null?this.children.length:this.children.indexOf(ref);if(child.parentNode){const oldParent=child.parentNode,old=oldParent.children.indexOf(child);if(old>=0)oldParent.children.splice(old,1);if(oldParent===this&&ref!==null&&old<i)i--;}this.children.splice(i,0,child);child.parentNode=this;return child},
        setAttribute(name,value){this.attrs[name]=String(value)},
        addEventListener(name,fn){this.listeners[name]=fn},
        querySelectorAll(selector){const out=[];const walk=node=>{for(const child of node.children||[]){if(selector==='.action-row[data-action-id]'&&child.className==='action-row'&&child.dataset.actionId)out.push(child);walk(child)}};walk(this);return out},
        replaceChildren(){for(const child of this.children)child.parentNode=null;this.children=[]}};
    }
    var __body=__element('div');
    var currentView={entities:[]},popupKind=null,activePopupActionDraft=null;
    var document={createElement:__element,getElementById:id=>id==='dialogBody'?__body:null};
    var __saved=__PREFERENCE__;
    var sessionStorage={values:Object.create(null),getItem(key){return Object.prototype.hasOwnProperty.call(this.values,key)?this.values[key]:__saved},setItem(key,value){this.values[key]=String(value)}};
    function $(id){if(id!=='dialogBody')throw Error('unexpected element '+id);return __body}
    let actionSelectorOpen=false;
    function renderActionProgramComposer(){}
    function chooseRunAction(){}
    function conciseEntityLabel(entity){return entity.name||entity.type||'Object'}
    function canonicalActionLabel(name){return typeof name==='string'&&name.length?name[0].toUpperCase()+name.slice(1):name}
    var __nockSubmission=null;
    function submitReadyPreparation(...args){__nockSubmission=args}
    function __find(root,predicate){if(predicate(root))return root;for(const child of root.children||[]){const found=__find(child,predicate);if(found)return found}return null}
    function __all(root,predicate,result=[]){if(predicate(root))result.push(root);for(const child of root.children||[])__all(child,predicate,result);return result}
    function __text(root){return [root.textContent||'',...(root.children||[]).map(__text)].join(' ')}
    """#.replacingOccurrences(of: "__PREFERENCE__", with: initialPreference)
    context.evaluateScript(prelude)
    context.evaluateScript(shippedCode)
    return context
}

let first = context()
let firstTest = #"""
const initial={entries:[
  {action_id:'nock',name:'Nock',display_name:'Nock',group:'Ready',status:'available',reason:'Native Nock is currently eligible.'},
  {action_id:'swing-at-being',name:'Swing at Being',display_name:'Swing at Being',group:'Direct attacks',status:'unavailable',selection_available:true,reason:'Choose a perceived target.'},
  {action_id:'block',name:'Block',display_name:'Block',group:'Defense',status:'unavailable',reason:'No equipped shield is currently available.'},
  {action_id:'wrest',name:'Wrest',display_name:'Wrest',group:'Contact',status:'not_implemented',reason:'No Arena Action contract is connected.'}
]};
renderActionSelector(initial,'Your Actions');
let details=__body.children[0],checkbox=__find(details,e=>e.tagName==='INPUT');
let count=__find(details,e=>e.className==='action-count');
let rows=__all(details,e=>e.className==='action-row');
const rowFor=id=>rows.find(row=>row.dataset.actionId===id);
if(!checkbox.checked||checkbox.attrs['aria-label']!=='Show only currently actionable Actions')throw Error('filter checkbox is not checked by default or lacks its accessible label');
if(count.textContent!=='1 / 4 actionable')throw Error('initial Action count is incorrect: '+count.textContent);
if(rows.length!==4||rowFor('nock').hidden||rowFor('nock').children.find(e=>e.tagName==='BUTTON').disabled||!rowFor('swing-at-being').hidden||!rowFor('swing-at-being').children.find(e=>e.tagName==='BUTTON').disabled||!rowFor('block').hidden||!rowFor('wrest').hidden)throw Error('default actionable filter did not match the native available count: '+JSON.stringify(rows.map(row=>({id:row.dataset.actionId,hidden:row.hidden,status:row.dataset.actionStatus,selection:row.dataset.selectionAvailable,button:row.children.find(e=>e.tagName==='BUTTON')?.disabled}))));
let groups=__all(details,e=>e.className==='action-category');if(groups.filter(e=>!e.hidden).map(e=>e.children[0].textContent).join(',')!=='Missile weapons')throw Error('default filter left an empty category heading: '+JSON.stringify(groups.filter(e=>!e.hidden).map(e=>({title:e.children[0].textContent, rows:e.children.map(c=>({cls:c.className,hidden:c.hidden,id:c.dataset.actionId}))}))));if(rows.filter(e=>!e.hidden&&e.children.find(c=>c.tagName==='BUTTON'&&!c.disabled)).length!==1)throw Error('actionable count did not equal selectable rows');
checkbox.checked=false;checkbox.listeners.change();
details=__body.children[0];checkbox=__find(details,e=>e.tagName==='INPUT');count=__find(details,e=>e.className==='action-count');
rows=__all(details,e=>e.className==='action-row');
if(checkbox.checked||sessionStorage.values['universe-arena-show-only-actionable']!=='false')throw Error('unchecked preference was not stored for this browser session');
if(rows.some(e=>e.hidden)||!rowFor('swing-at-being').children.find(e=>e.tagName==='BUTTON').disabled||!rowFor('block').children.find(e=>e.tagName==='BUTTON').disabled||!__text(rowFor('swing-at-being')).includes('Choose a perceived target')||!__text(rowFor('block')).includes('No equipped shield')||!__text(rowFor('wrest')).includes('No Arena Action contract'))throw Error('unfiltered catalog lost disabled state or native explanations');if(groups.some(e=>e.hidden))throw Error('unfiltered catalog hid a category heading');
__body.replaceChildren();
const refreshed={entries:[
  {action_id:'run',name:'Run',display_name:'Run',group:'Movement',status:'available',reason:'Native Run is eligible.'},
  {action_id:'dodge',name:'Dodge',display_name:'Dodge',group:'Defense',status:'unavailable',reason:'No retained Dodge is ready.'},
  {name:'Draw',action_id:'draw',display_name:'Draw',group:'Ready',status:'available',reason:'Native Draw is eligible.',target:{handle:'bow-1'},hands:['right hand']},
  {name:'Nock',action_id:'nock',display_name:'Nock (2 s)',group:'Preparation',status:'available',reason:'Native Nock is eligible.',target:{handle:'bow-1'},nock_options:[{launcher_handle:'bow-1',ammunition_handle:'arrow-1',duration_seconds:2,timing_strategy_pool:1}]},
  {action_id:'parry',name:'Parry',display_name:'Parry',group:'Defense',status:'not_implemented',reason:'Not implemented in this Arena route.'}
]};
renderActionSelector(refreshed,'Your Actions after refresh');
const nockButton=__find(__body,e=>e.id==='actionNock');
if(!nockButton||nockButton.disabled)throw Error('available Nock did not render as a selectable Action');
const nockRow=nockButton.parentNode,choice=nockRow.children.find(e=>e.attrs['aria-label']==='Bow and held arrow to nock');
const timing=nockRow.children.find(e=>e.attrs['aria-label']==='Nock timing points');
choice.value='0';timing.value='1';nockButton.listeners.click();
if(JSON.stringify(__nockSubmission)!==JSON.stringify(['bow-1','nock','arrow-1',1,1]))throw Error('Nock button did not submit the native launcher/ammunition selection');
details=__body.children[0];checkbox=__find(details,e=>e.tagName==='INPUT');count=__find(details,e=>e.className==='action-count');
rows=__all(details,e=>e.className==='action-row');
if(checkbox.checked||count.textContent!=='3 / 5 actionable'||rows.filter(e=>!e.hidden).length!==5)throw Error('catalog refresh failed to recalculate count or preserve unchecked filter preference: '+JSON.stringify({checked:checkbox.checked,count:count.textContent,visible:rows.filter(e=>!e.hidden).length,rows:rows.map(e=>({id:e.dataset.actionId,hidden:e.hidden,status:e.dataset.actionStatus})),pref:sessionStorage.values['universe-arena-show-only-actionable']}));groups=__all(details,e=>e.className==='action-category');if(groups.some(e=>e.hidden))throw Error('unchecked refreshed catalog hid a category heading: '+JSON.stringify(groups.map(e=>({title:e.children[0].textContent,hidden:e.hidden,rows:e.children.map(c=>({cls:c.className,hidden:c.hidden,id:c.dataset.actionId}))}))));
checkbox.checked=true;checkbox.listeners.change();details=__body.children[0];
rows=__all(details,e=>e.className==='action-row');
if(rows.filter(e=>!e.hidden).length!==3||rows.filter(e=>e.hidden).length!==2)throw Error('checking the filter did not update rows in place');groups=__all(details,e=>e.className==='action-category');if(groups.filter(e=>!e.hidden).map(e=>e.children[0].textContent).join(',')!=='Missile weapons,Equipment handling and preparation')throw Error('refreshed filter left an empty category heading: '+groups.filter(e=>!e.hidden).map(e=>e.children[0].textContent).join(','));const movementGroup=__find(details,e=>e.className==='action-special-group');if(!movementGroup||!movementGroup.children.some(row=>row.dataset.actionId==='run'&&!row.hidden))throw Error('refreshed Run row was not retained in the special movement group');if(rows.filter(e=>!e.hidden&&e.children.find(c=>c.tagName==='BUTTON'&&!c.disabled)).length!==3)throw Error('refreshed actionable count did not match selectable rows');
globalThis.__result=JSON.stringify({defaultChecked:true,initialCount:'1 / 4 actionable',unfilteredRows:4,refreshedCount:count.textContent,refreshedVisible:rows.filter(e=>!e.hidden).length,nockSubmission:__nockSubmission,storedPreference:sessionStorage.values['universe-arena-show-only-actionable']});
"""#
first.evaluateScript(firstTest)
if let exception = first.exception?.toString(), !exception.isEmpty {
    fputs("Action filter JavaScript harness failed: \(exception)\n", stderr)
    exit(1)
}
let firstResult = first.globalObject?.forProperty("__result")?.toString() ?? "{}"

let restored = context(savedPreference: "false")
restored.evaluateScript(#"""
const restoredCatalog={entries:[{name:'Run',group:'Movement',status:'available',reason:'eligible'}]};
renderActionSelector(restoredCatalog);
const checkbox=__find(__body,e=>e.tagName==='INPUT');
if(checkbox.checked)throw Error('sessionStorage preference was not restored after page reload');
globalThis.__restored=true;
"""#)
if let exception = restored.exception?.toString(), !exception.isEmpty {
    fputs("Action filter persistence harness failed: \(exception)\n", stderr)
    exit(1)
}
print("{\"catalog_refresh\":\(firstResult),\"session_restore\":\(restored.globalObject?.forProperty("__restored")?.toBool() == true)}")
