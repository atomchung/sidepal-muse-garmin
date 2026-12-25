// Runs a watch face's Monkey C in Node, without the Connect IQ simulator and its window. The same file for
// every face: tools/core.json says where its parts are, and tests/Face.mc makes its view.
//
//   node --expose-internals tools/face-runtime.cjs test [name ...]
//   node --expose-internals tools/face-runtime.cjs draw shots.json < scenes
//
// From Wrist Core, FACE_ROOT is the folder of the face.
// FACE_LANG=zht, zhs, jpn or fre picks another language. English is the default.
//
// Monkey C is close to JavaScript. This converts the source, supplies the few Toybox calls the face
// uses, and records drawing calls for tools/draw_face.py. It cannot show memory use, timing, missing
// device functions or type errors: monkeyc and the simulator remain the final check.
'use strict';
const fs = require('fs'), vm = require('vm'), path = require('path'), crypto = require('crypto');
const acorn = require('internal/deps/acorn/acorn/dist/acorn');
const ROOT = path.resolve(process.env.FACE_ROOT || path.join(__dirname, '..'));
const FACE = JSON.parse(fs.readFileSync(path.join(ROOT, 'tools/core.json'), 'utf8'));
const folder = kind => path.join(ROOT, FACE.folders[kind]);
// Resource files of the face in one folder, inner folders included.
const xmlIn = dir => fs.existsSync(dir) ? fs.readdirSync(dir, { recursive: true }).filter(n => n.endsWith('.xml')).sort().map(n => path.join(dir, n)) : [];

// ---- Monkey C to JavaScript ----

function tokens(source) {
  const rule = /\/\/[^\n]*|\/\*[\s\S]*?\*\/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|0x[0-9A-Fa-f]+|\d+\.\d+|\d+|[A-Za-z_$][\w$]*|=>|==|!=|<=|>=|&&|\|\||\+\+|--|[-+*/%&|]=|<<|>>|\s+|./g;
  return source.match(rule).filter(t => !/^\/[/*]/.test(t)).map(t => /^\s+$/.test(t) ? (t.includes('\n') ? '\n' : ' ') : t);
}
const blank = t => t === ' ' || t === '\n';

function convert(source) {
  const list = tokens(source).filter((t, i, all) => t !== ' ' || (/\w$/.test(all[i - 1] || '') && /^\w/.test(all[i + 1] || '')) || /^[-+]/.test(all[i + 1] || ''));
  const out = [], tests = [];
  const before = () => { let i = out.length - 1; while (i >= 0 && blank(out[i])) i--; return i < 0 ? '' : out[i]; };
  for (let i = 0; i < list.length; i++) {
    const t = list[i];
    if (t === 'import' || t === 'using') { while (list[i] !== ';') i++; continue; }
    if (t === '(' && list[i + 1] === ':' && ['', ';', '}', '{'].includes(before())) {  // annotation
      let depth = 0; const from = i;
      do { if (list[i] === '(') depth++; if (list[i] === ')') depth--; i++; } while (depth);
      if (list[from + 2] === 'test') { while (list[i] !== 'function') i++; tests.push(list.slice(i + 1).find(x => !blank(x))); }
      i--; continue;
    }
    if (t === 'as' && /^(\s|\))$/.test(list[i - 1] || '')) {  // type
      const type = () => { while (blank(list[i + 1])) i++; i++; while (list[i + 1] === '.') i += 2; };
      type();
      for (;;) { let j = i + 1; while (blank(list[j])) j++; if (list[j] !== 'or') break; i = j; type(); }
      continue;
    }
    if (t === ':' && /^[A-Za-z_]/.test(list[i + 1] || '') && ['(', '{', ',', '=', '=>', ':', '==', '!=', '?', '[', 'return', '&&', '||'].includes(before())) {
      out.push(JSON.stringify(list[++i])); continue;
    }
    out.push(t);
  }
  return { code: out.map(t => t === '=>' ? ':' : t === 'instanceof' ? ' instanceof ' : t).join('').replace(/\]b\b/g, ']').replace(/\.length\(\)/g, '.size()')  .replace(/\bnew\s*\[([^\]]+)\]/g, 'new Array($1).fill(null)').replace(/(\w+) has:(\w+)/g, '("$2" in $1)')
    .replace(/\benum\s*\{([^}]*)\}/g, (_, names) => `var ${names.split(',').map((n, i) => `${n.trim()}=${i}`).join(',')};`), tests };
}

function block(text, open) {  // index after the brace that closes the one at `open`
  let depth = 0, quoted = false;
  for (let i = open; i < text.length; i++) {
    const c = text[i];
    if (quoted) { if (c === '\\') i++; else if (c === '"') quoted = false; continue; }
    if (c === '"') quoted = true; else if (c === '{') depth++; else if (c === '}' && !--depth) return i + 1;
  }
  throw new Error('unbalanced braces');
}

// Integer division drops the remainder in Monkey C. A side written with a decimal point or a Math call is a float.
function integers(code) {
  const edits = [];
  const real = n => {
    if (!n || typeof n !== 'object') return false;
    if (n.type === 'Literal') return typeof n.value === 'number' && n.raw.includes('.');
    if (n.type === 'CallExpression') {
      const f = n.callee;
      if (f.type === 'MemberExpression' && f.property.name === 'toNumber') return false;
      return f.type === 'MemberExpression' && f.object.name === 'Math' && /^(sin|cos|sqrt)$/.test(f.property.name);
    }
    if (n.type === 'BinaryExpression') return real(n.left) || real(n.right);
    if (n.type === 'UnaryExpression') return real(n.argument);
    if (n.type === 'ConditionalExpression') return real(n.consequent) || real(n.alternate);
    return false;
  };
  const visit = n => {
    if (Array.isArray(n)) return n.forEach(visit);
    if (!n || typeof n.type !== 'string') return;
    if (n.type === 'BinaryExpression' && n.operator === '/' && !real(n)) {
      const mid = code.indexOf('/', n.left.end);
      edits.push([n.start, 0, ' $div('], [mid, 1, ','], [n.end, 0, ')']);
    }
    for (const key in n) if (key !== 'type' && n[key] && typeof n[key] === 'object') visit(n[key]);
  };
  try { acorn.parse(code, { ecmaVersion: 'latest', sourceType: 'script' }); } catch (e) { console.error(code.split('\n').slice(e.loc.line - 3, e.loc.line + 1).join('\n')); throw e; }
  visit(acorn.parse(code, { ecmaVersion: 'latest', sourceType: 'script' }));
  edits.sort((a, b) => b[0] - a[0] || b[1] - a[1]);
  for (const [at, cut, text] of edits) code = code.slice(0, at) + text + code.slice(at + cut);
  return code;
}

function compile(source) {
  const { code, tests } = convert(source);
  const classes = {};
  let out = '', rest = code, m;
  const locals = text => text.replace(/\bvar\b/g, 'let');
  const signature = /function\s+(\w+)\s*\(([^)]*)\)\s*\{/;
  // A module holds constants and tables.
  while ((m = /\bmodule\s+(\w+)\s*\{/.exec(rest))) {
    const open = m.index + m[0].length - 1, end = block(rest, open), body = rest.slice(open + 1, end - 1);
    const names = acorn.parse(body, { ecmaVersion: 'latest' }).body.flatMap(d => (d.declarations || []).map(v => v.id.name));
    out += rest.slice(0, m.index).replace(/\bconst\b/g, 'var') + `var ${m[1]}=(()=>{${body};return {${names}};})();\n`;
    rest = rest.slice(end);
  }
  while ((m = /\bclass\s+(\w+)(?:\s+extends\s+([\w.]+))?\s*\{|\bfunction\s+(\w+)\s*\(([^)]*)\)\s*\{/.exec(rest))) {
    const open = m.index + m[0].length - 1, end = block(rest, open);
    out += rest.slice(0, m.index).replace(/\bconst\b/g, 'var');  // Constants outside every class.
    if (m[3]) { out += `function ${m[3]}(${m[4]})${locals(rest.slice(open, end))}\n`; rest = rest.slice(end); continue; }
    const [, name, base = '$Object'] = m;
    classes[name] = base;
    let body = rest.slice(open + 1, end - 1), fields = '', methods = '', f;
    while ((f = signature.exec(body))) {
      const start = f.index + f[0].length - 1, stop = block(body, start);
      fields += body.slice(0, f.index);
      const inner = locals(body.slice(start + 1, stop - 1))
        .replace(new RegExp(`\\b(${base.split('.').pop().replace('$', '\\$')})\\.(\\w+)\\((\\)?)`, 'g'),
          (_, b, fn, close) => `$base.${b}.prototype.${fn}.call(this${close ? ')' : ','}`);
      // Parameters are bound inside `with`, so that they hide fields of the same name.
      methods += `${name}.prototype.${f[1]}=function(...$a){const self=this;with(this){let [${f[2]}]=$a;{${inner}\n}}};\n`;
      body = body.slice(stop);
    }
    fields += body;
    // `var a,b=1;` in a class: every name becomes a field, null unless set.
    const inits = [];
    for (const d of acorn.parse(fields, { ecmaVersion: 'latest' }).body) {
      for (const v of d.declarations || []) inits.push(`this.${v.id.name}=${v.init ? fields.slice(v.init.start, v.init.end) : 'null'};`);
    }
    out += `var ${name}=$class(${JSON.stringify(name)},()=>${base},function(){with(this){${inits.join('')}}});\n${methods}`;
    rest = rest.slice(end);
  }
  out += rest.replace(/\bconst\b/g, 'var');
  return { code: integers(out), tests, classes };
}

// ---- Toybox ----

const extend = (type, members) => { for (const k in members) Object.defineProperty(type.prototype, k, { value: members[k], enumerable: false, writable: true, configurable: true }); };
class Char { constructor(c) { this.c = c; } toNumber() { return this.c.codePointAt(0); } toString() { return this.c; } }
extend(Object, { size() { return Object.keys(this).length; }, hasKey(k) { return Object.prototype.hasOwnProperty.call(this, k); }, put(k, v) { this[k] = v; }, remove(k) { delete this[k]; }, keys() { return Object.keys(this); }, equals(o) { return this.valueOf() === (o == null ? o : o.valueOf()); } });
extend(Array, { size() { return this.length; }, add(v) { this.push(v); return this; }, addAll(v) { this.push(...v); return this; } });
// Bitmaps are their resource names here. A PNG keeps its size at bytes 16 and 20.
const bitmaps = {};
for (const file of xmlIn(folder('resources'))) {
  for (const [tag] of fs.readFileSync(file, 'utf8').matchAll(/<bitmap [^>]*>/g)) {
    bitmaps[/\bid="(\w+)"/.exec(tag)[1]] = { file: path.join(path.dirname(file), /filename="([^"]+)"/.exec(tag)[1]), full: tag.includes('automaticPalette="false"') };
  }
}
const tables = {};
for (const file of xmlIn(folder('resources'))) {
  for (const [, id, name] of fs.readFileSync(file, 'utf8').matchAll(/<jsonData id="(\w+)" filename="([^"]+)"/g)) tables[id] = path.join(path.dirname(file), name);
}
const side = (name, at) => fs.readFileSync(bitmaps[name].file).readUInt32BE(at);
extend(String, { getWidth() { return side(this, 16); }, getHeight() { return side(this, 20); }, size() { return this.length; }, find(s) { const i = this.indexOf(s); return i < 0 ? null : i; }, toCharArray() { return [...this].map(c => new Char(c)); }, toNumber() { return /^[-+]?\d+/.test(this) ? parseInt(this, 10) : null; } });
extend(Number, {
  toNumber() { return Math.trunc(this); }, toFloat() { return +this; }, abs() { return Math.abs(this); },
  format(f) { const [, zero, width, kind] = /^%(0?)(\d*)([dx])$/.exec(f); return Math.trunc(this).toString(kind === 'x' ? 16 : 10).padStart(+width || 0, zero || ' '); },
});

const copy = v => v == null ? null : JSON.parse(JSON.stringify(v));
const clock = { ms: 5000, epoch: Math.floor(Date.UTC(2026, 11, 22, 2, 9, 0) / 1000) };
const state = { storage: {}, properties: {}, last: null, next: null, seed: 7, requests: [], power: 1, timers: new Set() };
const defaults = () => {
  for (const file of xmlIn(folder('resources'))) {
    for (const [, id, type, value] of fs.readFileSync(file, 'utf8').matchAll(/<property id="(\w+)" type="(\w+)">([^<]*)</g)) {
      state.properties[id] = type === 'boolean' ? value === 'true' : type === 'number' ? +value : value;
    }
  }
};
const widths = JSON.parse(process.env.FACE_FONTS || '{}');
// The fixed words of the watch's language, with English behind them as on a watch.
const LANG = process.env.FACE_LANG || 'eng', words = {}, seen = new Set();
if (!FACE.languages.includes(LANG)) throw new Error(`no such language: ${LANG}`);
for (const place of [folder('resources'), ...(LANG === 'eng' ? [] : [`${folder('resources')}-${LANG}`])]) {
  for (const [, id, text] of xmlIn(place).map(n => fs.readFileSync(n, 'utf8')).join('').matchAll(/<string id="(\w+)">([^<]*)</g)) {
    // The compiler keeps one of two strings with the same name and says nothing.
    if (seen.has(place + id)) throw new Error(`two strings named ${id} in ${place}`);
    seen.add(place + id); words['@' + id] = text.replace('&gt;', '>').replace('&amp;', '&');
  }
}
// The face's own fonts, measured from the files that go on a 454 px watch, or from the only ones it has.
const own = {};
const fontFile = f => [`${folder('resources')}-round-454x454/${f}.fnt`, `${folder('resources')}/${f}.fnt`].find(n => fs.existsSync(n));
const ownWidth = (s, f) => {
  own[f] ??= Object.fromEntries([...fs.readFileSync(fontFile(f.slice(4)), 'utf8')
    .matchAll(/char id=(\d+) .*xadvance=(\d+)/g)].map(m => [String.fromCharCode(m[1]), +m[2]]));
  return [...s].reduce((n, c) => { if (!(c in own[f])) throw new Error(`${f} has no ${c}`); return n + own[f][c]; }, 0);
};
const textWidth = (s, f) => f.startsWith('own:') ? ownWidth(s, f) : [...s].reduce((n, c) => n + ((widths[f] || {})[c] ?? parseInt(f.split(':')[1], 10) * (f.startsWith('cjk') ? .7 : 1) * (c.charCodeAt(0) > 127 ? 1 : f.startsWith('condensed') ? .42 : .5)), 0);

class Dc {
  constructor(ops) { this.ops = ops; }
  getTextWidthInPixels(s, f) { return Math.round(textWidth(s, f)); }
}
for (const n of ['setColor', 'setPenWidth', 'setAntiAlias', 'clear', 'drawText', 'drawLine', 'drawArc', 'drawCircle', 'fillCircle', 'fillEllipse', 'drawEllipse', 'fillPolygon',
  'fillRectangle', 'fillRoundedRectangle', 'drawRoundedRectangle', 'drawBitmap', 'setClip', 'clearClip']) {
  Dc.prototype[n] = function (...a) {
    if (a.some(v => v === undefined || Number.isNaN(v))) throw new Error(`${n} got a missing number: ${a}`);
    this.ops.push([n, ...a.map(v => copy(v))]);
  };
}
// A watch ends the face when drawBitmap2 gets a bitmap with a reduced palette. The simulator does not.
Dc.prototype.drawBitmap2 = function (x, y, b, o) {
  if (typeof b === 'string' && !bitmaps[b].full) throw new Error(`drawBitmap2 got ${b}, which has a reduced palette`);
  const art = typeof b === 'string' ? b : { width: b.getWidth(), height: b.getHeight(), ops: copy(b.ops) };
  this.ops.push(['drawBitmap2', x, y, art, o.transform ? o.transform.scale : 1, o.tintColor ?? null, o.filterMode === G.Graphics.FILTER_MODE_POINT, o.transform && o.transform.m || null, o.bitmapX === undefined ? null : [o.bitmapX, o.bitmapY, o.bitmapWidth, o.bitmapHeight]]);
};

const G = {
  $div: (a, b) => { const q = a / b; return Number.isInteger(a) && Number.isInteger(b) ? Math.trunc(q) : q; },
  $class(name, base, fields) {
    const make = function (...args) {
      // Connect IQ gives a class without its own initialize() one that takes no arguments.
      if (args.length && !Object.hasOwn(make.prototype, 'initialize')) throw new Error(`Too Many Arguments Error: new ${name}()`);
      // Nor does it run the one it inherits.
      fieldsOf(make, this); if (Object.hasOwn(make.prototype, 'initialize')) this.initialize(...args); };
    make.$base = base; make.$fields = fields;
    Object.setPrototypeOf(make.prototype, base().prototype);
    if (base() !== G.$Object) G.$base[base().$name || base().name] = base();
    make.$name = name; G.$base[name] = make;
    make.prototype.method = function (n) { return (...a) => this[n](...a); };
    return make;
  },
  $Object: class {}, $base: {},
};
function fieldsOf(make, self) { if (make.$base) { fieldsOf(make.$base(), self); make.$fields.call(self); } }
const view = name => { const c = class { initialize() {} onLayout() {} }; Object.defineProperty(c, 'name', { value: name }); G.$base[name] = c; return c; };
class Moment { constructor(s) { this.s = s; } value() { return this.s; } }
class Duration { constructor(s) { this.s = s; } value() { return this.s; } }
G.System = {
  getTimer: () => clock.ms, println(t) { if (process.env.FACE_LOG) console.log('  ' + t); }, getClockTime: () => { const d = new Date((clock.epoch + 8 * 3600) * 1000 + clock.ms); return { hour: d.getUTCHours(), min: d.getUTCMinutes(), sec: d.getUTCSeconds() }; }, getDisplayMode: () => state.power, DISPLAY_MODE_HIGH_POWER: 1, UNIT_STATUTE: 1,
  getDeviceSettings: () => ({ is24Hour: false, temperatureUnits: 0, screenWidth: 454, screenHeight: 454, requiresBurnInProtection: process.env.FACE_MIP !== '1' }), getSystemStats: () => ({ battery: 50.0 }), ServiceDelegate: view('ServiceDelegate'),
};
G.Time = {
  now: () => new Moment(clock.epoch + Math.floor(clock.ms / 1000)), today: () => new Moment(Math.floor((clock.epoch + 8 * 3600) / 86400) * 86400 - 8 * 3600), Moment, Duration, FORMAT_SHORT: 0,
  Gregorian: { info(m) { const d = new Date((m.value() + 8 * 3600) * 1000); return { hour: d.getUTCHours(), min: d.getUTCMinutes(), sec: d.getUTCSeconds(), day: d.getUTCDate(), month: d.getUTCMonth() + 1, day_of_week: d.getUTCDay() + 1 }; } },
};
G.Application = {
  AppBase: view('AppBase'),
  Storage: { getValue: k => copy(state.storage[k]), setValue(k, v) { state.storage[k] = copy(v); }, deleteValue(k) { delete state.storage[k]; } },
  // A property the face does not declare ends it.
  Properties: { getValue(k) { if (!(k in state.properties)) throw new Error(`InvalidKeyException: ${k}`); return state.properties[k]; }, setValue(k, v) { this.getValue(k); state.properties[k] = v; } },
};
G.Background = {
  getLastTemporalEventTime: () => state.last == null ? null : new Moment(state.last), getTemporalEventRegisteredTime: () => state.next, exit() {},
  registerForTemporalEvent(at) {
    if (at instanceof Moment && state.last != null && at.value() < state.last + 300) throw new Error('InvalidBackgroundTimeException');
    state.next = at;
  },
};
G.Communications = { REQUEST_CONTENT_TYPE_JSON: 1, HTTP_REQUEST_METHOD_GET: 1, HTTP_REQUEST_METHOD_PUT: 2, HTTP_REQUEST_METHOD_POST: 3, HTTP_RESPONSE_CONTENT_TYPE_JSON: 0, makeWebRequest(...a) { state.requests.push(a.slice(0, 2)); } };
// Bytes are plain arrays here. Garmin keeps the lowest byte of a number first, in keys and in the secret they share.
const turned = bytes => { const out = []; for (let i = 0; i < bytes.length; i += 32) out.push(...[...bytes.slice(i, i + 32)].reverse()); return out; };
const keyOf = bytes => ({ getBytes: () => [...bytes] });
const curve = secret => { const e = crypto.createECDH('prime256v1'); if (secret) e.setPrivateKey(Buffer.from(turned(secret))); else e.generateKeys(); return e; };
G.Cryptography = {
  randomBytes: n => Array.from({ length: n }, () => random() >> 16 & 255),
  HASH_SHA256: 1, CIPHER_AES256: 1, MODE_CBC: 1, KEY_PAIR_ELLIPTIC_CURVE_SECP256R1: 1, KEY_AGREEMENT_ECDH: 0,
  createPublicKey: (_, bytes) => keyOf(bytes),
  KeyPair: class { constructor(o) { this.e = curve(o.privateKey); }
    getPrivateKey() { return keyOf(turned([...Buffer.concat([Buffer.alloc(32), this.e.getPrivateKey()]).subarray(-32)])); }
    getPublicKey() { return keyOf(turned([...this.e.getPublicKey().subarray(1)])); } },
  KeyAgreement: class { constructor(o) { this.e = curve(o.privateKey.getBytes()); }
    addKey(k) { this.other = Buffer.from([4, ...turned(k.getBytes())]); } generateSecret() { return turned([...this.e.computeSecret(this.other)]); } },
  HashBasedMessageAuthenticationCode: class { constructor(o) { this.h = crypto.createHmac('sha256', Buffer.from(o.key)); }
    update(b) { this.h.update(Buffer.from(b)); } digest() { return [...this.h.digest()]; } },
  Cipher: class { constructor(o) { this.o = o; }
    decrypt(b) { const d = crypto.createDecipheriv('aes-256-cbc', Buffer.from(this.o.key), Buffer.from(this.o.iv)).setAutoPadding(false); return [...d.update(Buffer.from(b)), ...d.final()]; } },
};
G.StringUtil = { REPRESENTATION_BYTE_ARRAY: 'bytes', REPRESENTATION_STRING_BASE64: 'base64', REPRESENTATION_STRING_PLAIN_TEXT: 'utf8', CHAR_ENCODING_UTF8: 0,
  convertEncodedString(v, o) { const raw = o.fromRepresentation === 'bytes' ? Buffer.from(v) : Buffer.from(v, o.fromRepresentation); return o.toRepresentation === 'bytes' ? [...raw] : raw.toString(o.toRepresentation); } };
const random = () => state.seed = (state.seed * 1103515245 + 12345) & 0x7fffffff;
const math = Object.create(Math); math.rand = () => random() >> 8; math.srand = n => { state.seed = n & 0x7fffffff; };
G.ActivityMonitor = { getInfo: () => ({ steps: state.steps ?? 0, stepGoal: 10000 }), getHeartRateHistory: () => ({ next: () => ({ heartRate: 80 }) }) };
G.Activity = { getActivityInfo: () => ({ currentHeartRate: 80 }) };
G.Weather = { getCurrentConditions: () => ({ condition: 1, temperature: 16 }) };
['CLEAR', 'PARTLY_CLOUDY', 'MOSTLY_CLOUDY', 'RAIN', 'SNOW', 'WINDY', 'THUNDERSTORMS', 'WINTRY_MIX', 'FOG', 'HAZY', 'HAIL', 'SCATTERED_SHOWERS', 'SCATTERED_THUNDERSTORMS',
  'UNKNOWN_PRECIPITATION', 'LIGHT_RAIN', 'HEAVY_RAIN', 'LIGHT_SNOW', 'HEAVY_SNOW', 'LIGHT_RAIN_SNOW', 'HEAVY_RAIN_SNOW', 'CLOUDY', 'RAIN_SNOW', 'PARTLY_CLEAR', 'MOSTLY_CLEAR',
  'LIGHT_SHOWERS', 'SHOWERS', 'HEAVY_SHOWERS', 'CHANCE_OF_SHOWERS', 'CHANCE_OF_THUNDERSTORMS', 'MIST', 'DUST', 'DRIZZLE', 'TORNADO', 'SMOKE', 'ICE', 'SAND', 'SQUALL', 'SANDSTORM',
  'VOLCANIC_ASH', 'HAZE', 'FAIR'].forEach((n, i) => { G.Weather['CONDITION_' + n] = i; });
G.Weather.CONDITION_THIN_CLOUDS = 52; G.Weather.CONDITION_FLURRIES = 48;
G.Complications = { COMPLICATION_TYPE_STEPS: 4, COMPLICATION_TYPE_HEART_RATE: 1, COMPLICATION_TYPE_CURRENT_WEATHER: 2, COMPLICATION_TYPE_BATTERY: 3, COMPLICATION_TYPE_BODY_BATTERY: 23, getComplication: id => ({ value: id.type === 23 ? state.bodyBattery ?? null : null }), Id: class { constructor(t) { this.type = t; } }, exitTo(id) { state.page = id.type; } };
// A watch ends the face when a timer starts while it saves power. The simulator does not.
G.Timer = { Timer: class {
  start(f, ms, repeat) {
    if (state.power !== 1) throw new Error('Timer.start while saving power');
    if (!(ms >= 50)) throw new Error(`Timer.start with ${ms} ms`);
    if (!state.timers.has(this) && state.timers.size >= 3) throw new Error('Too Many Timers Error');
    Object.assign(this, { f, ms, repeat, at: clock.ms + ms }); state.timers.add(this);
  }
  stop() { this.f = null; state.timers.delete(this); }
} };
G.WatchUi = { WatchFace: view('WatchFace'), WatchFaceDelegate: view('WatchFaceDelegate'), requestUpdate() {}, loadResource(r) {
  if (r.startsWith('json:')) return JSON.parse(fs.readFileSync(tables[r.slice(5)], 'utf8'));
  if (r[0] !== '@') return r;
  if (!(r in words)) throw new Error(`no string ${r}`);
  return words[r];
} };
G.Rez = { Fonts: new Proxy({}, { get: (_, n) => 'own:' + n }), Drawables: new Proxy({}, { get: (_, n) => n }), JsonData: new Proxy({}, { get: (_, n) => 'json:' + n }), Strings: new Proxy({}, { get: (_, n) => '@' + n }) };
G.Graphics = {
  getVectorFont: o => o.font ? `${o.font.split(':')[0]}:${Math.round(o.font.split(':')[1] * o.scale)}` : `condensed:${o.size}`, FONT_XTINY: ['eng', 'fre'].includes(LANG) ? 'regular:35' : 'cjk:43', FONT_TINY: 'regular:44',
  FONT_SMALL: ['eng', 'fre'].includes(LANG) ? 'regular:49' : 'cjk:49', FONT_MEDIUM: 'regular:55', FONT_LARGE: 'regular:61', FONT_NUMBER_MILD: 'regular:75', FONT_NUMBER_MEDIUM: 'regular:100', FONT_NUMBER_HOT: 'regular:120',
  COLOR_TRANSPARENT: -1, ARC_COUNTER_CLOCKWISE: 0, ARC_CLOCKWISE: 1, TEXT_JUSTIFY_RIGHT: 0, TEXT_JUSTIFY_CENTER: 1, TEXT_JUSTIFY_LEFT: 2, TEXT_JUSTIFY_VCENTER: 4, FILTER_MODE_BILINEAR: 1, FILTER_MODE_POINT: 0,
  AffineTransform: class { setToScale(x) { this.scale = x; this.m = null; } setMatrix(m) { this.m = [...m]; } },
  // What is drawn on one shows where it is drawn. Asking for its Dc again starts over.
  createBufferedBitmap: ({ width, height }) => {
    const ops = [];
    return { ops, get() { return this; }, getDc() { ops.length = 0; return new Dc(ops); }, getWidth: () => width, getHeight: () => height };
  },
};
const Text = { [Symbol.hasInstance]: v => typeof v === 'string' };
G.Dictionary = { [Symbol.hasInstance]: v => v != null && typeof v === 'object' && !Array.isArray(v) };
G.Lang = { String: Text, Number: { [Symbol.hasInstance]: v => typeof v === 'number' && Number.isInteger(v) }, Array, format: (s, v) => s.replace(/\$(\d)\$/g, (_, n) => v[n - 1]) };
G.Test = { assert(ok) { if (!ok) throw new Error('ASSERTION FAILED'); } };
G.Toybox = G;

// Time passes, and every timer goes off when it is due.
function pass(ms) {
  const end = clock.ms + ms;
  for (;;) {
    const next = [...state.timers].filter(t => t.at <= end).sort((a, b) => a.at - b.at)[0];
    if (!next) break;
    clock.ms = next.at;
    if (next.repeat) next.at += next.ms; else state.timers.delete(next);
    next.f();
  }
  clock.ms = end;
}

const cameFrom = {};  // class -> file, without those of the tests
function loadFace(tests) {
  const files = [...fs.readdirSync(folder('source')).filter(n => n.endsWith('.mc')).sort().map(n => path.join(folder('source'), n)), ...tests];
  const parts = files.map(file => ({ file, ...compile(fs.readFileSync(file, 'utf8')) }));
  Object.assign(globalThis, G); globalThis.Math = math;
  // A class needs the one it extends first.
  const home = {}, done = new Set(), found = [];
  for (const part of parts) for (const name in part.classes) { home[name] = part; if (!tests.includes(part.file)) cameFrom[name] = path.basename(part.file); }
  const load = part => {
    if (done.has(part)) return;
    done.add(part);
    for (const base of Object.values(part.classes)) if (home[base] && home[base] !== part) load(home[base]);
    vm.runInThisContext(part.code, { filename: path.basename(part.file) });
    found.push(...part.tests);
  };
  parts.forEach(load);
  return found;
}
const testFiles = () => fs.readdirSync(folder('tests')).filter(n => n.endsWith('.mc')).sort().map(n => path.join(folder('tests'), n));
const reset = () => { Object.assign(state, { storage: {}, properties: {}, last: null, next: null, seed: 7, requests: [], power: 1, timers: new Set() }); clock.ms = 5000; defaults(); };

// What a face may write itself. The first take the place of an empty one in Wrist Core, the others go on with it.
const OPEN = ['zone', 'hitChoice', 'hitMore', 'hitWords', 'metricAt', 'newPerformance', 'react', 'comeTo', 'footerPress', 'onChosen',
  'finishLine', 'busy', 'onMoment', 'pairPage', 'pageRows', 'shownLook', 'awake', 'asleep', 'resetReaction', 'presentCue', 'resolve', 'holds'];
const GOES_ON = ['initialize', 'onShow', 'applySettings', 'pairingHint'];

// What only a real watch would show: it ends a face that starts a timer while saving power, and a timer that
// goes on in the dark costs battery. Every face goes through the same day.
// What FACE of this face offers to Muse.
function offered() {
  const read = 'import json,sys;sys.path.insert(0,"backend");import wink_muse as m;print(json.dumps(getattr(m,"FACE",None) or __import__("wrist_core").face_of(m)))';
  return JSON.parse(require('child_process').execFileSync('python3', ['-B', '-c', read], { cwd: ROOT }));
}
const checks = {
  neverMovesInTheDark() {
    const must = (ok, what) => { if (!ok) throw new Error(what); };
    const look = v => v.onUpdate(new Dc([]));
    const dark = (v, when) => { look(v); must(!v.lit && !v.moving && state.timers.size === 0, `${when}: ${state.timers.size} timers`); };
    const awake = (v, when) => { look(v); must(v.lit && v.moving && state.timers.size > 0 && state.timers.size < 3, `${when}: ${state.timers.size} timers`); };
    const live = (v, ms) => { for (let t = 0; t < ms; t += 500) { pass(500); look(v); } };
    const message = (id, extra) => newInbox({ id, text: 'Hello', expiresAt: clock.epoch + 1e6, durationSec: 8, action: 'none', ...extra });
    state.storage.watch = 'test';
    // The wearer picks the face, and the watch shows it while the screen is already dim.
    state.power = 0;
    let v = newFace(); v.onLayout(new Dc([])); dark(v, 'new'); v.onShow(); dark(v, 'shown dim');
    must(!v.press(...spot('character')), 'a hold in the dark did something'); dark(v, 'held');
    v.receive('linked'); v.applySettings(); message('a'); dark(v, 'a message');
    for (let day = 0; day < 40; day++) {
      state.power = 1; v.onExitSleep(); awake(v, 'raised');
      if (day % 3 === 0) message('m' + day, day % 2 ? { choices: ['Yes', 'No'] } : {});
      if (day % 4 === 1) v.press(...spot('character'));
      live(v, [500, 4000, 15000][day % 3]); awake(v, 'a while later');
      state.power = 0; v.onEnterSleep(); dark(v, 'lowered');
      pass(60000); dark(v, 'a minute later');
      if (day % 5 === 0) { v.onHide(); dark(v, 'another face'); v.onShow(); dark(v, 'back'); }
    }
    // The wearer changes faces with the screen on.
    state.power = 1; v = newFace(); v.onLayout(new Dc([])); v.onShow(); awake(v, 'shown bright'); live(v, 3000);
    v.onHide(); dark(v, 'left bright');
    // The watch saves power without saying so.
    state.power = 1; v = newFace(); state.power = 0; dark(v, 'no call at all');
    // It saves power and says so later, or says it is awake too early. Nothing may end the face, and it moves again.
    for (const press of [null, 'message', 'character']) {
      reset(); state.storage.watch = 'test';
      v = newFace(); v.onLayout(new Dc([])); v.onExitSleep(); message('late'); live(v, 1500);
      if (press) { v.press(...spot(press)); look(v); }
      state.power = 0; live(v, 6000); v.onEnterSleep(); dark(v, 'told late');
      v.onExitSleep(); live(v, 2000); must(state.timers.size === 0, 'a timer started before the watch was awake');
      state.power = 1; look(v); awake(v, 'awake after all');
      v.onHide(); dark(v, 'gone');
    }
  },
  // A function with the name of one of Wrist Core takes its place, and the compiler says nothing. That is either a
  // rule of its own or an accident that ends the face once the watch gets there.
  addsNoRuleOfItsOwn() {
    const core = ['WristInteraction.mc', 'WristController.mc'], wrong = [];
    const takes = fn => (/let \[([^\]]*)\]=\$a/.exec(String(fn))[1].match(/\w+/g) || []).length;
    let seen = 0;
    for (const [name, file] of Object.entries(cameFrom)) {
      const type = globalThis[name] || G.$base[name];
      if (core.includes(file) || !type) continue;
      const above = [];
      for (let b = type.$base && type.$base(); b && b.$base; b = b.$base()) if (core.includes(cameFrom[b.$name])) above.push(b);
      if (above.length) seen++;
      for (const fn of Object.getOwnPropertyNames(type.prototype)) {
        const from = above.find(b => Object.hasOwn(b.prototype, fn));
        if (!from || fn === 'constructor' || fn === 'method') continue;
        const goesOn = new RegExp(`\\$base\\.\\w+\\.prototype\\.${fn}\\.call\\(`).test(String(type.prototype[fn]));
        if (fn !== 'initialize' && takes(type.prototype[fn]) !== takes(from.prototype[fn])) wrong.push(`${name}.${fn} takes other arguments`);
        else if (!OPEN.includes(fn) && !(GOES_ON.includes(fn) && goesOn)) wrong.push(`${name}.${fn}`);
      }
    }
    if (seen < 2) throw new Error(`only ${seen} classes of the face stand on Wrist Core`);
    if (wrong.length) throw new Error('in the place of Wrist Core: ' + wrong.join(', '));
  },
  // The very first picture of a page already says what the next hold does. A face that asks before it has folded the
  // note says that the note ends here.
  saysWhatAHoldDoes() {
    const more = 'One two three four five six seven eight nine ten. '.repeat(9);
    for (const choices of [null, ['Yes', 'No']]) {
      reset(); state.storage.watch = 'test';
      newInbox({ id: 'a', text: 'Hello', more, expiresAt: clock.epoch + 1e6, durationSec: 30, ...(choices && { choices }) });
      const v = newFace(); v.onLayout(new Dc([])); v.onExitSleep(); v.onUpdate(new Dc([]));
      let pages = 0;
      do {
        v.known = null; v.press(...spot('message'));
        if (!v.opened) throw new Error('the note did not open');
        const drawn = []; v.onUpdate(new Dc(drawn)); pages++;
        const has = id => JSON.stringify(drawn).includes(JSON.stringify(v.line(G.Rez.Strings[id])).slice(1, -1));
        const last = v.leaf + 1 >= v.leaves();
        if (!has(last ? 'HoldClose' : 'HoldNext') || has(last ? 'HoldNext' : 'HoldClose')) throw new Error(`page ${pages} of ${v.leaves()} has the wrong hint`);
        if (last) break;
      } while (pages < 9);
      if (pages < 2) throw new Error('the note has one page only');
    }
  },
  // The watch hands a hold to the delegate. It may only turn the point into the size the face is drawn in.
  passesEveryHoldOn() {
    const app = Object.keys(cameFrom).map(n => globalThis[n] || G.$base[n]).find(t => t && Object.hasOwn(t.prototype, 'getInitialView'));
    const [v, keys] = new app().getInitialView();
    for (const lit of [true, false]) for (const answer of [true, false]) for (const name of ['character', 'header', 'left', 'right', 'message', 'words']) {
      const at = spot(name); let got = null;
      v.lit = lit; v.press = (x, y) => { got = [x, y]; return answer; };
      const said = keys.onPress({ getCoordinates: () => at, getType: () => 0 });
      if (String(got) !== String(at) || said !== answer) throw new Error(`a hold at ${at} arrived as ${got} and came back as ${said}`);
    }
  },
  // The relay drops a scene that FACE does not have, and nobody would notice. What Muse chose comes back under its name.
  reportsItsScene() {
    const looks = Object.keys(offered().looks || {}), told = [];
    for (const look of [null, ...looks]) {
      reset(); state.storage.watch = 'test';
      if (look) state.storage.performance = { action: Object.keys(offered().actions)[0], look, startedAt: clock.epoch, expiresAt: clock.epoch + 1e6 };
      const v = newFace(); v.onLayout(new Dc([])); v.onExitSleep();
      for (let i = 0; i < 3; i++) { v.onUpdate(new Dc([])); pass(500); }
      v.onEnterSleep();
      told.push((state.storage.look || [null])[0]);
    }
    if (told.every(name => name === null)) return; // A face need not say.
    if (told[0] !== null && !looks.includes(told[0])) throw new Error('not in FACE: ' + told[0]);
    const wrong = looks.filter((look, i) => told[i + 1] !== look);
    if (wrong.length) throw new Error('reported under another name: ' + wrong.join(', '));
  },
  // A name that Muse may use and the watch does not know would show nothing, and nobody would notice.
  showsWhatItOffers() {
    const face = offered();
    const play = (kind, pose) => {
      reset(); state.storage.watch = 'test';
      if (kind === 'mood') state.storage.performance = { ...pose, startedAt: clock.epoch, expiresAt: clock.epoch + 1e6 };
      else newInbox({ id: 'a', text: 'Hello', expiresAt: clock.epoch + 1e6, durationSec: 30, ...pose });
      const v = newFace(), seen = []; v.onLayout(new Dc([])); v.onExitSleep();
      for (let i = 0; i < 12; i++) { const drawn = []; v.onUpdate(new Dc(drawn)); seen.push(JSON.stringify(drawn)); pass(500); }
      return seen.join();
    };
    const actions = Object.keys(face.actions), faces = face.expressions || [null], silent = [];
    let unseen = faces;
    const pose = (action, expression) => expression === null ? { action } : { action, expression };
    for (const kind of ['message', 'mood']) {
      const all = actions.map(a => faces.map(e => play(kind, pose(a, e))));
      const unknown = faces.map(e => play(kind, pose('nothing_like_it', e)));
      actions.forEach((a, i) => { if (i && all[i].every((shot, j) => shot === unknown[j])) silent.push(`${kind} ${a}`); });
      const plain = faces.length > 1 ? actions.map(a => play(kind, pose(a, 'nothing_like_it'))) : [];
      const same = faces.filter((e, j) => plain.length && all.every((row, i) => row[j] === plain[i]));
      if (same.length === faces.length) silent.push(`${kind}: any expression`);
      unseen = unseen.filter(e => same.includes(e));
    }
    // Each expression must differ from a name nobody knows, in a message or as a mood, with one action at least.
    // One may be how the face looks anyway.
    if (unseen.length > 1) silent.push(...unseen);
    if (silent.length) throw new Error('offered to Muse but not shown: ' + silent.join(', '));
  },
};

function test(names) {
  const all = [...loadFace(testFiles()), ...Object.keys(checks)];
  const unknown = names.filter(n => !all.includes(n));  // a misspelled name must not pass
  if (unknown.length || !all.length) throw new Error(`no such test: ${unknown}`);
  let failed = 0;
  for (const name of names.length ? names : all) {
    reset();
    let problem = null;
    try { if (checks[name]) checks[name](); else if (globalThis[name]({ debug: console.log }) !== true) problem = 'returned false'; }
    catch (e) { problem = e.stack.split('\n').slice(0, 4).join('\n    '); }
    if (problem) { failed++; console.log(`FAIL ${name}: ${problem}`); }
  }
  const ran = names.length || all.length;
  console.log(`${failed ? 'FAILED' : 'PASSED'} (passed=${ran - failed}, failed=${failed})`);
  process.exitCode = failed ? 1 : 0;
}

// Each scene: {name, storage, properties, look, wait (ms), run: "hold('words');advance(500)"}. `run` sees the
// view as v. hold() takes a place from Face.mc, press() a point.
function draw(target) {
  loadFace(testFiles());
  const scenes = JSON.parse(fs.readFileSync(0, 'utf8')), shots = [];
  for (const scene of scenes) {
    reset();
    const now = clock.epoch + 5;
    for (const [k, v] of Object.entries(scene.storage || {})) state.storage[k] = JSON.parse(JSON.stringify(v).replace(/"now([+-]\d+)"/g, (_, n) => now + +n));
    Object.assign(state.properties, scene.properties || {});
    const v = newFace();
    state.bodyBattery = scene.bodyBattery ?? null; state.steps = scene.steps ?? 0;
    if (scene.look && v.look) v.look.pick = () => v.look.wear(scene.look); // otherwise the clock decides
    v.onLayout(new Dc([]));
    v.onShow();
    const advance = (ms, by = 125) => { let ops; for (let t = 0; t < ms; t += by) { pass(by); ops = []; v.onUpdate(new Dc(ops)); } return ops; };
    advance(500);
    if (scene.run) new Function('v', 'advance', 'press', 'hold', scene.run)(v, advance, (x, y) => v.press(x, y), name => v.press(...spot(name)));
    shots.push({ name: scene.name, ops: advance(scene.wait || 1500) });
  }
  fs.writeFileSync(target, JSON.stringify({ shots, files: Object.fromEntries(Object.entries(bitmaps).map(([n, b]) => [n, b.file])) }));
}

module.exports = { compile, convert };
if (require.main === module) {
  const [mode, ...rest] = process.argv.slice(2);
  if (mode === 'test') test(rest); else if (mode === 'draw') draw(rest[0]); else throw new Error('test or draw');
}
