/**
 * palpatine.js — Palpatine OSINT & Cyber Security panel.
 * Performs real OSINT web searches for personal information found in chat context.
 * Asks clarifying questions to narrow the search scope.
 * Authorized use only — investigate your own public data and test your own systems.
 */

// Real-estate sources (NOT MLS; no paid MLS; can't verify MLS name/origin; open-source + public records; free only; can't verify live)
const REAL_ESTATE_SOURCES = [
  // Open-source real-estate apps/CMS/CRM (not verified live)
  'open-source real-estate apps', 'open-source real-estate CMS', 'open-source real-estate CRM',
  // OpenStreetMap real-estate + parcel data
  'OpenStreetMap', 'openstreetmap.org', 'OSM real-estate', 'OSM parcel data', 'OSM buildings', 'Nominatim',
  // Public property/assessor .gov
  'property assessor', 'assessor.gov', '.gov assessor', 'tax assessor', 'property tax records', 'public property records',
  // Open data portals
  'open data portals', 'data.gov', 'usa.gov', 'opendatasoft', 'socrata', 'ckan', 'open data',
  // Public real estate records (separate from MLS; often free on .gov; not verified live)
  'deeds', 'real-estate deeds', 'tax records', 'parcel records', 'assessor records',
  'ownership records', 'sales records', 'property sales', 'permits', 'building permits',
  'property owner records', 'track down owners of property', 'title records',
  'county recorder', 'land records', 'GIS', 'parcel GIS', 'court property records'
];

// OSINT sources (free / free rate-limited / freemium; do NOT pay; authorized own-data use; not verified live)
const OSINT_FREE_SOURCES = [
  'urlscan.io', 'greyhatwarefare', 'argos atlas', 'iNTERCEPT', 'IP Logger',
  'HaveIBeenPwned', 'haveibeenpwned.com', 'EmailOSINT.org', 'emailosint.org',
  'HE3DNetworking Map', 'he3dnetworking map', 'Glant', 'Maltego', 'maltego.com',
  'Spokeo', 'spokeo.com', 'data brokers', 'whitepages', 'whitepages.com',
  'beenverified', 'beenverified.com', 'acxiom', 'corelogic', 'infomatch'
];

let _palpatineModal = null;
let _investigationState = {
  chatContext: '',
  identifiers: [],
  clarifyingAnswers: {},
  searchResults: {},
  currentStep: 'clarify' // 'clarify' | 'searching' | 'results'
};

/**
 * validateJwtFormat — guard for JWT-format tokens.
 * @param {string} token
 * @throws {Error} 'Invalid JWT format' if token is missing or not a 3-part JWT
 */
function validateJwtFormat(token) {
  if (!token || token.split('.').length !== 3) {
    throw new Error('Invalid JWT format');
  }
  return token;
}

async function openPalpatine(chatContext = '') {
  const term = (chatContext || '').trim();
  _investigationState = {
    chatContext: term,
    identifiers: _extractIdentifiers(term),
    clarifyingAnswers: {},
    searchResults: {},
    currentStep: term ? 'searching' : 'clarify'
  };

  // Auto-start OSINT search for the term in the chat box / last user message
  const autoStart = !!term;
  const defaultScope = 'personal';
  const defaultDepth = 'deep';
  _investigationState.clarifyingAnswers = autoStart
    ? { scope: defaultScope, depth: defaultDepth }
    : {};

  if (!_palpatineModal) {
    _buildPalpatineModal();
    document.body.appendChild(_palpatineModal);
  }
  _palpatineModal.classList.remove('hidden');
  _wirePalpatineHandlers();

  if (autoStart) {
    _investigationState.currentStep = 'searching';
    _renderSearchingStep();
    _runOsintSearch();
  } else {
    _renderClarifyStep();
  }
}

function closePalpatine() {
  if (_palpatineModal) {
    _palpatineModal.classList.add('hidden');
  }
}

function _wirePalpatineHandlers() {
  const modal = document.getElementById('palpatine-modal');
  if (!modal) return;

  const closeBtn = modal.querySelector('.modal-close');
  if (closeBtn) closeBtn.onclick = () => closePalpatine();
  const footerClose = modal.querySelector('#palpatine-close-btn');
  if (footerClose) footerClose.onclick = () => closePalpatine();
  modal.onclick = (e) => { if (e.target === modal) closePalpatine(); };

  const rescan = modal.querySelector('#palpatine-rescan');
  if (rescan) rescan.onclick = () => {
    _investigationState.currentStep = 'clarify';
    _investigationState.searchResults = {};
    _renderClarifyStep();
  };
}

function _buildPalpatineModal() {
  const modal = document.createElement('div');
  modal.id = 'palpatine-modal';
  modal.className = 'modal';
  modal.innerHTML = `
    <div class="modal-content palpatine-panel" style="max-width: 950px; max-height: 90vh;">
      <div class="modal-header" style="display:flex; align-items:center; justify-content:space-between; padding:12px 16px; border-bottom:1px solid #e2e8f0;">
        <div style="display:flex; align-items:center; gap:8px;">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="color:#f59e0b;">
            <circle cx="12" cy="12" r="10"/>
            <path d="M12 2a7 7 0 0 0 0 20 4 4 0 0 1 0-8 4 4 0 0 0 0-8"/>
            <path d="M9 12l2 2 4-4"/>
          </svg>
          <h2 style="margin:0; font-size:16px;">Palpatine — OSINT Investigation</h2>
        </div>
        <button class="modal-close" style="background:none; border:none; cursor:pointer; font-size:18px; color:#64748b;">×</button>
      </div>
      <div class="modal-body" style="padding:16px; overflow-y:auto; max-height:75vh;">
        <div id="palpatine-warning" style="padding:12px; background:#fef3c7; border-radius:8px; border-left:4px solid #d97706; margin-bottom:16px; font-size:13px; color:#92400e;">
          <strong>⚠️ Authorized Use Only</strong> — Investigate your own public data and test your own systems. Do not use against systems or data you do not own or have explicit permission to test.
        </div>
        <div id="palpatine-content"></div>
      </div>
      <div class="modal-footer" style="padding:12px 16px; border-top:1px solid #e2e8f0; display:flex; justify-content:flex-end; gap:8px;">
        <button id="palpatine-close-btn" style="padding:8px 16px; background:#f1f5f9; color:#475569; border:none; border-radius:6px; cursor:pointer; font-size:13px;">Close</button>
      </div>
    </div>
  `;

  return modal;
}

function _extractIdentifiers(text) {
  if (!text) return [];
  const ids = [];
  const emails = text.match(/[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}/g);
  if (emails) emails.forEach(e => ids.push({ type: 'Email', value: e }));
  const phones = text.match(/(\+?\d{1,3}[-.\s]?)?\(?\d{3}\)?[-.\s]?\d{3}[-.\s]?\d{4}/g);
  if (phones) phones.forEach(p => ids.push({ type: 'Phone', value: p }));
  const users = text.match(/@([a-zA-Z0-9_]{3,})/g);
  if (users) users.forEach(u => ids.push({ type: 'Username', value: u }));
  const names = text.match(/\b[A-Z][a-z]+ [A-Z][a-z]+\b/g);
  if (names) names.forEach(n => ids.push({ type: 'Name', value: n }));
  const seen = new Set();
  return ids.filter(i => {
    if (seen.has(i.value)) return false;
    seen.add(i.value);
    return true;
  });
}

function _renderClarifyStep() {
  const content = document.getElementById('palpatine-content');
  const ids = _investigationState.identifiers;

  let idHtml = '';
  if (ids.length > 0) {
    idHtml = `
      <div style="margin-bottom:16px; padding:12px; background:#f1f5f9; border-radius:8px; border-left:4px solid #3b82f6;">
        <div style="font-weight:600; color:#1e293b; margin-bottom:8px; font-size:13px;">Identifiers Found in Chat</div>
        <div style="display:flex; flex-wrap:wrap; gap:6px;">
          ${ids.map(i => `<span style="background:#e2e8f0; color:#475569; padding:2px 6px; border-radius:4px; font-size:11px;"><strong>${i.type}:</strong> ${i.value}</span>`).join('')}
        </div>
      </div>`;
  } else {
    idHtml = `
      <div style="margin-bottom:16px; padding:12px; background:#f1f5f9; border-radius:8px; border-left:4px solid #94a3b8;">
        <div style="font-weight:600; color:#1e293b; margin-bottom:8px; font-size:13px;">No Identifiers Found</div>
        <div style="font-size:12px; color:#64748b;">Enter personal info (name, email, phone, domain) in the chat and click Palpatine again.</div>
      </div>`;
  }

  content.innerHTML = `
    ${idHtml}
    <div style="margin-bottom:16px;">
      <div style="font-weight:600; color:#1e293b; margin-bottom:12px; font-size:13px;">Clarifying Questions — Narrow Your OSINT Search</div>
      <div style="display:grid; grid-template-columns: 1fr 1fr; gap:12px;">
        <div style="padding:12px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px;">
          <div style="font-weight:600; color:#1e293b; font-size:13px; margin-bottom:4px;">1. What type of investigation?</div>
          <div style="font-size:12px; color:#64748b; margin-bottom:8px;">Choose the focus of your search.</div>
          <button onclick="window._palpatineSetClarify('scope', 'personal')" style="width:100%; padding:8px; background:#3b82f6; color:white; border:none; border-radius:4px; cursor:pointer; font-size:12px;">Personal Information (name, email, phone)</button>
          <button onclick="window._palpatineSetClarify('scope', 'domain')" style="width:100%; padding:8px; background:#3b82f6; color:white; border:none; border-radius:4px; cursor:pointer; font-size:12px; margin-top:6px;">Domain & IP (websites you own)</button>
          <button onclick="window._palpatineSetClarify('scope', 'username')" style="width:100%; padding:8px; background:#3b82f6; color:white; border:none; border-radius:4px; cursor:pointer; font-size:12px; margin-top:6px;">Username / Social Media</button>
          <button onclick="window._palpatineSetClarify('scope', 'breach')" style="width:100%; padding:8px; background:#3b82f6; color:white; border:none; border-radius:4px; cursor:pointer; font-size:12px; margin-top:6px;">Password Leaks & Breach Data</button>
        </div>
        <div style="padding:12px; background:#f8fafc; border:1px solid #e2e8f0; border-radius:8px;">
          <div style="font-weight:600; color:#1e293b; font-size:13px; margin-bottom:4px;">2. Search Depth</div>
          <div style="font-size:12px; color:#64748b; margin-bottom:8px;">How deep should the search go?</div>
          <button onclick="window._palpatineSetClarify('depth', 'quick')" style="width:100%; padding:8px; background:#10b981; color:white; border:none; border-radius:4px; cursor:pointer; font-size:12px;">Quick (top results)</button>
          <button onclick="window._palpatineSetClarify('depth', 'deep')" style="width:100%; padding:8px; background:#10b981; color:white; border:none; border-radius:4px; cursor:pointer; font-size:12px; margin-top:6px;">Deep (multiple pages, data brokers)</button>
        </div>
      </div>
      <div style="margin-top:16px; text-align:right;">
        <button id="palpatine-start-search" style="padding:10px 20px; background:#f59e0b; color:white; border:none; border-radius:6px; cursor:pointer; font-size:13px; font-weight:600;" disabled>
          Start OSINT Search
        </button>
      </div>
    </div>
  `;

  // Enable start button when both selections made
  const startBtn = document.getElementById('palpatine-start-search');
  const checkReady = () => {
    const a = _investigationState.clarifyingAnswers;
    startBtn.disabled = !(a.scope && a.depth);
  };
  window._palpatineSetClarify = (key, value) => {
    _investigationState.clarifyingAnswers[key] = value;
    checkReady();
    // Visual feedback
    document.querySelectorAll('#palpatine-content button').forEach(btn => {
      if (btn.textContent.includes(value) || btn.textContent === value) {
        btn.style.background = '#16a34a';
      }
    });
  };
  checkReady();

  const startSearchBtn = document.getElementById('palpatine-start-search');
  if (startSearchBtn) {
    startSearchBtn.onclick = () => {
      _investigationState.currentStep = 'searching';
      _renderSearchingStep();
      _runOsintSearch();
    };
  }
}

async function _renderSearchingStep() {
  const content = document.getElementById('palpatine-content');
  content.innerHTML = `
    <div style="text-align:center; padding:40px 20px;">
      <div style="font-size:24px; margin-bottom:12px;">🔍</div>
      <div style="font-weight:600; color:#1e293b; margin-bottom:8px;">Running OSINT Search</div>
      <div id="palpatine-search-status" style="font-size:12px; color:#64748b;">Initializing search engines...</div>
      <div style="margin-top:16px; font-size:11px; color:#94a3b8;">Scope: ${_investigationState.clarifyingAnswers.scope} | Depth: ${_investigationState.clarifyingAnswers.depth}</div>
    </div>
  `;
}

async function _runOsintSearch() {
  const statusEl = document.getElementById('palpatine-search-status');
  const { scope, depth } = _investigationState.clarifyingAnswers;
  const ids = _investigationState.identifiers;

  // Build search queries based on scope and identifiers
  const queries = _buildSearchQueries(scope, ids, depth);

  _investigationState.searchResults = {};

  for (let i = 0; i < queries.length; i++) {
    const q = queries[i];
    if (statusEl) statusEl.textContent = `Searching: ${q} (${i + 1}/${queries.length})`;

    try {
      const results = await _webSearch(q, depth === 'deep' ? 10 : 5);
      _investigationState.searchResults[q] = results;
    } catch (err) {
      _investigationState.searchResults[q] = { error: err.message };
    }

    // Small delay to avoid rate limiting
    await new Promise(r => setTimeout(r, 500));
  }

  _investigationState.currentStep = 'results';
  _renderResultsStep();
}

function _buildSearchQueries(scope, ids, depth) {
  const queries = [];
  const names = ids.filter(i => i.type === 'Name').map(i => i.value);
  const emails = ids.filter(i => i.type === 'Email').map(i => i.value);
  const usernames = ids.filter(i => i.type === 'Username').map(i => i.value);
  const domains = ids.filter(i => i.type === 'Domain').map(i => i.value);
  const phones = ids.filter(i => i.type === 'Phone').map(i => i.value);
  const isDeep = depth === 'deep';

  if (scope === 'personal' || scope === 'breach' || scope === 'gov') {
    names.forEach(n => {
      queries.push(`"${n}" public information`);
      queries.push(`"${n}" address phone`);
      // Public government records + court docs + courthouses + tax records
      queries.push(`"${n}" public government records`);
      queries.push(`"${n}" court records`);
      queries.push(`"${n}" court documents`);
      queries.push(`"${n}" courthouse`);
      queries.push(`"${n}" tax records`);
      queries.push(`"${n}" property tax records`);
      if (isDeep) {
        queries.push(`"${n}" infomatch data broker`);
        queries.push(`"${n}" personal details public records`);
        queries.push(`"${n}" PACER federal court records`);
        queries.push(`"${n}" state court records case search`);
        queries.push(`"${n}" municipal public records`);
        queries.push(`"${n}" property records assessor`);
        queries.push(`"${n}" bankruptcy records`);
        queries.push(`"${n}" government databases`);
      }
    });
    emails.forEach(e => {
      queries.push(`"${e}" email breach leak`);
      queries.push(`"${e}" public profile`);
      if (isDeep) queries.push(`"${e}" data broker infomatch`);
    });
    usernames.forEach(u => {
      queries.push(`"${u}" social media profile`);
      queries.push(`"${u}" username search`);
    });
    phones.forEach(p => {
      queries.push(`"${p}" phone number owner`);
    });
  }

  if (scope === 'domain') {
    domains.forEach(d => {
      queries.push(`"${d}" WHOIS registration`);
      queries.push(`"${d}" IP address DNS`);
      if (isDeep) queries.push(`"${d}" subdomain security headers`);
    });
  }

  if (scope === 'breach') {
    emails.forEach(e => {
      queries.push(`"${e}" password leak`);
      queries.push(`"${e}" data breach`);
    });
    names.forEach(n => {
      queries.push(`"${n}" password leak breach`);
    });
  }

  // If no identifiers found, use chat context as search query
  if (queries.length === 0 && _investigationState.chatContext) {
    queries.push(`"${_investigationState.chatContext.substring(0, 100)}" public information`);
  }

  return queries.slice(0, isDeep ? 12 : 8);
}

async function _webSearch(query, numResults) {
  // Use Odysseus chat endpoint with web search enabled
  const token = localStorage.getItem('odysseus_token') ||
                sessionStorage.getItem('odysseus_token') ||
                document.cookie.match('(?:^|; )odysseus_token=([^;]*)')?.[1];

  // Get current session ID
  let sessionId = '';
  try {
    const sessionModule = window.sessionModule;
    if (sessionModule) {
      if (sessionModule.getCurrentSessionId) {
        sessionId = sessionModule.getCurrentSessionId() || '';
      }
      if (!sessionId && sessionModule.getSessions) {
        const sessions = sessionModule.getSessions();
        if (sessions && sessions.length > 0) {
          sessionId = sessions[sessions.length - 1].id;
        }
      }
    }
  } catch (_) {}

  const headers = { 'Content-Type': 'application/json' };
  if (token) headers['Authorization'] = 'Bearer ' + token;

  const body = {
    message: `Search the web for: ${query}. Return key findings, URLs, and any relevant personal data, public records, or breach information found. Focus on factual, verifiable information. ALSO use public government records: court documents, courthouses, tax records, property records, PACER, state/federal court case searches, municipal public records, official government databases. ALSO use OSINT sources when available and authorized for own-data investigation: urlscan.io, greyhatwarefare, Argos Atlas, iNTERCEPT, IP Logger, Have I Been Pwned (haveibeenpwned.com), EmailOSINT.org, HE3DNetworking Map, Glant, Maltego, Spokeo, and other data brokers. USE FREE SOURCES ONLY: free, free rate-limited, or freemium/free-tier; DO NOT pay for anything. If a site requires payment, skip it. Do not use IP Logger or any tracking to capture others' IPs; only check own exposure/authorized. Do not print secret values. People, places, things. Not verified live. ALSO add real-estate capability (NOT MLS; no paid MLS; can't verify MLS name; free only; not verified live): open-source real-estate apps/CMS/CRM; OpenStreetMap real-estate + parcel data; public property/assessor .gov; open data portals; public real-estate records (deeds, tax, parcel, assessor, ownership, sales, permits); track down owners of property using public property records (not claiming complete/accurate; not printing secrets; not unauthorized; can't verify).`,
    session: sessionId,
    use_web: true,
    use_research: false
  };

  const response = await fetch('http://127.0.0.1:7011/api/chat', {
    method: 'POST',
    headers,
    body: JSON.stringify(body)
  });

  if (!response.ok) {
    const errorText = await response.text().catch(() => '');
    throw new Error('HTTP ' + response.status + (errorText ? ': ' + errorText.substring(0, 200) : ''));
  }

  const data = await response.json();
  return { query, results: data, source: 'odysseus_chat' };
}

function _renderResultsStep() {
  const content = document.getElementById('palpatine-content');
  const results = _investigationState.searchResults;
  const queryKeys = Object.keys(results);

  let html = `
    <div style="margin-bottom:16px;">
      <div style="font-weight:600; color:#1e293b; margin-bottom:8px; font-size:13px;">OSINT Search Results</div>
      <div style="font-size:12px; color:#64748b;">Scope: ${_investigationState.clarifyingAnswers.scope} | Depth: ${_investigationState.clarifyingAnswers.depth} | Queries: ${queryKeys.length}</div>
    </div>
  `;

  if (queryKeys.length === 0) {
    html += `<div style="padding:20px; text-align:center; color:#64748b;">No search results found.</div>`;
  } else {
    queryKeys.forEach(q => {
      const r = results[q];
      if (r.error) {
        html += `<div style="margin-bottom:12px; padding:10px; background:#fef2f2; border-radius:6px; border-left:3px solid #dc2626;">
          <div style="font-weight:600; color:#991b1b; font-size:12px;">Query: ${q}</div>
          <div style="font-size:11px; color:#64748b;">Error: ${r.error}</div>
        </div>`;
        return;
      }

      // Extract text response from chat data
      const responseText = r.results ? _extractResponseText(r.results) : '';
      const hasData = responseText && responseText.length > 10;

      html += `
        <div style="margin-bottom:16px; padding:12px; background:#f8fafc; border-radius:8px; border:1px solid #e2e8f0;">
          <div style="font-weight:600; color:#1e293b; margin-bottom:8px; font-size:13px;">🔍 "${q}"</div>
          ${hasData ? `
            <div style="font-size:12px; color:#475569; line-height:1.5; white-space:pre-wrap;">${responseText}</div>
          ` : `
            <div style="font-size:11px; color:#94a3b8;">No readable results returned.</div>
          `}
        </div>
      `;
    });
  }

  html += `
    <div style="margin-top:16px; padding:12px; background:#f0f9ff; border-radius:8px; border:1px solid #bae6fd;">
      <div style="font-weight:600; color:#0369a1; font-size:12px; margin-bottom:6px;">Next Steps</div>
      <div style="font-size:12px; color:#475569;">
        • Review results above for your public data<br>
        • For password leak checks, search each email on HaveIBeenPwned<br>
        • For data broker removal, visit Infomatch and submit opt-out requests<br>
        • All searches are logged for your review
      </div>
    </div>
  `;

  content.innerHTML = html;
}

function _extractResponseText(data) {
  // Try various response formats from the chat endpoint
  if (typeof data === 'string') return data;
  if (data.response) return data.response;
  if (data.message) return data.message;
  if (data.content) return data.content;
  if (data.answer) return data.answer;
  if (data.text) return data.text;
  // If it's an object with nested content
  if (data.choices && data.choices[0]) {
    return data.choices[0].message || data.choices[0].text || '';
  }
  if (data.result) return data.result;
  return JSON.stringify(data).substring(0, 2000);
}

export { openPalpatine, closePalpatine, validateJwtFormat };