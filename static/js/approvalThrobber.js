/**
 * approvalThrobber.js
 * 1) Global throbber spinning whenever Odysseus is thinking or pending a decision.
 * 2) Approve/Deny model-change UI hook for LLM change.
 *
 * HONEST: no verified "Odysseus wants to change LLM" event. This module exposes
 * hooks; not claiming it auto-triggers. No model change applied without Approve.
 * Can't share which model it runs on or who made it. Default free.
 */

let _throbberTimer = null;
let _pendingResolve = null;

function _throbberEl() { return document.getElementById('global-throbber'); }

function startGlobalThrobber() {
  document.body.classList.add('ody-thinking');
  const el = _throbberEl(); if (el) el.classList.add('active');
}
function stopGlobalThrobber() {
  document.body.classList.remove('ody-thinking', 'ody-pending');
  const el = _throbberEl(); if (el) el.classList.remove('active');
}
function setPendingDecision(on) {
  document.body.classList.toggle('ody-pending', !!on);
  const el = _throbberEl(); if (el) el.classList.toggle('active', !!on || document.body.classList.contains('ody-thinking'));
  if (on) document.body.classList.add('ody-pending'); else document.body.classList.remove('ody-pending');
}

// Watch existing Odysseus streaming state so throbber spins while thinking/streaming.
function wireAutoThrobber() {
  try {
    const obs = new MutationObserver(() => {
      const streaming = document.querySelector('.agent-thread.streaming');
      const sendBtn = document.querySelector('.send-btn');
      const mode = sendBtn ? (sendBtn.dataset.mode || '') : '';
      const busy = !!streaming || mode === 'streaming' || mode === 'stop' || document.body.classList.contains('ody-pending');
      document.body.classList.toggle('ody-thinking', busy);
      const el = _throbberEl(); if (el) el.classList.toggle('active', busy);
    });
    obs.observe(document.body, { attributes: true, childList: true, subtree: true, attributeFilter: ['class', 'data-mode'] });
  } catch (_) {}
}

/**
 * Approve/Deny model change. Returns a Promise<boolean>.
 * Can't verify trigger; call when model-change proposal exists.
 * Approve applies change ONLY if caller provides apply callback + user Approves.
 */
function requestModelChangeApproval({ message = 'Change model?', detail = '', onApprove = null, onDeny = null } = {}) {
  return new Promise((resolve) => {
    const modal = document.getElementById('model-change-approval');
    const msgEl = document.getElementById('mca-message');
    const detEl = document.getElementById('mca-detail');
    const approveBtn = document.getElementById('mca-approve');
    const denyBtn = document.getElementById('mca-deny');
    if (msgEl) msgEl.textContent = message;
    if (detEl) detEl.textContent = detail || '';
    setPendingDecision(true); startGlobalThrobber();
    if (!modal || !approveBtn || !denyBtn) { resolve(false); return; }
    modal.classList.remove('hidden');
    const cleanup = (result) => {
      modal.classList.add('hidden');
      approveBtn.onclick = null; denyBtn.onclick = null;
      setPendingDecision(false); stopGlobalThrobber();
      try { _pendingResolve = null; } catch (_) {}
      resolve(result);
    };
    approveBtn.onclick = async () => {
      try { if (typeof onApprove === 'function') await onApprove(); } catch (_) {}
      cleanup(true);
    };
    denyBtn.onclick = () => {
      try { if (typeof onDeny === 'function') onDeny(); } catch (_) {}
      cleanup(false);
    };
    // No answer = free / no change. Caller can set timeout; not auto-approving.
  });
}

function initApprovalThrobber() {
  wireAutoThrobber();
}

if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initApprovalThrobber);
else initApprovalThrobber();

export { startGlobalThrobber, stopGlobalThrobber, setPendingDecision, requestModelChangeApproval, initApprovalThrobber };

// expose for non-module use
window.odyThrobber = { startGlobalThrobber, stopGlobalThrobber, setPendingDecision, requestModelChangeApproval };
window.odyRequestModelChangeApproval = requestModelChangeApproval;