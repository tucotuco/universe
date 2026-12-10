'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const path = require('node:path');
const page = fs.readFileSync(process.argv[2], 'utf8');
const from = page.indexOf('let arenaAudioContext=');
const to = page.indexOf("show=function(s,feedbackContext='render')", from);
if (from < 0 || to < 0) throw Error('missing shipped audiovisual presentation section');

class Element {
  constructor(tag = 'div') {
    this.tagName = tag.toUpperCase(); this.children = []; this.parentNode = null;
    this.dataset = {}; this.attributes = {}; this.textContent = ''; this.className = ''; this.checked = false;
    this.listeners = {}; this.files = []; this.parentElement = null; this.value = ''; this.type = ''; this.accept = '';
  }
  appendChild(child) {
    if (!child || !child.tagName) throw new TypeError('appendChild requires a DOM node');
    if (child.parentNode) child.remove();
    this.children.push(child); child.parentNode = this; return child;
  }
  replaceChildren(...nodes) { for (const child of this.children) child.parentNode = null; this.children = []; for (const node of nodes) this.appendChild(node); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  append(...nodes) { for (const node of nodes) this.appendChild(node); }
  addEventListener(name, callback) { this.listeners[name] = callback; }
  remove() { if (!this.parentNode) return; const i = this.parentNode.children.indexOf(this); if (i < 0) throw Error('invalid parent-child state'); this.parentNode.children.splice(i, 1); this.parentNode = null; }
}
const elements = new Map(['eventFeedback', 'feedbackMute', 'soundSlots', 'soundStatus'].map(id => [id, new Element()]));
const audio = { calls: 0, fail: false, decoded: 0, buffers: [], fetches: [] };
const audioRoot = process.argv[3];let mockAudioConfiguration=null;let mockDefaultConfiguration=null;
class AudioContextMock {
  constructor() { this.state = 'running'; this.currentTime = 0; this.destination = {}; }
  createBufferSource() { const source = { buffer: null, connect() {}, start() { audio.calls++; audio.buffers.push(this.buffer); if (audio.fail) throw Error('mock audio failure'); } }; return source; }
  createAnalyser() { return { fftSize: 256, connect() {}, getByteTimeDomainData(samples) { samples.fill(128);samples[0]=180; } }; }
  decodeAudioData() { audio.decoded++; return Promise.resolve({ numberOfChannels: 1, sampleRate: 44100, getChannelData: () => new Float32Array([0.5, -0.25]) }); }
  resume() { return Promise.resolve(); }
}
const sandbox = {
  document: { createElement: tag => new Element(tag), getElementById: id => { if(elements.has(id))return elements.get(id);const visit=node=>{if(node.id===id)return node;for(const child of node.children||[]){const found=visit(child);if(found)return found}return null};for(const root of elements.values()){const found=visit(root);if(found)return found}return null} },
  $: id => { if(elements.has(id))return elements.get(id);const visit=node=>{if(node.id===id)return node;for(const child of node.children||[]){const found=visit(child);if(found)return found}return null};for(const root of elements.values()){const found=visit(root);if(found)return found}return null },
  window: { AudioContext: AudioContextMock, addEventListener() {} },
  localStorage: { getItem() { return null; }, setItem() {} },
  console, Set, Array, Math, String, Number, Object, JSON, Error, TypeError, setTimeout,
  fetch: async (url, options={}) => { audio.fetches.push(`${options.method||'GET'}:${url}`); const cue=String(url).split('/').pop(); const files={player_hit:'player-hit.wav',arena_hit:'arena-hit.wav',player_below_zero:'player-below-zero.wav',arena_below_zero:'arena-below-zero.wav'}; if(String(url).includes('/reset/')) { mockAudioConfiguration=mockDefaultConfiguration; return {ok:true,status:200,json:async()=>({audio_configuration:mockDefaultConfiguration})}; } if(options.method==='POST') return {ok:true,status:200,json:async()=>({audio_configuration:mockAudioConfiguration})}; const bytes=(mockAudioConfiguration?.[cue]?.is_default===false)?Buffer.from(sampleWav()):fs.readFileSync(path.join(audioRoot,files[cue]||path.basename(url))); return {ok:true,status:200,headers:{get:()=> 'audio/wav'},arrayBuffer:async()=>bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),json:async()=>({})}; },
  show() {},
};
const context = vm.createContext(sandbox);
vm.runInContext(page.slice(from, to), context);
function check(condition, message) { if (!condition) throw Error(message); }

function sampleWav() {
  const bytes = new ArrayBuffer(46), v = new DataView(bytes);
  const put = (at, value) => { for (let i = 0; i < value.length; i++) v.setUint8(at + i, value.charCodeAt(i)); };
  put(0, 'RIFF'); v.setUint32(4, 38, true); put(8, 'WAVE'); put(12, 'fmt ');
  v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, 44100, true); v.setUint32(28, 88200, true); v.setUint16(32, 2, true);
  v.setUint16(34, 16, true); put(36, 'data'); v.setUint32(40, 2, true);
  v.setInt16(44, 1, true); return bytes;
}
async function verifySoundConfiguration() {
  const crypto=require('node:crypto');
  const files={player_hit:'player-hit.wav',arena_hit:'arena-hit.wav',player_below_zero:'player-below-zero.wav',arena_below_zero:'arena-below-zero.wav'};
  const config={};for(const [cue,filename] of Object.entries(files)){const bytes=fs.readFileSync(path.join(audioRoot,filename));config[cue]={filename,sha256:crypto.createHash('sha256').update(bytes).digest('hex'),size:bytes.length,is_default:true};}
  mockDefaultConfiguration=config;mockAudioConfiguration={...config,player_hit:{...config.player_hit,filename:'player.wav',sha256:crypto.createHash('sha256').update(Buffer.from(sampleWav())).digest('hex'),size:46,is_default:false}};
  sandbox.__defaultConfig=config;vm.runInContext('window.arenaUpdateAudioConfiguration(globalThis.__defaultConfig)',context);
  const root = elements.get('soundSlots');
  check(root.children.length === 4, 'shipped sound settings did not render four independent slots');
  const labels = root.children.map(row => row.children[0].textContent);
  check(labels.join('|') === 'When Player Being hit|When Arena Being hit|When Player Being goes below zero HP|When Arena Being goes below zero HP', `sound category labels are wrong: ${labels.join('|')}`);
  const row=root.children[0],controls=row.children[2],picker=controls.children[0],file=picker.children[0],name=row.children[1],preview=controls.children[1],reset=controls.children[2];
  file.files=[{name:'player.wav',size:46,arrayBuffer:async()=>sampleWav()}];
  await file.listeners.change();
  check(name.textContent.includes('player.wav')&&name.textContent.includes('custom')&&audio.decoded===0,`valid PCM WAV was not saved as custom without premature playback: name=${name.textContent} decoded=${audio.decoded} status=${elements.get('soundStatus').textContent}`);
  await preview.listeners.click();
  check(audio.decoded===1&&audio.buffers.length===1&&audio.buffers[0]!==null&&elements.get('soundStatus').textContent.includes('non-silent signal detected'),`custom sound preview did not fetch, decode and start: decoded=${audio.decoded} buffers=${audio.buffers.length} status=${elements.get('soundStatus').textContent}`);
  file.files=[{name:'corrupt.wav',size:46,arrayBuffer:async()=>new ArrayBuffer(46)}];
  await file.listeners.change();
  check(name.textContent.includes('player.wav')&&elements.get('soundStatus').textContent.includes('PCM WAV'),'corrupt WAV did not show an error and retain prior configuration');
  file.files=[{name:'oversized.wav',size:5*1024*1024+1,arrayBuffer:async()=>sampleWav()}];
  await file.listeners.change();
  check(name.textContent.includes('player.wav')&&elements.get('soundStatus').textContent.includes('5 MiB'),'oversized replacement did not preserve prior sound');
  await reset.listeners.click();
  check(name.textContent.includes('player-hit.wav')&&name.textContent.includes('recorded default'),'reset did not restore recorded default');
  for(const row of root.children)await row.children[2].children[1].listeners.click();
  const fetchedCues=new Set(audio.fetches.filter(url=>url.startsWith('GET:/api/generated/audio/')).map(url=>url.split('/').pop()));
  check(['player_hit','arena_hit','player_below_zero','arena_below_zero'].every(cue=>fetchedCues.has(cue)),`all configured defaults were not fetched from the active scenario routes: ${audio.fetches.join(',')}`);
  check(audio.buffers.length===5,`custom preview plus four bundled previews did not start decoded buffers: starts=${audio.buffers.length} fetches=${audio.fetches.join(',')} status=${elements.get('soundStatus').textContent}`);
}
async function main() {
const event = { event_id: 'stable-1', action: 'Swing', outcome: 'hit',
  targets: [{ handle: 'opaque-target-1', name: 'Tobe (Arena)' },
            { handle: 'opaque-target-2', name: 'Ring mail' }],
  cues: ['arena_hit'] };
await verifySoundConfiguration();
audio.calls = 0;
audio.buffers.length = 0;
vm.runInContext('decodedFeedbackAudio.clear()', context);
const state = { audiovisual_events: [event] };
const before = JSON.stringify(state);
sandbox.__state = state;
vm.runInContext("presentNativeFeedback(globalThis.__state,'render')", context);
vm.runInContext("presentNativeFeedback(globalThis.__state,'render')", context);
check(elements.get('eventFeedback').children.length === 0, 'ordinary render replayed historical feedback');
check(audio.calls === 0, 'ordinary render played audio');
sandbox.__state = { audiovisual_events_delta: [{ ...event, event_id: 'stable-1' }] };
vm.runInContext("presentNativeFeedback(globalThis.__state,'progression')", context);
const live = elements.get('eventFeedback');
check(live.children.length === 3, 'cursor-only live progression did not show one event and both affected entities');
check(live.children[1].dataset.entityHandle === 'opaque-target-1'
  && live.children[2].dataset.entityHandle === 'opaque-target-2', 'affected Entity indications lost distinct identity');
await new Promise(setImmediate);
check(audio.calls === 1, 'cursor-only live progression did not play the role-specific bundled cue once');
vm.runInContext("presentNativeFeedback(globalThis.__state,'progression')", context);
await new Promise(setImmediate);
check(live.children.length === 3 && audio.calls === 1, 'repeated progression replayed a committed event');
sandbox.__event = event;
const replayed = vm.runInContext('window.arenaPresentFeedbackReplayBatch([globalThis.__event])', context);
await new Promise(setImmediate);
check(replayed === 1 && audio.calls === 2, 'explicit replay could not present the same historical cue');
check(elements.get('eventFeedback').children.length === 3, 'replay lost separate affected Entity indications');
check(JSON.stringify(state) === before, 'presentation mutated event or simulation input');
check(vm.runInContext('window.arenaPresentFeedbackReplayBatch(null)', context) === 0,
  'replay consumer did not safely reject non-array input');
await vm.runInContext('feedbackMuted=true; playObserverCue("arena_hit")', context);
vm.runInContext("presentNativeFeedback(globalThis.__state,'render')", context);
check(audio.calls === 2 && elements.get('feedbackMute').attributes['aria-pressed'] === 'true',
  'mute state did not suppress playback or expose the button pressed state');
check(page.includes("$('feedbackMute').addEventListener('change'"),
  'shipped mute control is not connected to presentation state');
audio.fail = true;
await vm.runInContext("playObserverCue('arena_hit')", context);
check(JSON.stringify(state) === before, 'audio failure mutated simulation input');
console.log(JSON.stringify({ renderSilent: true, liveOnce: true, replaySeparate: true,
  distinctTargets: true, simulationUnchanged: true, audioFailureContained: true,
  muteWorks: true, localDefaultWavs: true, audioCalls: audio.calls }));
}
main().catch(error => { console.error(error.stack || error); process.exitCode = 1; });
