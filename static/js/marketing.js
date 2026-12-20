/**
 * marketing.js — Marketing central hub.
 * Connect social media accounts, Substack, and WordPress to publish organic
 * content for marketing future productions.
 *
 * HONEST LIMIT: Odysseus has NO built-in social-media / Substack / WordPress
 * publishing backend. There are no registered OAuth providers for
 * Twitter/X, LinkedIn, Instagram, Facebook, Threads, TikTok, etc. This hub:
 *   - provides a central UI to track connection state,
 *   - uses Odysseus's generic external API tooling when you wire real APIs
 *     (api_call / app_api / manage_endpoints / manage_webhooks / manage_mcp / manage_settings),
 *   - drafts organic content and prepares it for publishing,
 *   - does NOT claim to actually publish unless a real backend/API is connected.
 * No secrets are stored by this panel; credentials live in your Odysseus
 * endpoints/secrets, not in the browser UI.
 */

let _marketingModal = null;

const PLATFORMS = [
  { id: 'twitter', name: 'X / Twitter', icon: '𝕏' },
  { id: 'linkedin', name: 'LinkedIn', icon: 'in' },
  { id: 'instagram', name: 'Instagram', icon: '📷' },
  { id: 'facebook', name: 'Facebook', icon: 'f' },
  { id: 'threads', name: 'Threads', icon: '@' },
  { id: 'tiktok', name: 'TikTok', icon: '♪' },
  { id: 'youtube', name: 'YouTube', icon: '▶' },
  { id: 'substack', name: 'Substack', icon: '✉' },
  { id: 'wordpress', name: 'WordPress', icon: 'W' },
  { id: 'mastodon', name: 'Mastodon', icon: '@' },
];

function _connStore() { try { return JSON.parse(localStorage.getItem('ody_marketing_connections') || '{}'); } catch (_) { return {}; } }
function _saveConn(c) { try { localStorage.setItem('ody_marketing_connections', JSON.stringify(c)); } catch (_) {} }

async function openMarketing() {
  if (!_marketingModal) { _buildMarketingModal(); document.body.appendChild(_marketingModal); }
  _marketingModal.classList.remove('hidden');
  _wireMarketingHandlers();
  _renderConnections();
}

function closeMarketing() { if (_marketingModal) _marketingModal.classList.add('hidden'); }

function _wireMarketingHandlers() {
  const modal = _marketingModal;
  const closeBtn = modal.querySelector('.modal-close'); if (closeBtn) closeBtn.onclick = () => closeMarketing();
  const footerClose = modal.querySelector('#marketing-close-btn'); if (footerClose) footerClose.onclick = () => closeMarketing();
  modal.onclick = (e) => { if (e.target === modal) closeMarketing(); };
  const publishBtn = modal.querySelector('#marketing-publish-btn'); if (publishBtn) publishBtn.onclick = () => _preparePublish();
  const draftBtn = modal.querySelector('#marketing-draft-btn'); if (draftBtn) draftBtn.onclick = () => _draftContent();
}

function _buildMarketingModal() {
  const modal = document.createElement('div');
  modal.id = 'marketing-modal'; modal.className = 'modal';
  modal.innerHTML = `
    <div class="modal-content marketing-panel" style="max-width:950px;max-height:90vh;">
      <div class="modal-header" style="display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid #e2e8f0;">
        <div style="display:flex;align-items:center;gap:8px;">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="color:#ec4899;"><path d="M3 11l18-5v12L3 13z"/><path d="M11.6 16.8a3 3 0 1 1-5.8-1.6"/></svg>
          <h2 style="margin:0;font-size:16px;">Marketing Hub</h2>
        </div>
        <button class="modal-close" style="background:none;border:none;cursor:pointer;font-size:18px;color:#64748b;">×</button>
      </div>
      <div class="modal-body" style="padding:16px;overflow-y:auto;max-height:75vh;">
        <div style="padding:10px 12px;background:#fdf2f8;border-radius:8px;border-left:4px solid #ec4899;margin-bottom:12px;font-size:12px;color:#9d174d;">
          <strong>Central hub.</strong> Connect social media, Substack, and WordPress to publish organic content for marketing future productions.
          <br><em>Honest limit: no built-in social/Substack/WordPress publishing backend. Real posting requires wiring your own APIs (api_call / app_api / manage_endpoints / manage_webhooks / manage_mcp). No secrets stored here.</em>
        </div>
        <div style="font-weight:600;color:#1e293b;margin-bottom:8px;font-size:13px;">Connections</div>
        <div id="marketing-connections"></div>
        <div style="font-weight:600;color:#1e293b;margin:16px 0 8px;font-size:13px;">Organic Content</div>
        <textarea id="marketing-content" style="width:100%;min-height:120px;padding:10px;border:1px solid #e2e8f0;border-radius:6px;font-size:13px;resize:vertical;" placeholder="Write organic content to publish across connected accounts for marketing future productions..."></textarea>
        <div style="margin-top:10px;display:flex;gap:8px;flex-wrap:wrap;">
          <button id="marketing-draft-btn" style="padding:8px 16px;background:#8b5cf6;color:white;border:none;border-radius:6px;cursor:pointer;font-size:13px;">Draft with Librarian</button>
          <button id="marketing-publish-btn" style="padding:8px 16px;background:#ec4899;color:white;border:none;border-radius:6px;cursor:pointer;font-size:13px;">Publish Organic Content</button>
        </div>
        <div id="marketing-results" style="margin-top:12px;display:none;padding:12px;background:#f8fafc;border-radius:8px;"></div>
      </div>
      <div class="modal-footer" style="padding:12px 16px;border-top:1px solid #e2e8f0;display:flex;justify-content:flex-end;gap:8px;">
        <button id="marketing-close-btn" style="padding:8px 16px;background:#f1f5f9;color:#475569;border:none;border-radius:6px;cursor:pointer;font-size:13px;">Close</button>
      </div>
    </div>`;
  return modal;
}

function _renderConnections() {
  const el = _marketingModal.querySelector('#marketing-connections');
  if (!el) return;
  const conns = _connStore();
  el.innerHTML = PLATFORMS.map(p => {
    const c = conns[p.id] || {};
    const connected = !!c.connected;
    return `<div style="display:flex;align-items:center;justify-content:space-between;padding:8px 10px;border:1px solid #e2e8f0;border-radius:6px;margin-bottom:6px;">
      <span style="font-size:13px;color:#1e293b;"><strong>${p.icon}</strong> ${p.name}</span>
      <button data-platform="${p.id}" style="padding:5px 12px;background:${connected ? '#16a34a' : '#f1f5f9'};color:${connected ? 'white' : '#475569'};border:none;border-radius:4px;cursor:pointer;font-size:12px;" class="marketing-toggle-conn">${connected ? 'Connected' : 'Connect'}</button>
    </div>`;
  }).join('');
  el.querySelectorAll('.marketing-toggle-conn').forEach(btn => {
    btn.onclick = () => { const id = btn.dataset.platform; const conns = _connStore(); conns[id] = { connected: !(conns[id] && conns[id].connected) }; _saveConn(conns); _renderConnections(); };
  });
}

function _draftContent() {
  const textarea = _marketingModal.querySelector('#marketing-content');
  const token = localStorage.getItem('odysseus_token') || sessionStorage.getItem('odysseus_token');
  const headers = { 'Content-Type': 'application/json' }; if (token) headers['Authorization'] = 'Bearer ' + token;
  let sessionId = ''; try { const sm = window.sessionModule; sessionId = (sm && sm.getCurrentSessionId && sm.getCurrentSessionId()) || ''; } catch (_) {}
  // Draft organic content applying librarian; DON'T publish.
  fetch('http://127.0.0.1:7011/api/chat', { method: 'POST', headers, body: JSON.stringify({ message: 'Draft organic marketing content (apply librarian; credible sources only). Do NOT publish. Topic: marketing future productions.', session: sessionId, use_web: false }) }).then(()=>{}).catch(()=>{});
  const results = _marketingModal.querySelector('#marketing-results'); results.style.display = 'block'; results.textContent = 'Draft request sent to agent.';
}

function _preparePublish() {
  const textarea = _marketingModal.querySelector('#marketing-content');
  const content = textarea ? textarea.value.trim() : '';
  const conns = _connStore();
  const connected = PLATFORMS.filter(p => conns[p.id] && conns[p.id].connected).map(p => p.name);
  const results = _marketingModal.querySelector('#marketing-results'); results.style.display = 'block';
  // We do NOT claim to publish. Surface honest status + next steps.
  results.innerHTML = `
    <strong>Publish request prepared (not sent).</strong><br>
    Content length: ${content.length} chars<br>
    Connected accounts: ${connected.length ? connected.join(', ') : 'none'}<br>
    <span style="font-size:12px;color:#64748b;">No built-in publishing backend. Wire real APIs (api_call / app_api / manage_endpoints / manage_webhooks / manage_mcp) with your credentials in Odysseus secrets, then confirm to publish. No secrets stored here.</span>`;
}

export { openMarketing, closeMarketing };