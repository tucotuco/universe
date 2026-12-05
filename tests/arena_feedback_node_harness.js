'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const page = fs.readFileSync(process.argv[2], 'utf8');
const from = page.indexOf('let arenaAudioContext=');
const to = page.indexOf("show=function(s,feedbackContext='render')", from);
if (from < 0 || to < 0) throw Error('missing shipped audiovisual presentation section');

class Element {
  constructor(tag = 'div') {
    this.tagName = tag.toUpperCase(); this.children = []; this.parentNode = null;
    this.dataset = {}; this.attributes = {}; this.textContent = ''; this.className = '';
  }
  appendChild(child) {
    if (!child || !child.tagName) throw new TypeError('appendChild requires a DOM node');
    if (child.parentNode) child.remove();
    this.children.push(child); child.parentNode = this; return child;
  }
  replaceChildren(...nodes) { for (const child of this.children) child.parentNode = null; this.children = []; for (const node of nodes) this.appendChild(node); }
  setAttribute(name, value) { this.attributes[name] = String(value); }
  remove() { if (!this.parentNode) return; const i = this.parentNode.children.indexOf(this); if (i < 0) throw Error('invalid parent-child state'); this.parentNode.children.splice(i, 1); this.parentNode = null; }
}
const elements = new Map(['eventFeedback', 'feedbackMute'].map(id => [id, new Element()]));
const audio = { calls: 0, fail: false };
class AudioContextMock {
  constructor() { this.state = 'running'; this.currentTime = 0; this.destination = {}; }
  createOscillator() { return { type: '', frequency: { setValueAtTime() {} }, connect() {}, start() { audio.calls++; if (audio.fail) throw Error('mock audio failure'); }, stop() {} }; }
  createGain() { return { gain: { setValueAtTime() {}, exponentialRampToValueAtTime() {} }, connect() {} }; }
  resume() { return Promise.resolve(); }
}
const sandbox = {
  document: { createElement: tag => new Element(tag), getElementById: id => elements.get(id) },
  $: id => elements.get(id),
  window: { AudioContext: AudioContextMock, addEventListener() {} },
  localStorage: { getItem() { return null; }, setItem() {} },
  console, Set, Array, Math, String, Number, Object, JSON, Error, TypeError,
  show() {},
};
const context = vm.createContext(sandbox);
vm.runInContext(page.slice(from, to), context);
function check(condition, message) { if (!condition) throw Error(message); }

const event = { event_id: 'stable-1', action: 'Swing', outcome: 'hit',
  targets: [{ handle: 'opaque-target-1', name: 'Tobe (Arena)' },
            { handle: 'opaque-target-2', name: 'Ring mail' }],
  cues: ['impact', 'vocal', 'injury_worsened'] };
const state = { audiovisual_events: [event] };
const before = JSON.stringify(state);
sandbox.__state = state;
vm.runInContext("presentNativeFeedback(globalThis.__state,'render')", context);
vm.runInContext("presentNativeFeedback(globalThis.__state,'render')", context);
check(elements.get('eventFeedback').children.length === 0, 'ordinary render replayed historical feedback');
check(audio.calls === 0, 'ordinary render played audio');
sandbox.__state = { audiovisual_events: [{ ...event, event_id: 'stable-2' }] };
vm.runInContext("presentNativeFeedback(globalThis.__state,'progression')", context);
const live = elements.get('eventFeedback');
check(live.children.length === 3, 'live progression did not show one event and both affected entities');
check(live.children[1].dataset.entityHandle === 'opaque-target-1'
  && live.children[2].dataset.entityHandle === 'opaque-target-2', 'affected Entity indications lost distinct identity');
check(audio.calls === 3, 'live progression did not play each evidence-backed cue once');
vm.runInContext("presentNativeFeedback(globalThis.__state,'progression')", context);
check(live.children.length === 3 && audio.calls === 3, 'repeated progression replayed a committed event');
sandbox.__event = event;
const replayed = vm.runInContext('window.arenaPresentFeedbackReplayBatch([globalThis.__event])', context);
check(replayed === 1 && audio.calls === 6, 'explicit replay could not present the same historical cues');
check(elements.get('eventFeedback').children.length === 3, 'replay lost separate affected Entity indications');
check(JSON.stringify(state) === before, 'presentation mutated event or simulation input');
check(vm.runInContext('window.arenaPresentFeedbackReplayBatch(null)', context) === 0,
  'replay consumer did not safely reject non-array input');
vm.runInContext('feedbackMuted=true; playObserverCue("impact")', context);
check(audio.calls === 6, 'mute state did not suppress playback');
check(page.includes("$('feedbackMute').addEventListener('click'"),
  'shipped mute control is not connected to presentation state');
audio.fail = true;
vm.runInContext("playObserverCue('impact')", context);
check(JSON.stringify(state) === before, 'audio failure mutated simulation input');
console.log(JSON.stringify({ renderSilent: true, liveOnce: true, replaySeparate: true,
  distinctTargets: true, simulationUnchanged: true, audioFailureContained: true,
  muteWorks: true, audioCalls: audio.calls }));
