'use strict';
const fs = require('node:fs');
const vm = require('node:vm');
const page = fs.readFileSync(process.argv[2], 'utf8');
const start = page.indexOf('function drawFacingMarker(ctx,x,y,facing,stale=false)');
const end = page.indexOf('\nfunction clearMapBeingHover()', start);
if (start < 0 || end < 0) throw Error('shipped map renderer was not found');
const drawn = [];
const ctx = new Proxy({}, { get: (target, key) => target[key] || (target[key] = key === 'fillText' ? value => drawn.push(String(value)) : () => {}) });
const canvas = { clientWidth: 800, clientHeight: 500, getContext: () => ctx };
const context = {
  Math, Number, Array, String, Object, Infinity,
  document: { getElementById: id => id === 'map' ? canvas : null },
  window: { devicePixelRatio: 1 },
  $: id => id === 'map' ? canvas : null,
  currentView: null, mapView: null,
};
vm.createContext(context);
vm.runInContext(page.slice(start, end), context);
context.draw({
  state: 'active',
  map: {
    width_cells: 2, height_cells: 2, origin_offset_meters: [0, 0],
    column_step_meters: 1, row_step_meters: 1, odd_column_offset_meters: 0.5,
    hex_vertex_offsets_meters: [[.5,0],[.25,.433],[-.25,.433],[-.5,0],[-.25,-.433],[.25,-.433]],
    column_row_ranges: [[0, [[0,1]]], [1, [[0,1]]]],
  },
  player: { name: 'Player', position_meters: {x: 0,y:0,z:0}, hex_facing: 0 },
  entities: [
    {category:'object',name:'Visible Rock',icon_family:'misc',currently_observable:true,position_meters:{x:.3,y:.2,z:0}},
    {category:'object',name:'Stale Hidden Rock',icon_family:'misc',currently_observable:false,position_meters:{x:.7,y:.2,z:0}},
    {category:'being',name:'Last Known Being',icon_family:'being',currently_observable:false,hex_facing:2,position_meters:{x:.5,y:.4,z:0}},
  ],
  movement_plan: null,
});
if (!drawn.includes('Visible Rock')) throw Error('current observer evidence Object was omitted from the map');
if (drawn.includes('Stale Hidden Rock')) throw Error('map redraw exposed a noncurrent Object location');
if (!drawn.includes('Last Known Being')) throw Error('adopted last-known Being map evidence was removed');
console.log(JSON.stringify({currentObjectDrawn:true,hiddenObjectWithheld:true,lastKnownBeingPreserved:true}));
