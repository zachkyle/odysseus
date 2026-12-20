/**
 * archivist.js — Archivist hub.
 * Document every SkyNet system + per-prototype unique Archivist file;
 * self-contained manual/FAQ/instructions/reference for any AI; chaptered;
 * read/write/amend; scalability ground-up; no knowledge gatekeeping;
 * agents-as-extensions; MCPFS.
 *
 * HONEST LIMITS (see `archivist` skill): can't verify every system documented;
 * can't claim no gatekeeping; can't claim containerized moat; can't claim same
 * AI runs on ESP32; can't claim no loss/hesitation; can't claim auto safe
 * learning/evolving/adapting; can't verify scalability; no secrets printed;
 * can't scan disconnected/unauthorized; amend only with verification + safety.
 */

let _archivistModal = null;

async function openArchivist() {
  if (!_archivistModal) { _buildArchivistModal(); document.body.appendChild(_archivistModal); }
  _archivistModal.classList.remove('hidden');
  _wireArchivistHandlers();
}

function closeArchivist() { if (_archivistModal) _archivistModal.classList.add('hidden'); }

function _wireArchivistHandlers() {
  const modal = _archivistModal;
  const closeBtn = modal.querySelector('.modal-close'); if (closeBtn) closeBtn.onclick = () => closeArchivist();
  const footerClose = modal.querySelector('#archivist-close-btn'); if (footerClose) footerClose.onclick = () => closeArchivist();
  modal.onclick = (e) => { if (e.target === modal) closeArchivist(); };
  const runBtn = modal.querySelector('#archivist-run-btn'); if (runBtn) runBtn.onclick = () => _runArchivist();
}

function _buildArchivistModal() {
  const modal = document.createElement('div');
  modal.id = 'archivist-modal'; modal.className = 'modal';
  modal.innerHTML = `
    <div class="modal-content archivist-panel" style="max-width:950px;max-height:90vh;">
      <div class="modal-header" style="display:flex;align-items:center;justify-content:space-between;padding:12px 16px;border-bottom:1px solid #e2e8f0;">
        <div style="display:flex;align-items:center;gap:8px;">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="color:#7c3aed;"><path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/></svg>
          <h2 style="margin:0;font-size:16px;">Archivist — SkyNet System Docs & Per-Prototype Archivist Files</h2>
        </div>
        <button class="modal-close" style="background:none;border:none;cursor:pointer;font-size:18px;color:#64748b;">×</button>
      </div>
      <div class="modal-body" style="padding:16px;overflow-y:auto;max-height:75vh;">
        <div style="padding:10px 12px;background:#f5f3ff;border-radius:8px;border-left:4px solid #7c3aed;margin-bottom:12px;font-size:12px;color:#5b21b6;">
          <strong>Archivist.</strong> Document how every SkyNet system works + connected; known errors; pending upgrades; behavioral patterns; etc. Produce user manual + FAQ + instructions + reference for <strong>any AI</strong>. Chaptered for efficient filtering. <strong>Separate unique Archivist file per prototype/software/project/workspace/SaaS/App</strong>; self-contained; AI can read/write/amend. <em>No secrets printed.</em>
        </div>
        <div style="padding:10px 12px;background:#ecfeff;border-radius:8px;border-left:4px solid #0891b2;margin-bottom:12px;font-size:12px;color:#155e75;">
          <strong>Scalability goal.</strong> No knowledge gatekeeping; folders; every agent/skill/tool is an extension of Odysseus+SkyNet, not individual; MCPFS. Same AI on ESP32/Raspberry Pi/laptop/desktop/mainframe/servers/cloud. Only limitation = electricity, heat, processing power/hardware. Learns, evolves, adapts; responsibilities expand.
          <br><em>Honest limits: can't verify every system documented; can't claim no gatekeeping; can't verify containerized per-account moat; can't claim same AI runs on ESP32; can't claim no loss/hesitation; can't claim auto safe learning/evolving/adapting; can't verify scalability; can't scan disconnected/unauthorized; can't print secrets; amend only with verification + safety.</em>
        </div>
        <div style="font-weight:600;color:#1e293b;margin:12px 0 8px;font-size:13px;">Chapters (efficient filtering)</div>
        <ol style="font-size:12px;color:#475569;line-height:1.6;margin:0 0 12px;padding-left:18px;">
          <li>Overview & purpose</li><li>Connections & topology</li><li>Build & logic</li><li>Configuration (no secret values)</li><li>Known errors & troubleshooting</li><li>Pending upgrades / roadmap</li><li>Behavioral patterns</li><li>Hardware/software/OS requirements</li><li>Scalability & environment adaptation</li><li>FAQ</li><li>Instructions</li><li>Reference / appendices</li>
        </ol>
        <div style="margin:12px 0;"><button id="archivist-run-btn" style="padding:8px 16px;background:#7c3aed;color:white;border:none;border-radius:6px;cursor:pointer;font-size:13px;">Run Archivist</button></div>
        <div id="archivist-results" style="margin-top:12px;display:none;padding:12px;background:#f8fafc;border-radius:8px;"></div>
      </div>
      <div class="modal-footer" style="padding:12px 16px;border-top:1px solid #e2e8f0;display:flex;justify-content:flex-end;gap:8px;">
        <button id="archivist-close-btn" style="padding:8px 16px;background:#f1f5f9;color:#475569;border:none;border-radius:6px;cursor:pointer;font-size:13px;">Close</button>
      </div>
    </div>`;
  return modal;
}

function _runArchivist() {
  const results = _archivistModal.querySelector('#archivist-results'); results.style.display = 'block';
  const token = localStorage.getItem('odysseus_token') || sessionStorage.getItem('odysseus_token');
  const headers = { 'Content-Type': 'application/json' }; if (token) headers['Authorization'] = 'Bearer ' + token;
  let sessionId = ''; try { const sm = window.sessionModule; sessionId = (sm && sm.getCurrentSessionId && sm.getCurrentSessionId()) || ''; } catch (_) {}
  const what = 'Archivist: document every SkyNet system + connections + known errors + pending upgrades + behavioral patterns; produce chaptered self-contained manual + FAQ + instructions + reference for any AI; separate unique Archivist file per prototype/software/project/workspace/SaaS/App; read/write/amend; no knowledge gatekeeping; folders; agents-as-extensions not individuals; MCPFS; scalability ground-up; same AI ESP32/Pi/laptop/desktop/mainframe/servers/cloud; only limitation electricity/heat/processing/hardware; learns/evolves/adapts (not claim verified); do NOT print secrets; can\'t verify everything; use archivist skill + template.';
  fetch('http://127.0.0.1:7011/api/chat', { method: 'POST', headers, body: JSON.stringify({ message: what, session: sessionId, use_web: false }) }).then(()=>{}).catch(()=>{});
  results.innerHTML = `<strong>Archivist request sent to agent.</strong><br><span style="font-size:12px;color:#64748b;">Not runtime-verified; can't claim everything documented; no secrets printed; self-contained chaptered; per-prototype unique; read/write/amend; can't claim no gatekeeping/moat/scalability/ESP32; can't scan disconnected/unauthorized; template at data/skills/security/archivist/ARCHIVIST-TEMPLATE.md.</span>`;
}

export { openArchivist, closeArchivist };