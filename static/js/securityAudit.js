/**
 * securityAudit.js — Security Audit hub for software & coding prototypes.
 * Audit security issues, attacks, open ports, data egress, glitches, pen testing.
 * Distinction: Cyber Security = SkyNet ecosystem; Security Audit = software/coding prototypes.
 * Goal: prototype "moat" + "containerized ecosystem inside each account".
 *
 * HONEST LIMITS:
 *  - No built-in full pen-test/scanner backend. Uses available Odysseus tools.
 *  - Authorized only; no third-party; no unknown/private IP scanning; no destructive probes.
 *  - No printing/copying secrets; redacted findings. No claiming "secure."
 *  - Cannot verify currently every prototype is containerized per-account / a "moat."
 */

let _auditModal = null;

async function openSecurityAudit() {
  if (!_auditModal) { _buildAuditModal(); document.body.appendChild(_auditModal); }
  _auditModal.classList.remove('hidden');
  _wireAuditHandlers();
}

function closeSecurityAudit() { if (_auditModal) _auditModal.classList.add('hidden'); }

function _wireAuditHandlers() {
  const modal = _auditModal;
  const closeBtn = modal.querySelector('.modal-close'); if (closeBtn) closeBtn.onclick = () => closeSecurityAudit();
  const footerClose = modal.querySelector('#audit-close-btn'); if (footerClose) footerClose.onclick = () => closeSecurityAudit();
  modal.onclick = (e) => { if (e.target === modal) closeSecurityAudit(); };
  const auditBtn = modal.querySelector('#audit-run-btn'); if (auditBtn) auditBtn.onclick = () => _runAudit();
}

function _buildAuditModal() {
  const modal = document.createElement('div');
  modal.id = 'security-audit-modal'; modal.className = 'modal';
  modal.innerHTML = `
    <div class="modal-content audit-panel" style="max-width:950px;max-height:90vh;">
      <div class="modal-header" style="display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid #e2e8f0;">
        <div style="display:flex;align-items:center;gap:8px;">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="color:#b91c1c;"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>
          <h2 style="margin:0;font-size:16px;">Security Audit — Software & Coding Prototypes</h2>
        </div>
        <button class="modal-close" style="background:none;border:none;cursor:pointer;font-size:18px;color:#64748b;">×</button>
      </div>
      <div class="modal-body" style="padding:16px;overflow-y:auto;max-height:75vh;">
        <div style="padding:10px 12px;background:#fef2f2;border-radius:8px;border-left:4px solid #b91c1c;margin-bottom:12px;font-size:12px;color:#991b1b;">
          <strong>⚠️ Authorized Use Only</strong> — Audit prototypes you own/are authorized to test. <strong>Cyber Security</strong> = SkyNet ecosystem; <strong>Security Audit</strong> = software & coding prototypes.
          <br><em>Honest limits: no built-in full pen-test/scanner; no third-party/unknown-IP scanning; no destructive probes; <strong>no secret values printed/copied</strong>; can't claim "secure."</em>
        </div>
        <div style="font-weight:600;color:#1e293b;margin:12px 0 8px;font-size:13px;">Audit checks (own prototype, authorized)</div>
        <ul style="font-size:12px;color:#475569;line-height:1.6;margin:0 0 12px;padding-left:18px;">
          <li>Security issues: injection, authn/authz, insecure defaults, unsafe deserialization, missing validation, hardcoded creds (redacted)</li>
          <li>Attacks / known vulnerabilities: recent CVEs for used libraries (credible sources); dependency scan</li>
          <li>Open ports / exposed services: own host, safe read-only; minimize surface; bind localhost; close unnecessary</li>
          <li>Data egress: outbound calls, telemetry, secret exfil, unrestricted fetch, logging secrets (redacted)</li>
          <li>Glitches / robustness: errors, crashes, races, unhandled, edge cases, resource exhaustion, DoS, retry storms</li>
          <li>Pen testing (authorized, own prototype, safe, sandboxed; not production/others; not destructive)</li>
        </ul>
        <div style="padding:10px 12px;background:#f0fdf4;border-radius:8px;border-left:4px solid #16a34a;margin-bottom:12px;font-size:12px;color:#166534;">
          <strong>Goal: "Moat" + containerized ecosystem inside each account.</strong> Verify, don't assume. Aim: isolated per-account container; no shared secrets across accounts; per-account secrets store; least privilege; minimal base; non-privileged; read-only fs; network + egress policy; resource limits; monitoring; strong boundary/authn/authz; no cross-account leakage. Can't claim already achieved. <em>Ask before building containerization/infra.</em>
        </div>
        <div style="margin:12px 0;">
          <button id="audit-run-btn" style="padding:8px 16px;background:#b91c1c;color:white;border:none;border-radius:6px;cursor:pointer;font-size:13px;">Run Security Audit</button>
        </div>
        <div id="audit-results" style="margin-top:12px;display:none;padding:12px;background:#f8fafc;border-radius:8px;"></div>
      </div>
      <div class="modal-footer" style="padding:12px 16px;border-top:1px solid #e2e8f0;display:flex;justify-content:flex-end;gap:8px;">
        <button id="audit-close-btn" style="padding:8px 16px;background:#f1f5f9;color:#475569;border:none;border-radius:6px;cursor:pointer;font-size:13px;">Close</button>
      </div>
    </div>`;
  return modal;
}

function _runAudit() {
  const results = _auditModal.querySelector('#audit-results'); results.style.display = 'block';
  const token = localStorage.getItem('odysseus_token') || sessionStorage.getItem('odysseus_token');
  const headers = { 'Content-Type': 'application/json' }; if (token) headers['Authorization'] = 'Bearer ' + token;
  let sessionId = ''; try { const sm = window.sessionModule; sessionId = (sm && sm.getCurrentSessionId && sm.getCurrentSessionId()) || ''; } catch (_) {}
  const what = 'Security Audit (own software/coding prototype, authorized): find security issues, attacks/known CVEs, open ports, data egress, glitches, pen-test safely. Redacted findings; do NOT print or copy secrets; no third-party/unknown-IP; no destructive probes; can\'t claim secure. Goal: prototype moat + containerized ecosystem inside each account — verify, don\'t assume. Use security-audit skill.';
  fetch('http://127.0.0.1:7011/api/chat', { method: 'POST', headers, body: JSON.stringify({ message: what, session: sessionId, use_web: true }) }).then(()=>{}).catch(()=>{});
  results.innerHTML = `<strong>Security audit request sent to agent.</strong><br><span style="font-size:12px;color:#64748b;">No built-in full scanner; redacted findings only; secrets not printed; not runtime-verified; not claiming secure. Containerization/"moat" not verified/assumed; ask before infra changes.</span>`;
}

export { openSecurityAudit, closeSecurityAudit };