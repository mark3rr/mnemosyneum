// Mnemosyneum Slicer (ADR-0201). Dedicated worker opened by /slicer.html.
// Send {gcode: Blob} once, then {layer: index} for a zero-based layer.
// Index the linear Marlin output of our profiles locally. No network or libraries.
"use strict";

let source = "";
const layers = [];

// Keep the full modal state across layer boundaries. A Z hop without deposition
// is travel, and a stationary positive E is a restart, neither adds a layer.
function walk(start, end, state, deposit) {
  const parameter = /([XYZE])([+-]?(?:\d+\.?\d*|\.\d+))/g;
  for (let offset = start, next; offset < end; offset = next) {
    const newline = source.indexOf("\n", offset);
    next = newline < 0 ? end : newline + 1;
    let line = source.slice(offset, next).trim();
    if (line.startsWith(";TYPE:")) {
      state.kind = /support/i.test(line) ? 2 : /fill|bridge/i.test(line) ? 1 : 0;
      continue;
    }
    if (!line || line[0] === ";") continue;
    const comment = line.indexOf(";");
    if (comment >= 0) line = line.slice(0, comment);
    const command = /^[GM]\d+/.exec(line)?.[0];
    switch (command) {
      case "G90": state.relative = state.relativeE = false; continue;
      case "G91": state.relative = state.relativeE = true; continue;
      case "M82": state.relativeE = false; continue;
      case "M83": state.relativeE = true; continue;
      case "G92": case "G0": case "G1": break;
      default: continue;
    }

    const move = command !== "G92";
    let {x, y, z, e} = state;
    for (let match; (match = parameter.exec(line));) {
      const value = Number(match[2]);
      if (!Number.isFinite(value)) continue;
      switch (match[1]) {
        case "X": x = move && state.relative ? x + value : value; break;
        case "Y": y = move && state.relative ? y + value : value; break;
        case "Z": z = move && state.relative ? z + value : value; break;
        case "E": e = move && state.relativeE ? e + value : value; break;
      }
    }
    if (move && e > state.e && (x !== state.x || y !== state.y)) {
      deposit(offset, state, x, y, z);
    }
    state.x = x; state.y = y; state.z = z; state.e = e;
  }
}

// Store only the G-code text, one checkpoint per layer, and a shared view box.
// The same XY scale across all layers makes changes in shape easy to see.
function indexLayers() {
  layers.length = 0;
  let left = Infinity, bottom = Infinity, right = -Infinity, top = -Infinity;
  const initial = {x:0, y:0, z:0, e:0, kind:0, relative:false, relativeE:false};
  walk(0, source.length, initial, (offset, state, x, y, z) => {
    const last = layers[layers.length - 1];
    if (!last || Math.abs(z - last.z) > 0.001) {
      if (last) last.end = offset;
      layers.push({start:offset, end:source.length, state:{...state}, z, count:0});
    }
    layers[layers.length - 1].count++;
    left = Math.min(left, state.x, x);
    bottom = Math.min(bottom, state.y, y);
    right = Math.max(right, state.x, x);
    top = Math.max(top, state.y, y);
  });
  const duration = /^; *estimated printing time(?: \(normal mode\))? *= *([^\r\n]+)/im.exec(source)?.[1];
  const grams = /^; *filament used \[g\] *= *([\d.]+)/im.exec(source)?.[1];
  const mm = /^; *filament used \[mm\] *= *([\d.]+)/im.exec(source)?.[1];
  return {count:layers.length, bounds:{left, bottom, right, top}, duration, grams, mm};
}

self.onmessage = async ({data}) => {
  if (data.gcode) {
    try {
      source = await data.gcode.text();
      self.postMessage(indexLayers());
    } catch {
      self.postMessage({count:0});
    }
    return;
  }
  const layer = layers[data.layer];
  if (!layer) return;
  // Transfer ownership of this layer alone to the canvas, without a second copy.
  const paths = new Float32Array(layer.count * 5);
  let i = 0;
  walk(layer.start, layer.end, {...layer.state}, (_, state, x, y) => {
    paths[i++] = state.kind;
    paths[i++] = state.x; paths[i++] = state.y;
    paths[i++] = x; paths[i++] = y;
  });
  self.postMessage({layer:data.layer, z:layer.z, paths}, [paths.buffer]);
};
