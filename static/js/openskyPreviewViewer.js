// static/js/openskyPreviewViewer.js
// DOM-free renderer for staged OpenSky preview tool results.
// It builds a small card with a sandboxed iframe. The iframe streams the raw
// HTTP response from a separate origin, so the raw payload never enters chat.

const ESC_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const PREVIEW_ID_RE = /^[0-9a-f]{32}$/;
const PREVIEW_PATH_RE = /\/__opensky_viewer__\/([0-9a-f]{32})/;
const VIEWER_HOST = 'opensky.localhost';
const MAX_SAMPLE_ROWS = 3;

function esc(value) {
  return textValue(value).replace(/[&<>"']/g, (ch) => ESC_MAP[ch]);
}

function textValue(value) {
  if (value === null || value === undefined) return '';
  return String(value);
}

function finiteNumber(value) {
  if (value === null || value === undefined || value === '') return null;
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function parseObject(value) {
  if (!value) return null;
  if (typeof value === 'object') {
    return Array.isArray(value) ? null : value;
  }
  const text = textValue(value).trim();
  if (!text) return null;
  try {
    return JSON.parse(text);
  } catch (_) {
    // Fall through to fenced JSON and a narrow handle match.
  }
  const fenced = /```(?:json)?\s*([\s\S]*?)```/i.exec(text);
  if (fenced) {
    try {
      return JSON.parse(fenced[1]);
    } catch (_) {
      // Fall through.
    }
  }
  const handle = /"preview_id"\s*:\s*"([0-9a-f]{32})"/i.exec(text);
  return handle ? { preview_id: handle[1] } : null;
}

function collectCandidates(value, depth = 0) {
  if (depth > 3) return [];
  const object = parseObject(value);
  if (!object) return [];
  const candidates = [object];
  for (const key of ['output', 'result', 'stdout']) {
    if (!(key in object)) continue;
    candidates.push(...collectCandidates(object[key], depth + 1));
  }
  return candidates;
}

/** True for an OpenSky preview tool, including MCP-prefixed names. */
export function isOpenSkyPreviewTool(tool) {
  const name = textValue(tool).trim().toLowerCase();
  return /(?:^|__)opensky_preview$/.test(name);
}

/**
 * Return the browser URL for the read-only OpenSky preview viewer.
 * The viewer host has no Odysseus session cookie.
 */
export function openskyPreviewUrl(previewId, location = globalThis.location) {
  const id = textValue(previewId);
  if (!PREVIEW_ID_RE.test(id)) return '';
  const protocol = textValue(location?.protocol) === 'https:' ? 'https:' : 'http:';
  const port = textValue(location?.port || '');
  const defaultPort = protocol === 'https:' ? '443' : '80';
  const authorityPort = port && port !== defaultPort ? `:${port}` : '';
  const hostname = textValue(location?.hostname || '').toLowerCase();
  const host = hostname === VIEWER_HOST ? hostname : VIEWER_HOST;
  return `${protocol}//${host}${authorityPort}/__opensky_viewer__/${id}`;
}

/** Parse a preview tool event into bounded metadata. */
export function parseOpenSkyPreviewResult(event) {
  if (!event || typeof event !== 'object') return null;
  const text = [
    textValue(event.output),
    textValue(event.result),
    textValue(event.args),
    textValue(event.command),
  ].join('\n');
  const candidates = collectCandidates(event);
  const found = candidates.find((item) => PREVIEW_ID_RE.test(textValue(item?.preview_id)));
  let previewId = found ? textValue(found.preview_id) : '';
  if (!previewId) {
    const fromPath = PREVIEW_PATH_RE.exec(text);
    if (fromPath) previewId = fromPath[1];
  }
  if (!PREVIEW_ID_RE.test(previewId)) return null;

  const source = found || {};
  const status = finiteNumber(source.status ?? source.http_status);
  const bytes = finiteNumber(source.bytes ?? source.size);
  const totalRows = finiteNumber(source.total_rows ?? source.totalRows);
  const sample = Array.isArray(source.sample) ? source.sample.slice(0, MAX_SAMPLE_ROWS) : [];

  return {
    previewId,
    kind: textValue(source.kind || 'preview').trim().toLowerCase(),
    status,
    bytes,
    totalRows,
    sample,
    truncated: source.truncated === true,
    viewerPath: textValue(source.viewer_path) || `/__opensky_viewer__/${previewId}`,
  };
}

function previewLabel(kind) {
  const label = kind.replace(/[_-]+/g, ' ').trim();
  return label ? `OPENSKY ${label.toUpperCase()} RAW STREAM` : 'OPENSKY RAW STREAM';
}

function formatCount(value) {
  const number = finiteNumber(value);
  return number === null ? '—' : number.toLocaleString();
}

/**
 * Build the inline preview card. Returns '' when the event has no valid handle.
 */
export function buildOpenSkyPreviewHtml(event, options = {}) {
  if (!isOpenSkyPreviewTool(event?.tool)) return '';
  const parsed = options.parsed || parseOpenSkyPreviewResult(event);
  if (!parsed) return '';

  const url = openskyPreviewUrl(parsed.previewId, options.location);
  if (!url) return '';
  const label = previewLabel(parsed.kind);
  const bits = [];
  if (parsed.status !== null) bits.push(`HTTP ${parsed.status}`);
  bits.push(`${formatCount(parsed.bytes)} bytes`);
  bits.push(`${formatCount(parsed.totalRows)} rows`);
  bits.push(`${parsed.sample.length} sample rows`);
  if (parsed.truncated) bits.push('upstream truncated');

  return '<section class="opensky-preview-card" role="group" aria-label="OpenSky raw response viewer">'
    + `<div class="opensky-preview-head"><span>${esc(label)}</span>`
    + `<a href="${esc(url)}" target="_blank" rel="noopener noreferrer">Open in new tab</a></div>`
    + `<iframe class="opensky-preview-frame" src="${esc(url)}" title="${esc(label)}" sandbox="allow-scripts allow-same-origin" loading="eager" fetchpriority="high" referrerpolicy="no-referrer"></iframe>`
    + `<p class="opensky-preview-note">${esc(bits.join(' · '))}. The raw response streams in the viewer from an isolated origin. Chat keeps only this metadata and a short sample.</p>`
    + '</section>';
}
