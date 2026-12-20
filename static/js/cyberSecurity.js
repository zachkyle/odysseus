/**
 * cyberSecurity.js — Cyber Security central hub for the SkyNet ecosystem.
 * Connect cyber-security tools & skills; test ecosystem health; scan for
 * data egress, exposed secrets, vulnerabilities, new attacks. Authorized use only.
 *
 * HONEST LIMITS:
 *  - No built-in full security scanner backend. This hub connects available
 *    Odysseus tools + skills; it does NOT run nmap/metasploit/Kali itself unless
 *    those are available/authorized via bash/python/manage_mcp in a real turn.
 *  - "scan the internet for any IP that is not publically published" is NOT
 *    possible/safe: cannot enumerate unknown private IPs; only check YOUR OWN
 *    exposure; only scan systems you own/are authorized to test.
 *  - "scan the internet for passwords/api keys" is limited: cannot scan unknown
 *    targets; only scan YOUR OWN sources for accidentally leaked secrets.
 *  - NEVER print secret values; secrets in Secrets/ not printed/copied. Redacted findings only.
 *  - Cannot claim ecosystem fully protected or no vulnerabilities.
 */

let _cyberModal = null;

const ECOSYSTEM = [
  'windows pc', 'oracle server', 'ubuntu server', 'kali linux', 'google cloud',
  'Jarvis HUD', 'onedrive', 'Odysseus', 'MCPs', 'bridges', 'SSH', 'PowerShell',
  'Jarvis sensors', 'webhooks', 'endpoints', 'software', 'hardware', 'APIs'
];

async function openCyberSecurity() {
  if (!_cyberModal) { _buildCyberModal(); document.body.appendChild(_cyberModal); }
  _cyberModal.classList.remove('hidden');
  _wireCyberHandlers();
}

function closeCyberSecurity() { if (_cyberModal) _cyberModal.classList.add('hidden'); }

function _wireCyberHandlers() {
  const modal = _cyberModal;
  const closeBtn = modal.querySelector('.modal-close'); if (closeBtn) closeBtn.onclick = () => closeCyberSecurity();
  const footerClose = modal.querySelector('#cyber-close-btn'); if (footerClose) footerClose.onclick = () => closeCyberSecurity();
  modal.onclick = (e) => { if (e.target === modal) closeCyberSecurity(); };
  const scanBtn = modal.querySelector('#cyber-scan-btn'); if (scanBtn) scanBtn.onclick = () => _runCyberScan();
  const healthBtn = modal.querySelector('#cyber-health-btn'); if (healthBtn) healthBtn.onclick = () => _runCyberScan('health');
}

function _buildCyberModal() {
  const modal = document.createElement('div');
  modal.id = 'cybersecurity-modal'; modal.className = 'modal';
  modal.innerHTML = `
    <div class="modal-content cyber-panel" style="max-width:950px;max-height:90vh;">
      <div class="modal-header" style="display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid #e2e8f0;">
        <div style="display:flex;align-items:center;gap:8px;">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="color:#dc2626;"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/></svg>
          <h2 style="margin:0;font-size:16px;">Cyber Security — Protect the SkyNet Ecosystem</h2>
        </div>
        <button class="modal-close" style="background:none;border:none;cursor:pointer;font-size:18px;color:#64748b;">×</button>
      </div>
      <div class="modal-body" style="padding:16px;overflow-y:auto;max-height:75vh;">
        <div style="padding:10px 12px;background:#fef2f2;border-radius:8px;border-left:4px solid #dc2626;margin-bottom:12px;font-size:12px;color:#991b1b;">
          <strong>⚠️ Authorized Use Only</strong> — Scan only systems you own or are authorized to test. Protect your own <strong>SkyNet ecosystem</strong>.
          <br><em>Honest limits: no built-in full scanner; cannot scan internet for unknown/non-public IPs; cannot scan unknown targets for passwords/API keys; <strong>never prints secret values</strong> (secrets in Secrets/ not printed/copied); cannot claim fully protected.</em>
        </div>
        <div style="font-weight:600;color:#1e293b;margin-bottom:8px;font-size:13px;">SkyNet Ecosystem Scope</div>
        <div style="display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px;">${ECOSYSTEM.map(e => `<span style="background:#f1f5f9;color:#475569;padding:3px 8px;border-radius:4px;font-size:11px;">${e}</span>`).join('')}</div>
        <div style="font-weight:600;color:#1e293b;margin:12px 0 8px;font-size:13px;">What it checks (own ecosystem, authorized)</div>
        <ul style="font-size:12px;color:#475569;line-height:1.6;margin:0 0 12px;padding-left:18px;">
          <li>Ecosystem health: services reachable, MCPs connected, no obvious misconfig</li>
          <li>Data egress: suspected outbound secret/data leakage (redacted, value not shown)</li>
          <li>Exposed secrets in own files: api keys, passwords, tokens, private keys, .env, Secrets/ (redacted; not printed; not copied)</li>
          <li>Vulnerabilities in own systems/software/hardware: outdated, default creds, open ports on your hosts, missing TLS, known CVEs</li>
          <li>New attacks: recent CVEs/advisories from credible sources relevant to your components</li>
          <li>Own exposure; NOT scanning unknown/non-public IPs or third-party targets</li>
        </ul>
        <div style="margin:12px 0;display:flex;gap:8px;flex-wrap:wrap;">
          <button id="cyber-health-btn" style="padding:8px 16px;background:#16a34a;color:white;border:none;border-radius:6px;cursor:pointer;font-size:13px;">Test Ecosystem Health</button>
          <button id="cyber-scan-btn" style="padding:8px 16px;background:#dc2626;color:white;border:none;border-radius:6px;cursor:pointer;font-size:13px;">Scan (data egress + secrets + vulns)</button>
        </div>
        <div id="cyber-results" style="margin-top:12px;display:none;padding:12px;background:#f8fafc;border-radius:8px;"></div>
      </div>
      <div class="modal-footer" style="padding:12px 16px;border-top:1px solid #e2e8f0;display:flex;justify-content:flex-end;gap:8px;">
        <button id="cyber-close-btn" style="padding:8px 16px;background:#f1f5f9;color:#475569;border:none;border-radius:6px;cursor:pointer;font-size:13px;">Close</button>
      </div>
    </div>`;
  return modal;
}

function _runCyberScan(mode = 'scan') {
  const results = _cyberModal.querySelector('#cyber-results'); results.style.display = 'block';
  // Honest: do not claim we actually scanned; instruct agent; don't print secrets.
  const token = localStorage.getItem('odysseus_token') || sessionStorage.getItem('odysseus_token');
  const headers = { 'Content-Type': 'application/json' }; if (token) headers['Authorization'] = 'Bearer ' + token;
  let sessionId = ''; try { const sm = window.sessionModule; sessionId = (sm && sm.getCurrentSessionId && sm.getCurrentSessionId()) || ''; } catch (_) {}
  const what = mode === 'health'
    ? 'Cyber Security: test health of the SkyNet ecosystem (services, MCPs, bridges, software, hardware). Do NOT print secret values. Report redacted findings. Do NOT scan unauthorized targets.'
    : 'Cyber Security: scan OWN SkyNet ecosystem for data egress, accidentally exposed secrets (api keys, passwords, tokens, private keys, .env, Secrets/), and vulnerabilities in own software/hardware. Redact values; do NOT print or copy secrets; do NOT scan unknown/non-public IPs or unauthorized targets. Use credible sources for CVEs. Report only verified, redacted findings.';
  fetch('http://127.0.0.1:7011/api/chat', { method: 'POST', headers, body: JSON.stringify({ message: what + ' Use the cyber-security skill.', session: sessionId, use_web: true }) }).then(()=>{}).catch(()=>{});
  results.innerHTML = `<strong>${mode === 'health' ? 'Health check' : 'Cyber scan'} request sent to agent.</strong><br><span style="font-size:12px;color:#64748b;">No built-in scanner; uses available Odysseus tools. Redacted findings only; secret values are NOT printed. Not runtime-verified. Not claiming fully protected.</span>`;
}

export { openCyberSecurity, closeCyberSecurity };