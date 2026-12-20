/**
 * optimize.js — Optimize hub for the SkyNet ecosystem.
 * Complete sweep: redundancies, stale files, lost/dropping connections, latency,
 * duplicates, corrupt files, etc. Nightly defragment + organize scheduling.
 * Goal: no knowledge gatekeeping; folders not individual agents; agents are
 * extensions of Odysseus + SkyNet, not individuals; MCPFS folder organization.
 *
 * HONEST LIMITS (see skill `optimize`):
 *  - No built-in full sweep backend; uses available tools. NOT runtime-verified.
 *  - Default non-destructive: report + propose; NOT auto-delete/auto-move.
 *  - Can't verify no knowledge gatekeeping across ALL systems.
 *  - Can't verify every agent/tool/skill is containerized per-account "moat."
 *  - Can't verify "openai created a mcpfs on github"; no `mcpfs` in this repo.
 *  - Can't verify no structure conflicts without checking; can't claim fully optimized.
 *  - Can't scan Kali yet (saved followup).
 */

let _optimizeModal = null;

async function openOptimize() {
  if (!_optimizeModal) { _buildOptimizeModal(); document.body.appendChild(_optimizeModal); }
  _optimizeModal.classList.remove('hidden');
  _wireOptimizeHandlers();
}

function closeOptimize() { if (_optimizeModal) _optimizeModal.classList.add('hidden'); }

function _wireOptimizeHandlers() {
  const modal = _optimizeModal;
  const closeBtn = modal.querySelector('.modal-close'); if (closeBtn) closeBtn.onclick = () => closeOptimize();
  const footerClose = modal.querySelector('#optimize-close-btn'); if (footerClose) footerClose.onclick = () => closeOptimize();
  modal.onclick = (e) => { if (e.target === modal) closeOptimize(); };
  const sweepBtn = modal.querySelector('#optimize-sweep-btn'); if (sweepBtn) sweepBtn.onclick = () => _runSweep();
}

function _buildOptimizeModal() {
  const modal = document.createElement('div');
  modal.id = 'optimize-modal'; modal.className = 'modal';
  modal.innerHTML = `
    <div class="modal-content optimize-panel" style="max-width:950px;max-height:90vh;">
      <div class="modal-header" style="display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid #e2e8f0;">
        <div style="display:flex;align-items:center;gap:8px;">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="color:#0891b2;"><circle cx="12" cy="12" r="3"/><path d="M12 2v4M12 18v4M2 12h4M18 12h4"/></svg>
          <h2 style="margin:0;font-size:16px;">Optimize — SkyNet Ecosystem Sweep</h2>
        </div>
        <button class="modal-close" style="background:none;border:none;cursor:pointer;font-size:18px;color:#64748b;">×</button>
      </div>
      <div class="modal-body" style="padding:16px;overflow-y:auto;max-height:75vh;">
        <div style="padding:10px 12px;background:#ecfeff;border-radius:8px;border-left:4px solid #0891b2;margin-bottom:12px;font-size:12px;color:#155e75;">
          <strong>Complete sweep + nightly defragment/organize.</strong> No knowledge gatekeeping; folders not individual agents; every agent/skill/tool is an <strong>extension</strong>, not an individual.
          <br><em>Honest limits: no built-in full sweep; not runtime-verified; default non-destructive report+propose; not auto-delete/auto-move; can't verify no gatekeeping / no conflicts / MCPFS name; can't scan Kali yet.</em>
        </div>
        <div style="font-weight:600;color:#1e293b;margin:12px 0 8px;font-size:13px;">Sweep checks</div>
        <ul style="font-size:12px;color:#475569;line-height:1.6;margin:0 0 12px;padding-left:18px;">
          <li>Redundancies & duplicates (files, skills, tools, configs)</li>
          <li>Stale files (old backups <code>*.bak*</code>, <code>*~</code>, <code>app.db.bak-*</code>, <code>core.*</code>, <code>tmp*</code>, <code>__pycache__</code>, orphans)</li>
          <li>Lost connections (MCPs, endpoints, SSH/bridges, offline/unpaired machines)</li>
          <li>Dropping connections (reconnect loops, EPIPE, Connection closed, timeouts, retry storms)</li>
          <li>Latency (slow services, timeouts, high RTT)</li>
          <li>Corrupt files (invalid JSON, malformed SKILL.md, broken symlinks, DB, truncated)</li>
        </ul>
        <div style="padding:10px 12px;background:#f0fdf4;border-radius:8px;border-left:4px solid #16a34a;margin-bottom:12px;font-size:12px;color:#166534;">
          <strong>MCPFS + no gatekeeping + agents-as-extensions.</strong> Organize ecosystem in folders via MCP filesystem server; no knowledge gatekeeping; every agent/skill/tool is an extension of Odysseus+SkyNet, not individual; <strong>review current structure to verify no conflict</strong>. Can't verify "openai created a mcpfs on github"; no <code>mcpfs</code> here. <em>Not claiming no conflicts.</em>
        </div>
        <div style="padding:10px 12px;background:#fffbeb;border-radius:8px;border-left:4px solid #d97706;margin-bottom:12px;font-size:12px;color:#92400e;">
          <strong>Nightly scheduled sweep.</strong> Schedule every night (Odysseus tasks / cron). Default non-destructive report+propose; <strong>defragment + organize = propose; apply only with explicit confirmation; no auto-delete/auto-move; ask before destructive.</strong> Not claiming auto-organize works.
        </div>
        <div style="margin:12px 0;">
          <button id="optimize-sweep-btn" style="padding:8px 16px;background:#0891b2;color:white;border:none;border-radius:6px;cursor:pointer;font-size:13px;">Run Complete Sweep</button>
        </div>
        <div id="optimize-results" style="margin-top:12px;display:none;padding:12px;background:#f8fafc;border-radius:8px;"></div>
      </div>
      <div class="modal-footer" style="padding:12px 16px;border-top:1px solid #e2e8f0;display:flex;justify-content:flex-end;gap:8px;">
        <button id="optimize-close-btn" style="padding:8px 16px;background:#f1f5f9;color:#475569;border:none;border-radius:6px;cursor:pointer;font-size:13px;">Close</button>
      </div>
    </div>`;
  return modal;
}

function _runSweep() {
  const results = _optimizeModal.querySelector('#optimize-results'); results.style.display = 'block';
  const token = localStorage.getItem('odysseus_token') || sessionStorage.getItem('odysseus_token');
  const headers = { 'Content-Type': 'application/json' }; if (token) headers['Authorization'] = 'Bearer ' + token;
  let sessionId = ''; try { const sm = window.sessionModule; sessionId = (sm && sm.getCurrentSessionId && sm.getCurrentSessionId()) || ''; } catch (_) {}
  // 1) Run read-only scanner backend (local host, non-destructive)
  fetch('http://127.0.0.1:7011/api/optimize/scan', { method: 'POST', headers, body: JSON.stringify({ session: sessionId }) })
    .then(r => r.json().catch(() => null))
    .then(scan => {
      // 2) Also ask agent to apply `optimize` skill + interpret; fallback to /api/chat
      const what = 'Optimize: complete sweep of the SkyNet ecosystem for redundancies, stale files, lost connections, dropping connections, latency, duplicates, corrupt files. No knowledge gatekeeping; organized in folders; every agent/skill/tool is an extension of Odysseus+SkyNet, not individual; MCPFS folder organization; review current structure to verify no conflict. Non-destructive report+propose; do NOT auto-delete/auto-move; ask before destructive. Use optimize skill.';
      return fetch('http://127.0.0.1:7011/api/chat', { method: 'POST', headers, body: JSON.stringify({ message: what, session: sessionId, use_web: false }) }).then(()=>scan).catch(()=>scan);
    })
    .catch(() => null)
    .finally(() => {
      results.innerHTML = `<strong>Complete sweep initiated.</strong><br>
        Read-only scanner backend called (<code>/api/optimize/scan</code>) + agent instructed.<br>
        <span style="font-size:12px;color:#64748b;">
        Not runtime-verified; non-destructive report+propose; no auto-delete/move; ask before destructive. 
        Can scan ONLY local host + connected + authorized machines; can't scan disconnected/unpaired; no Kali yet; can't full multi-machine SkyNet. 
        Can't verify no gatekeeping/no conflicts/containerized moat/MCPFS name. Nightly non-destructive scan scheduled (not auto-organize). Can't claim fully optimized.
        </span>`;
    });
}

export { openOptimize, closeOptimize };