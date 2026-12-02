import test from 'node:test';
import assert from 'node:assert/strict';
import {
  isOsirisTool,
  osirisProxyUrl,
  osirisFeedLayers,
  osirisFeedUrl,
  parseOsirisResult,
  buildOsirisStreamHtml,
  buildOsirisViewerHtml,
  supportsWebgl2,
} from '../static/js/osirisViewer.js';

function fires(count, start = 0) {
  return Array.from({ length: count }, (_, i) => ({
    lat: -60 + ((start + i) % 120),
    lng: -150 + ((start + i) % 300),
    brightness: 300 + (i % 150),
    confidence: String(50 + (i % 50)),
    date: `2026-11-${String((i % 27) + 1).padStart(2, '0')}`,
    time: '0035',
    frp: 12.5,
    type: i % 7 === 0 ? 'volcano' : 'fire',
    title: `<img src=x onerror=alert(${i})>`,
  }));
}

function sseOutput(inner, overrides = {}) {
  const envelope = {
    ok: true,
    status: 200,
    url: 'https://osirisai.live/api/fires?days=7&region=California',
    characters: 123,
    truncated: false,
    result: JSON.stringify(inner),
    ...overrides,
  };
  return `### OSIRIS feed\n**stdout:**\n\`\`\`\n${JSON.stringify(envelope)}\n\`\`\`\n**stderr:**\n\`\`\`\n\n\`\`\`\n**exit_code:** 0`;
}

test('isOsirisTool matches feed and dashboard names, including MCP prefixes', () => {
  assert.equal(isOsirisTool('mcp__osiris01__osiris_feed'), true);
  assert.equal(isOsirisTool('osiris_feed'), true);
  assert.equal(isOsirisTool('MCP__OSIRIS01__OSIRIS_DASHBOARD_LAYER'), true);
  assert.equal(isOsirisTool('mcp__osiris01__osiris_lookup'), true);
  for (const tool of ['bash', 'web_fetch', 'mcp__email__list_emails', '', undefined, null]) {
    assert.equal(isOsirisTool(tool), false, `unexpected match: ${tool}`);
  }
});

test('osirisProxyUrl uses a separate loopback host and keeps the chat port', () => {
  assert.equal(
    osirisProxyUrl({ protocol: 'http:', hostname: '127.0.0.1', port: '7011' }),
    'http://osiris.localhost:7011/',
  );
  assert.equal(
    osirisProxyUrl({ protocol: 'https:', hostname: 'localhost', port: '' }),
    'https://osiris.localhost/',
  );
  assert.equal(osirisProxyUrl({}), 'http://osiris.localhost/');
});

test('buildOsirisViewerHtml embeds a sandboxed, eager OSIRIS UI stream card', () => {
  const inner = { fires: fires(1), total: 1, source: 'VIIRS' };
  const html = buildOsirisViewerHtml({ tool: 'osiris_feed', output: sseOutput(inner) }, { webgl2: true });
  assert.match(html, /class="osiris-stream-card"/);
  assert.match(html, /<iframe class="osiris-stream-frame" src="http:\/\/osiris\.localhost\/\?layers=fires"/);
  assert.match(html, /loading="eager"/);
  assert.match(html, /fetchpriority="high"/);
  assert.match(html, /sandbox="allow-scripts allow-same-origin"/);
  assert.match(html, /referrerpolicy="no-referrer"/);
  assert.equal(html.includes('allow-top-navigation'), false);
  assert.match(html, /OSIRIS FIRES/);
  assert.match(html, /read-only Odysseus proxy/);
});

test('feed deep links use only allowlisted layer IDs from tool arguments', () => {
  const event = {
    tool: 'mcp__osiris01__osiris_feed',
    command: JSON.stringify({ kind: 'wildfires', days: 7, region: 'California' }),
    output: sseOutput({ fires: fires(1) }),
  };
  assert.deepEqual(osirisFeedLayers(event), ['fires']);
  assert.equal(
    osirisFeedUrl(event),
    'http://osiris.localhost/?layers=fires',
  );

  const layerEvent = {
    tool: 'mcp__osiris01__osiris_dashboard_layer',
    command: JSON.stringify({ layer: 'earthquakes', limit: 20 }),
  };
  assert.deepEqual(osirisFeedLayers(layerEvent), ['earthquakes']);
  assert.equal(osirisFeedUrl(layerEvent), 'http://osiris.localhost/?layers=earthquakes');

  const html = buildOsirisViewerHtml(event, { webgl2: true });
  assert.match(html, /data-osiris-feed="fires"/);
  assert.match(html, /OSIRIS FIRES/);
});

test('feed deep links reject injected and unknown values', () => {
  const event = {
    tool: 'osiris_feed',
    command: JSON.stringify({ kind: 'fires<script>alert(1)</script>', layer: '../../admin' }),
  };
  assert.deepEqual(osirisFeedLayers(event), []);
  const url = osirisFeedUrl(event);
  assert.equal(url, 'http://osiris.localhost/');
  const html = buildOsirisStreamHtml(event, { webgl2: true });
  assert.equal(html.includes('<script>'), false);
  assert.equal(html.includes('..'), false);
  assert.match(html, /OSIRIS LIVE UI/);
});

test('buildOsirisStreamHtml falls back safely without WebGL2', () => {
  const event = {
    tool: 'osiris_feed',
    command: JSON.stringify({ kind: 'fires' }),
    output: sseOutput({ fires: fires(1) }),
  };
  const html = buildOsirisStreamHtml(event, { webgl2: false });
  assert.match(html, /class="osiris-stream-card osiris-stream-fallback"/);
  assert.match(html, /WebGL2 is unavailable/);
  assert.match(html, /flat map and table below/);
  assert.equal(html.includes('<iframe'), false);
  assert.match(html, /href="http:\/\/osiris\.localhost\/\?layers=fires"/);
});

test('supportsWebgl2 is available as an explicit capability check', () => {
  assert.equal(typeof supportsWebgl2(), 'boolean');
});

test('parseOsirisResult unwraps the formatted SSE envelope and JSON-string result', () => {
  const inner = { fires: fires(2), total: 1870, source: 'NASA-FIRMS (MODIS)', timestamp: '2026-11-27T00:33:47.871Z' };
  const parsed = parseOsirisResult({ tool: 'osiris_feed', output: sseOutput(inner) });
  assert.ok(parsed);
  assert.equal(parsed.total, 1870);
  assert.equal(parsed.fires.length, 2);
  assert.equal(parsed.source, 'NASA-FIRMS (MODIS)');
  assert.equal(parsed.timestamp, '2026-11-27T00:33:47.871Z');
  assert.equal(parsed.status, 200);
  assert.equal(parsed.url, 'https://osirisai.live/api/fires?days=7&region=California');
  assert.equal(parsed.truncated, false);
  assert.deepEqual(
    { lat: parsed.fires[0].lat, lng: parsed.fires[0].lng, brightness: parsed.fires[0].brightness },
    { lat: -60, lng: -150, brightness: '300' },
  );
});

test('parseOsirisResult recovers complete rows from a truncated tool envelope', () => {
  const rows = Array.from({ length: 8 }, (_, i) => ({
    lat: -60 + i,
    lng: -150 + i,
    brightness: 300 + i,
    confidence: '50',
    date: '2026-11-25',
    time: '0035',
    frp: 12.5,
    type: 'fire',
  }));
  const inner = { fires: rows, total: 1870, source: 'NASA-FIRMS (MODIS)', timestamp: '2026-11-27T00:33:47.871Z' };
  const envelope = {
    ok: true,
    status: 200,
    url: 'https://osirisai.live/api/fires?days=7&region=California',
    characters: 14014,
    truncated: true,
    result: JSON.stringify(inner),
  };
  const raw = JSON.stringify(envelope);
  const marker = String.raw`\"type\":\"fire\"}`;
  const second = raw.indexOf(marker, raw.indexOf(marker) + 1);
  assert.ok(second > 0);
  const output = `${raw.slice(0, second + marker.length)}\n... (truncated, 16841 chars total)`;
  const parsed = parseOsirisResult({ tool: 'mcp__osiris01__osiris_feed', output });
  assert.ok(parsed);
  assert.equal(parsed.fires.length, 2);
  assert.equal(parsed.total, 2);
  assert.equal(parsed.status, 200);
  assert.equal(parsed.characters, 14014);
  assert.equal(parsed.truncated, true);
  assert.equal(parsed.url, 'https://osirisai.live/api/fires?days=7&region=California');

  const html = buildOsirisViewerHtml({ tool: 'mcp__osiris01__osiris_feed', output });
  assert.match(html, /class="osiris-viewer"/);
  assert.match(html, /truncated by the tool/);
  assert.equal((html.match(/class="osiris-marker osiris-marker--/g) || []).length, 2);
});

test('parseOsirisResult accepts object results, raw JSON and data.fires', () => {
  const inner = { data: { fires: fires(1, 12) }, total: 42, source: 'VIIRS' };
  const raw = JSON.stringify({ ok: true, status: 200, result: inner });
  const parsed = parseOsirisResult({ tool: 'osiris_feed', output: raw });
  assert.ok(parsed);
  assert.equal(parsed.total, 42);
  assert.equal(parsed.fires.length, 1);
  assert.equal(parsed.fires[0].lat, -48);

  const direct = parseOsirisResult({ tool: 'osiris_feed', output: JSON.stringify(inner) });
  assert.ok(direct);
  assert.equal(direct.total, 42);
});

test('parseOsirisResult rejects missing fires and malformed output', () => {
  assert.equal(parseOsirisResult({ tool: 'osiris_feed', output: 'not json at all' }), null);
  assert.equal(parseOsirisResult({ tool: 'osiris_feed', output: '{"ok":true,"result":"{}"}' }), null);
  // The parser is tool-agnostic; buildOsirisViewerHtml gates on the tool name.
  assert.ok(parseOsirisResult({ tool: 'bash', output: sseOutput({ fires: fires(1) }) }));
  assert.equal(parseOsirisResult(null), null);
});

test('buildOsirisViewerHtml renders an OSIRIS-style dark map, HUD, legend and table', () => {
  const inner = { fires: fires(3), total: 3, source: 'NASA-EONET', timestamp: '2026-11-27T00:33:24.597Z' };
  const html = buildOsirisViewerHtml({ tool: 'mcp__osiris01__osiris_feed', output: sseOutput(inner) });
  assert.match(html, /class="osiris-viewer"/);
  assert.match(html, /SOURCE <strong>NASA-EONET<\/strong>/);
  assert.match(html, /ENTITIES <strong>3<\/strong>/);
  assert.match(html, /ZULU 00:33:24Z/);
  assert.match(html, /https:\/\/basemaps\.cartocdn\.com\/dark_all\/2\/0\/0\.png/);
  assert.match(html, /basemaps\.cartocdn\.com\/dark_all\/2\/3\/3\.png/);
  assert.equal(html.includes('tile.openstreetmap.org'), false);
  assert.match(html, /CARTO Dark Matter/);
  assert.match(html, /&copy; OpenStreetMap contributors/);
  assert.match(html, /NATURAL HAZARDS/);
  assert.match(html, /ACTIVE FIRES<\/span><strong>3<\/strong>/);
  assert.match(html, /STATUS: LIVE/);
  assert.match(html, /class="osiris-mode"/);
  assert.match(html, /class="osiris-readout"/);
  assert.match(html, /<th>Date\/time<\/th>/);
  assert.match(html, /<th>Confidence<\/th>/);
  assert.match(html, /osiris-legend/);
  assert.match(html, /osiris-marker--volcano/);
  assert.equal((html.match(/class="osiris-tile"/g) || []).length, 16);
  assert.equal((html.match(/class="osiris-marker osiris-marker--/g) || []).length, 3);

  // Text from the feed must never become markup.
  assert.equal(html.includes('<img src=x'), false);
  assert.match(html, /&lt;img src=x onerror=alert\(0\)&gt;/);
});

test('buildOsirisViewerHtml caps markers and rows and reports truncation', () => {
  const inner = { fires: fires(300), total: 300, source: 'VIIRS', timestamp: 'now', truncated: true };
  const html = buildOsirisViewerHtml({ tool: 'osiris_feed', output: sseOutput(inner) });
  assert.equal((html.match(/class="osiris-marker osiris-marker--/g) || []).length, 200);
  const tbody = html.match(/<tbody>([\s\S]*?)<\/tbody>/);
  assert.ok(tbody);
  assert.equal((tbody[1].match(/<tr>/g) || []).length, 50);
  assert.match(html, /Map shows 200 of 300 events\./);
  assert.match(html, /Table shows 50 of 300 events\./);
  assert.match(html, /truncated by the tool/);
});

test('buildOsirisViewerHtml stays empty for non-OSIRIS but opens the UI for OSIRIS errors', () => {
  const inner = { fires: fires(2), total: 2 };
  assert.equal(buildOsirisViewerHtml({ tool: 'bash', output: sseOutput(inner) }), '');

  const unparseable = buildOsirisViewerHtml(
    { tool: 'osiris_feed', output: 'garbage' },
    { webgl2: true },
  );
  assert.match(unparseable, /class="osiris-stream-card"/);
  assert.match(unparseable, /did not return rows/);

  const failed = buildOsirisViewerHtml(
    { tool: 'osiris_feed', output: sseOutput(inner, { ok: false, status: 500 }) },
    { webgl2: true },
  );
  assert.match(failed, /class="osiris-stream-card"/);
  assert.match(failed, /did not return rows/);
});

test('buildOsirisViewerHtml explains an empty regional filter result', () => {
  const inner = { fires: [], total: 0, region: 'California', bbox: '-124.4,32.5,-114.1,42.0' };
  const output = JSON.stringify({
    ok: true,
    status: 200,
    url: 'https://osirisai.live/api/fires?days=7&bbox=-124.4%2C32.5%2C-114.1%2C42.0',
    notes: [
      'Upstream did not apply the region or bbox filter.',
      'Odysseus filtered fire rows locally to -124.4,32.5,-114.1,42.0.',
    ],
    result: JSON.stringify(inner),
  });
  const html = buildOsirisViewerHtml({ tool: 'mcp__osiris01__osiris_feed', output });
  assert.match(html, /No OSIRIS fire rows matched the requested region/);
  assert.equal(html.includes('No OSIRIS fire rows matched the requested region &lt;'), false);
});
