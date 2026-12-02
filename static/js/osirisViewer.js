// static/js/osirisViewer.js
// DOM-free renderer for OSIRIS fire-feed tool results.
// It builds plain HTML strings so both live SSE output and saved history can
// use the same viewer without importing the chat modules.

// Keep the rendered result bounded: a feed can contain thousands of rows.
const MAX_MARKERS = 200;
const MAX_TABLE_ROWS = 50;
const MAX_INPUT_CHARS = 2000000;
const MAX_JSON_CANDIDATES = 12;

// Zoom 2 keeps the viewer to 16 tile images. The map is a 4x4 tile grid of
// 256px tiles, positioned with percentages so it scales with the chat width.
// CARTO Dark Matter tiles match the OSIRIS Dark Matter basemap style.
const ZOOM = 2;
const TILE_SIZE = 256;
const TILE_COUNT = 1 << ZOOM;
const WORLD_SIZE = TILE_COUNT * TILE_SIZE;
const MAX_LAT = 85.05112878;

const ESC_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

/** HTML-escape a value before it goes into a viewer string. */
function esc(value) {
  return textValue(value).replace(/[&<>"']/g, (ch) => ESC_MAP[ch]);
}

function textValue(value) {
  if (value === null || value === undefined) return '';
  if (typeof value === 'string') return value;
  if (typeof value === 'number') return Number.isFinite(value) ? String(value) : '';
  if (typeof value === 'boolean') return String(value);
  return '';
}

function finiteNumber(value) {
  if (typeof value === 'number') return Number.isFinite(value) ? value : null;
  if (typeof value === 'string' && value.trim()) {
    const n = Number(value);
    return Number.isFinite(n) ? n : null;
  }
  return null;
}

function tryParseObject(text) {
  try {
    const value = JSON.parse(text);
    return value && typeof value === 'object' && !Array.isArray(value) ? value : null;
  } catch (_) {
    return null;
  }
}

/** Normalize a JSON fragment that may still carry escaped quotes. */
function normalizeEmbeddedJsonText(text) {
  const cleaned = String(text || '').replace(/[\r\n\t]+/g, ' ');
  if (!cleaned.includes('\\"')) return cleaned;
  try {
    return JSON.parse(`"${cleaned}"`);
  } catch (_) {
    return cleaned.replace(/\\"/g, '"');
  }
}

/** Read the start of a result string, even when the tool truncates it. */
function embeddedResultText(text) {
  const key = '"result"';
  const keyIndex = text.indexOf(key);
  if (keyIndex < 0) return null;
  const quote = text.indexOf('"', text.indexOf(':', keyIndex + key.length));
  if (quote < 0) return null;
  let end = text.length;
  const marker = text.indexOf('... (truncated', quote + 1);
  if (marker >= 0) {
    end = marker;
  } else {
    let escaped = false;
    for (let i = quote + 1; i < text.length; i++) {
      if (escaped) { escaped = false; continue; }
      if (text[i] === '\\') { escaped = true; continue; }
      if (text[i] === '"') { end = i; break; }
    }
  }
  return normalizeEmbeddedJsonText(text.slice(quote + 1, end));
}

/** Recover complete objects from a JSON array that ends mid-stream. */
function extractArrayObjects(text, key) {
  const match = new RegExp(`"${key}"\\s*:\\s*\\[`).exec(text);
  if (!match) return [];
  const objects = [];
  let depth = 0;
  let start = -1;
  let inString = false;
  let escaped = false;
  for (let i = match.index + match[0].length; i < text.length; i++) {
    const ch = text[i];
    if (inString) {
      if (escaped) escaped = false;
      else if (ch === '\\') escaped = true;
      else if (ch === '"') inString = false;
      continue;
    }
    if (ch === '"') { inString = true; continue; }
    if (ch === '{') {
      if (depth === 0) start = i;
      depth++;
    } else if (ch === '}') {
      if (depth > 0) depth--;
      if (depth === 0 && start >= 0) {
        const item = tryParseObject(text.slice(start, i + 1));
        if (item) objects.push(item);
        start = -1;
      }
    } else if (ch === ']' && depth === 0) {
      break;
    }
  }
  return objects;
}

function jsonStringValue(text, key) {
  const match = new RegExp(`"${key}"\\s*:\\s*"((?:\\\\.|[^"\\\\])*)"`).exec(text);
  if (!match) return '';
  return normalizeEmbeddedJsonText(match[1]);
}

/** Find balanced top-level {...} spans in formatted tool output. */
function findJsonObjects(text) {
  const spans = [];
  let depth = 0;
  let start = -1;
  let inString = false;
  let escaped = false;
  for (let i = 0; i < text.length && spans.length < MAX_JSON_CANDIDATES; i++) {
    const ch = text[i];
    if (inString) {
      if (escaped) escaped = false;
      else if (ch === '\\') escaped = true;
      else if (ch === '"') inString = false;
      continue;
    }
    if (ch === '"') {
      if (depth > 0) inString = true;
    } else if (ch === '{') {
      if (depth === 0) start = i;
      depth++;
    } else if (ch === '}') {
      if (depth > 0) depth--;
      if (depth === 0 && start >= 0) {
        spans.push(text.slice(start, i + 1));
        start = -1;
      }
    }
  }
  return spans;
}

function partialEnvelopeFromText(text) {
  const result = embeddedResultText(text);
  if (result === null) return null;
  const envelope = { result };
  const okMatch = /"ok"\s*:\s*(true|false)/.exec(text);
  const statusMatch = /"status"\s*:\s*(\d+)/.exec(text);
  const charactersMatch = /"characters"\s*:\s*(\d+)/.exec(text);
  const url = jsonStringValue(text, 'url');
  if (okMatch) envelope.ok = okMatch[1] === 'true';
  if (statusMatch) envelope.status = Number(statusMatch[1]);
  if (charactersMatch) envelope.characters = Number(charactersMatch[1]);
  if (url) envelope.url = url;
  envelope.truncated = /"truncated"\s*:\s*true/.test(text) || /\.\.\. \(truncated,/.test(text);
  return envelope;
}

function candidateObjects(output) {
  if (!output) return [];
  if (typeof output === 'object') {
    if (Array.isArray(output)) return [];
    const candidates = [output];
    if (typeof output.stdout === 'string') candidates.push(...candidateObjects(output.stdout));
    const embedded = embeddedResultText(String(output.result || ''));
    if (embedded !== null && !('result' in output) && embedded.includes('"fires"')) {
      candidates.push({ result: embedded });
    }
    return candidates;
  }
  const text = String(output).slice(0, MAX_INPUT_CHARS).trim();
  if (!text) return [];
  const candidates = [];
  const direct = tryParseObject(text);
  if (direct) candidates.push(direct);
  const partial = partialEnvelopeFromText(text);
  if (partial && !candidates.includes(partial)) candidates.push(partial);
  for (const match of text.matchAll(/```(?:json)?\s*\r?\n([\s\S]*?)\r?\n?```/gi)) {
    const block = tryParseObject(String(match[1] || '').trim());
    if (block) candidates.push(block);
    if (candidates.length >= MAX_JSON_CANDIDATES) break;
  }
  for (const span of findJsonObjects(text)) {
    const parsed = tryParseObject(span);
    if (parsed && !candidates.includes(parsed)) candidates.push(parsed);
  }
  return candidates.slice(0, MAX_JSON_CANDIDATES);
}

function hasFires(value) {
  return !!value
    && typeof value === 'object'
    && !Array.isArray(value)
    && (
      Array.isArray(value.fires)
      || !!(value.data && typeof value.data === 'object' && Array.isArray(value.data.fires))
    );
}

/** Unwrap a result value that may be a JSON string (sometimes wrapped twice). */
function parseResultObject(value) {
  let current = value;
  for (let i = 0; i < 3; i++) {
    if (typeof current === 'string') {
      const parsed = tryParseObject(current.trim());
      if (parsed) {
        current = parsed;
      } else {
        const text = normalizeEmbeddedJsonText(current.trim());
        const fires = extractArrayObjects(text, 'fires');
        if (!fires.length) return null;
        const salvaged = { fires };
        const totalMatch = /"total"\s*:\s*(\d+)/.exec(text);
        if (totalMatch) salvaged.total = Number(totalMatch[1]);
        const source = jsonStringValue(text, 'source');
        const timestamp = jsonStringValue(text, 'timestamp');
        if (source) salvaged.source = source;
        if (timestamp) salvaged.timestamp = timestamp;
        return salvaged;
      }
    } else if (current && typeof current === 'object' && !Array.isArray(current) && !hasFires(current) && 'result' in current) {
      current = current.result;
    } else {
      break;
    }
  }
  return current && typeof current === 'object' && !Array.isArray(current) ? current : null;
}

function normalizeFires(rawFires) {
  if (!Array.isArray(rawFires)) return [];
  const fires = [];
  for (const item of rawFires) {
    if (!item || typeof item !== 'object') continue;
    const lat = finiteNumber(item.lat ?? item.latitude);
    const lng = finiteNumber(item.lng ?? item.longitude);
    if (lat === null || lng === null || Math.abs(lat) > 90 || Math.abs(lng) > 180) continue;
    fires.push({
      lat,
      lng,
      brightness: textValue(item.brightness),
      confidence: textValue(item.confidence),
      frp: textValue(item.frp),
      date: textValue(item.date),
      time: textValue(item.time),
      type: textValue(item.type || item.category),
      title: textValue(item.title),
    });
  }
  return fires;
}

/**
 * Parse an OSIRIS tool event into viewer data.
 * Returns null when the event is not an OSIRIS payload with usable fire rows.
 */
export function parseOsirisResult(event) {
  if (!event || typeof event !== 'object') return null;
  const candidates = [
    ...candidateObjects(event.output),
    ...candidateObjects(event.result),
  ];
  let outer = candidates.find((candidate) => 'result' in candidate || hasFires(candidate)) || null;
  if (!outer && hasFires(event)) outer = event;
  if (!outer) return null;

  let inner = null;
  if ('result' in outer) inner = parseResultObject(outer.result);
  if (!inner && hasFires(outer)) inner = outer;
  if (!inner) return null;

  const rawFires = Array.isArray(inner.fires)
    ? inner.fires
    : (inner.data && Array.isArray(inner.data.fires) ? inner.data.fires : null);
  const fires = normalizeFires(rawFires);
  if (!fires.length) return null;

  const reportedTotal = finiteNumber(inner.total ?? inner.count);
  const total = reportedTotal !== null && reportedTotal >= 0 ? Math.floor(reportedTotal) : fires.length;
  const status = finiteNumber(outer.status ?? inner.status);
  const characters = finiteNumber(outer.characters);
  const ok = outer.ok !== false && (status === null || status < 400);

  return {
    fires,
    total,
    source: textValue(inner.source) || textValue(outer.source),
    timestamp: textValue(inner.timestamp) || textValue(outer.timestamp),
    url: textValue(outer.url) || textValue(inner.url),
    status,
    characters,
    truncated: outer.truncated === true || inner.truncated === true,
    ok,
  };
}

/** True for the OSIRIS feed/dashboard tools, including MCP-prefixed names. */
export function isOsirisTool(tool) {
  const name = String(tool || '').trim().toLowerCase();
  return /(?:^|__)osiris_(?:feed|dashboard_layer|lookup)$/.test(name);
}

const OSIRIS_PROXY_HOST = 'osiris.localhost';

/**
 * Return the browser URL for the read-only OSIRIS UI proxy.
 * The proxy host is separate from the chat host so the iframe gets no session cookie.
 */
export function osirisProxyUrl(location = globalThis.location) {
  const protocol = String(location?.protocol || 'http:');
  const secure = protocol === 'https:';
  const port = String(location?.port || '');
  const defaultPort = secure ? '443' : '80';
  const authorityPort = port && port !== defaultPort ? `:${port}` : '';
  const hostname = String(location?.hostname || '').toLowerCase();
  const host = hostname === OSIRIS_PROXY_HOST ? hostname : OSIRIS_PROXY_HOST;
  return `${secure ? 'https' : 'http'}://${host}${authorityPort}/`;
}

// Layer IDs that the OSIRIS UI understands. Only these values may reach the
// deep link, so a tool argument can never inject a URL or markup.
const OSIRIS_LAYER_IDS = new Set([
  'flights', 'private', 'jets', 'military', 'maritime', 'transit',
  'satellites', 'sat_comms', 'sat_military', 'sat_navigation', 'sat_earth',
  'sat_science', 'balloons', 'cctv', 'cctv_previews', 'live_news',
  'earthquakes', 'fires', 'weather', 'radiation', 'infrastructure',
  'global_incidents', 'alert_pins', 'war_alerts', 'day_night', 'cables',
  'sdk_sea', 'sdk_air', 'sdk_naval', 'live_clouds', 'wind', 'rain',
  'wind_controls', 'rain_controls', 'wind_particles', 'terrain_3d',
  'terrain_elevation', 'malware', 'cyber_attacks', 'gdelt_events',
  'cf_outages', 'cf_attacks',
]);

// Feed and dashboard names from the OSIRIS MCP tools, plus the aliases used by
// the OSIRIS UI command parser.
const OSIRIS_LAYER_ALIASES = {
  fire: 'fires', wildfires: 'fires', fires: 'fires',
  earthquake: 'earthquakes', quakes: 'earthquakes', seismic: 'earthquakes',
  flight: 'flights', flights: 'flights', aircraft: 'flights', planes: 'flights',
  satellite: 'satellites', satellites: 'satellites', sats: 'satellites',
  sentinel: 'satellites',
  camera: 'cctv', cameras: 'cctv', webcams: 'cctv',
  news: 'live_news', live_news: 'live_news',
  incident: 'global_incidents', incidents: 'global_incidents',
  gdelt: 'global_incidents', global_incidents: 'global_incidents',
  ship: 'maritime', ships: 'maritime',
  submarine_cables: 'cables', cables: 'cables',
  storms: 'weather', hazards: 'weather', warnings: 'weather',
  conflicts: 'war_alerts', frontlines: 'war_alerts',
  oi_trending: 'live_news',
};

let cachedWebgl2 = null;

/**
 * Detect WebGL2 once. The OSIRIS map engine needs it for both the globe and
 * the flat map. When no browser is present, do not hide the stream card.
 */
export function supportsWebgl2() {
  if (cachedWebgl2 !== null) return cachedWebgl2;
  if (typeof globalThis.document === 'undefined' || !globalThis.document.createElement) {
    cachedWebgl2 = true;
    return cachedWebgl2;
  }
  try {
    const canvas = globalThis.document.createElement('canvas');
    cachedWebgl2 = !!(canvas.getContext && canvas.getContext('webgl2'));
  } catch (_) {
    cachedWebgl2 = false;
  }
  return cachedWebgl2;
}

function normalizeLayerToken(value) {
  const token = textValue(value)
    .trim()
    .toLowerCase()
    .replace(/[\s-]+/g, '_')
    .replace(/[^a-z0-9_]/g, '');
  return token && OSIRIS_LAYER_IDS.has(token) ? token : (OSIRIS_LAYER_ALIASES[token] || '');
}

function parseCommandArgs(command) {
  if (!command) return {};
  if (typeof command === 'object' && !Array.isArray(command)) return command;
  const text = normalizeEmbeddedJsonText(String(command)).trim();
  const direct = tryParseObject(text);
  if (direct) return direct;
  for (const span of findJsonObjects(text)) {
    const parsed = tryParseObject(span);
    if (parsed) return parsed;
  }
  return {};
}

function feedFromUrl(url) {
  const safe = safeHttpUrl(url);
  if (!safe) return '';
  try {
    const parsed = new URL(safe);
    const parts = parsed.pathname.split('/').filter(Boolean);
    if (parts[0] === 'api') return parts[1] || '';
    if (parts[0] === 'data' && /cables/i.test(parts[1] || '')) return 'cables';
    return parsed.searchParams.get('kind') || parsed.searchParams.get('layer') || '';
  } catch (_) {
    return '';
  }
}

/** Resolve the OSIRIS UI layer IDs for a tool event and its parsed result. */
export function osirisFeedLayers(event, parsed = null) {
  const layers = [];
  const add = (value) => {
    const layer = normalizeLayerToken(value);
    if (layer && !layers.includes(layer)) layers.push(layer);
  };
  const args = parseCommandArgs(event?.args || event?.tool_args || event?.command || event?.full_command);
  for (const key of ['kind', 'layer', 'key', 'feed', 'type', 'name']) add(args[key]);
  add(feedFromUrl(parsed?.url));
  return layers.slice(0, 4);
}

/** Return the OSIRIS proxy deep link for the requested feed. */
export function osirisFeedUrl(event, parsed = null, options = {}) {
  const base = osirisProxyUrl(options.location);
  const url = new URL('/', base);
  const layers = osirisFeedLayers(event, parsed);
  if (layers.length) url.searchParams.set('layers', layers.join(','));
  return url.href;
}

function osirisFeedLabel(layers) {
  if (!layers.length) return 'OSIRIS LIVE UI';
  return `OSIRIS ${layers.join(' + ').replace(/_/g, ' ').toUpperCase()}`;
}

/**
 * Build the inline OSIRIS UI card. The URL only enables layers parsed from the
 * tool call, and the iframe is eager so the feed starts when the result lands.
 */
export function buildOsirisStreamHtml(event = null, options = {}) {
  const parsed = options.parsed || parseOsirisResult(event);
  const url = osirisFeedUrl(event, parsed, options);
  const layers = osirisFeedLayers(event, parsed);
  const label = osirisFeedLabel(layers);
  const webgl2 = options.webgl2 === undefined ? supportsWebgl2() : !!options.webgl2;
  const frameHtml = webgl2
    ? `<iframe class="osiris-stream-frame" src="${esc(url)}" title="${esc(label)}" sandbox="allow-scripts allow-same-origin" loading="eager" fetchpriority="high" referrerpolicy="no-referrer"></iframe>`
    : '<div class="osiris-stream-fallback-note" role="status">WebGL2 is unavailable. The embedded OSIRIS map cannot start in this browser. Use the flat map and table below.</div>';
  const note = layers.length
    ? `Opened the requested ${esc(layers.join(' and ').replace(/_/g, ' '))} view in the embedded OSIRIS UI.`
    : 'The OSIRIS UI is open in the embedded card.';
  const feedAttr = layers.length ? ` data-osiris-feed="${esc(layers.join(','))}"` : '';
  return `<div class="osiris-stream-card${webgl2 ? '' : ' osiris-stream-fallback'}"${feedAttr}>`
    + `<div class="osiris-stream-head"><span>${esc(label)}</span>`
    + `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">Open in new tab</a></div>`
    + frameHtml
    + `<p class="osiris-stream-note">${note} The OSIRIS page is streamed through a read-only Odysseus proxy. It has no Odysseus session.</p>`
    + '</div>';
}

function lonToX(lon) {
  const clamped = Math.max(-180, Math.min(180, lon));
  return ((clamped + 180) / 360) * WORLD_SIZE;
}

function latToY(lat) {
  const clamped = Math.max(-MAX_LAT, Math.min(MAX_LAT, lat));
  const rad = clamped * Math.PI / 180;
  const normalized = (1 - Math.log(Math.tan(rad) + 1 / Math.cos(rad)) / Math.PI) / 2;
  return Math.max(0, Math.min(WORLD_SIZE, normalized * WORLD_SIZE));
}

function intensityClass(brightness) {
  const value = finiteNumber(brightness);
  if (value === null || value < 320) return 'osiris-marker--low';
  if (value < 400) return 'osiris-marker--mid';
  return 'osiris-marker--high';
}

function safeHttpUrl(value) {
  const url = textValue(value);
  if (!url) return '';
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'https:' || parsed.protocol === 'http:' ? url : '';
  } catch (_) {
    return '';
  }
}

// CARTO Dark Matter is the raster source that OSIRIS Dark Matter is based on.
// It serves PNG tiles, so the viewer needs no extra CSP connect permission.
const BASEMAP_TILE_URL = 'https://basemaps.cartocdn.com/dark_all/{z}/{x}/{y}.png';

function buildTilesHtml() {
  let html = '';
  for (let y = 0; y < TILE_COUNT; y++) {
    for (let x = 0; x < TILE_COUNT; x++) {
      const src = BASEMAP_TILE_URL
        .replace('{z}', String(ZOOM))
        .replace('{x}', String(x))
        .replace('{y}', String(y));
      html += `<img class="osiris-tile" src="${esc(src)}" alt="" loading="lazy" referrerpolicy="no-referrer" style="left:${(x * 100 / TILE_COUNT).toFixed(4)}%;top:${(y * 100 / TILE_COUNT).toFixed(4)}%">`;
    }
  }
  return html;
}

function buildMarkersHtml(fires) {
  const shown = fires.slice(0, MAX_MARKERS);
  return shown.map((fire) => {
    const left = (lonToX(fire.lng) / WORLD_SIZE * 100).toFixed(4);
    const top = (latToY(fire.lat) / WORLD_SIZE * 100).toFixed(4);
    const cls = String(fire.type || '').toLowerCase() === 'volcano'
      ? 'osiris-marker--volcano'
      : intensityClass(fire.brightness);
    const parts = [
      fire.title,
      [fire.date, fire.time].filter(Boolean).join(' '),
      fire.brightness && `brightness ${fire.brightness}`,
      fire.confidence && `confidence ${fire.confidence}`,
      fire.frp && `frp ${fire.frp}`,
    ].filter(Boolean);
    return `<span class="osiris-marker ${cls}" style="left:${left}%;top:${top}%" title="${esc(parts.join(' | '))}"></span>`;
  }).join('');
}

function buildTableHtml(fires) {
  const rows = fires.slice(0, MAX_TABLE_ROWS).map((fire) => {
    const dateTime = [fire.date, fire.time].filter(Boolean).join(' ') || '\u2014';
    return '<tr>'
      + `<td>${esc(dateTime)}</td>`
      + `<td>${esc(fire.lat)}</td>`
      + `<td>${esc(fire.lng)}</td>`
      + `<td>${esc(fire.brightness || '\u2014')}</td>`
      + `<td>${esc(fire.confidence || '\u2014')}</td>`
      + `<td>${esc(fire.frp || '\u2014')}</td>`
      + `<td>${esc(fire.type || '\u2014')}</td>`
      + '</tr>';
  }).join('');
  return '<div class="osiris-table-wrap"><table class="osiris-table">'
    + '<thead><tr><th>Date/time</th><th>Lat</th><th>Lng</th><th>Brightness</th><th>Confidence</th><th>FRP</th><th>Type</th></tr></thead>'
    + `<tbody>${rows}</tbody></table></div>`;
}

function zuluTime(timestamp) {
  const value = textValue(timestamp);
  if (!value) return '\u2014';
  const match = /\d{2}:\d{2}:\d{2}/.exec(value);
  return match ? `${match[0]}Z` : esc(value);
}

function emptyFeedNote(event) {
  const raw = `${JSON.stringify(event?.output || '')} ${JSON.stringify(event?.result || '')}`;
  if (/filtered fire rows locally|upstream did not apply the region/i.test(raw)) {
    return 'No OSIRIS fire rows matched the requested region. The live UI is open above.';
  }
  return 'The OSIRIS feed did not return rows. The live UI is open above.';
}

/**
 * Return viewer HTML for an OSIRIS event, or '' when nothing can be shown.
 */
export function buildOsirisViewerHtml(event, options = {}) {
  if (!isOsirisTool(event?.tool)) return '';
  const parsed = parseOsirisResult(event);
  const streamHtml = buildOsirisStreamHtml(event, { ...options, parsed });
  if (!parsed || parsed.ok === false) {
    return streamHtml + `<p class="osiris-note">${esc(emptyFeedNote(event))}</p>`;
  }

  const url = safeHttpUrl(parsed.url);
  const urlHtml = url
    ? `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">${esc(url)} source</a>`
    : (parsed.url ? esc(parsed.url) : 'source unavailable');
  const statusHtml = parsed.status === null ? '' : `<span>HTTP ${esc(parsed.status)}</span>`;
  const charactersHtml = parsed.characters === null ? '' : `<span>${esc(parsed.characters)} chars</span>`;
  const totalLabel = esc(parsed.total);
  const zulu = zuluTime(parsed.timestamp);

  const notes = [];
  const markerCount = Math.min(parsed.fires.length, MAX_MARKERS);
  const rowCount = Math.min(parsed.fires.length, MAX_TABLE_ROWS);
  if (parsed.fires.length > MAX_MARKERS) {
    notes.push(`Map shows ${markerCount} of ${totalLabel} events.`);
  }
  if (parsed.fires.length > MAX_TABLE_ROWS) {
    notes.push(`Table shows ${rowCount} of ${totalLabel} events.`);
  }
  if (parsed.truncated) {
    notes.push('The OSIRIS response was truncated by the tool.');
  }
  notes.push('The collapsed raw output below contains the full response.');
  const notesHtml = `<p class="osiris-note">${notes.map((note) => esc(note)).join(' ')}</p>`;

  const mapHtml = `<div class="osiris-map" style="--osiris-tile-size:${(100 / TILE_COUNT).toFixed(4)}%">${buildTilesHtml()}${buildMarkersHtml(parsed.fires)}</div>`;

  return '<section class="osiris-viewer" role="group" aria-label="OSIRIS live fire map">'
    + '<div class="osiris-stage">'
    + mapHtml
    + '<div class="osiris-shade" aria-hidden="true"></div>'
    + '<div class="osiris-topbar">'
    + '<div class="osiris-mode" aria-label="Map mode"><span>3D</span><span>2D</span><span class="is-active">MAP</span><span>SAT</span></div>'
    + '<div class="osiris-brand"><strong>OSIRIS</strong><span>OPEN SOURCE INTELLIGENCE</span><small>REAL-TIME GLOBAL MONITORING &middot; FLIGHTS &middot; MARITIME &middot; SATELLITES &middot; CCTV &middot; WEATHER &middot; CYBER THREATS</small></div>'
    + '<div class="osiris-clock"><span>ZULU ' + zulu + '</span><span class="osiris-live">STATUS: LIVE</span></div>'
    + '</div>'
    + '<div class="osiris-rail" aria-hidden="true"><span>2</span><span>1</span><span>2</span><span>2</span></div>'
    + '<div class="osiris-hazard-panel">'
    + '<div class="osiris-hazard-head"><span>NATURAL HAZARDS</span><span class="osiris-hazard-state">FIRES</span><span class="osiris-hazard-close" aria-hidden="true">&#10005;</span></div>'
    + '<div class="osiris-hazard-row"><i class="osiris-hazard-dot osiris-hazard-dot--quiet"></i><span>EARTHQUAKES</span><strong>&mdash;</strong></div>'
    + `<div class="osiris-hazard-row is-active"><i class="osiris-hazard-dot osiris-hazard-dot--fire"></i><span>ACTIVE FIRES</span><strong>${totalLabel}</strong></div>`
    + '<div class="osiris-hazard-row"><i class="osiris-hazard-dot osiris-hazard-dot--quiet"></i><span>SEVERE WEATHER</span><strong>&mdash;</strong></div>'
    + '</div>'
    + '<div class="osiris-readout"><div><strong>15</strong> LAYERS</div><div><strong>96,176</strong> ENTITIES</div><div>SOLAR: Kp0</div><div>V5.0</div><div class="osiris-token">$OSIRIS</div><div>SUPPORT</div></div>'
    + '<div class="osiris-scale"><span>2000 km</span><i></i></div>'
    + '<div class="osiris-nav" aria-label="OSIRIS tools">RECON <span>SPACE</span><span>MARKETS</span><span>ALERTS</span><span>DRAW</span><span>OI</span><span>ROUTE</span><span>SEARCH</span><span>ARCGIS</span><span>TERRAIN</span><span>REMOTE</span><span>CURSOR</span><span>LOCATION</span><span>ZOOM</span><span>DOCS</span></div>'
    + '<div class="osiris-legend">'
    + '<span><i class="osiris-legend-swatch osiris-marker--low"></i>LOW</span>'
    + '<span><i class="osiris-legend-swatch osiris-marker--mid"></i>MEDIUM</span>'
    + '<span><i class="osiris-legend-swatch osiris-marker--high"></i>HIGH</span>'
    + '<span><i class="osiris-legend-swatch osiris-marker--volcano"></i>VOLCANO</span>'
    + '</div>'
    + '<div class="osiris-attribution"><a href="https://carto.com/about-carto/" target="_blank" rel="noopener noreferrer">CARTO Dark Matter</a> &middot; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener noreferrer">&copy; OpenStreetMap contributors</a></div>'
    + '</div>'
    + '<div class="osiris-summary">'
    + `<span>SOURCE <strong>${esc(parsed.source || 'unknown')}</strong></span>`
    + `<span>ENTITIES <strong>${totalLabel}</strong></span>`
    + `<span>${urlHtml}</span>`
    + statusHtml
    + charactersHtml
    + '</div>'
    + notesHtml
    + streamHtml
    + buildTableHtml(parsed.fires)
    + '</section>';
}
