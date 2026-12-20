// commsPanel.js - the Comms tool in the Odysseus toolbar.
//
// The comms app (messages, files, maps, Drop) runs on the edge node, not on
// Oracle. This panel stores the node address and opens it in a new tab.
//
// No iframe on purpose: core/middleware.py sends
//   X-Frame-Options: DENY
//   Content-Security-Policy: frame-src 'self' ...
// so embedding a foreign origin would be blocked, and weakening that policy
// is not worth it for a convenience view.

const STORE_KEY = 'odysseus-comms-url';

const ICON = '<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/><path d="M8 9a5 5 0 0 1 8 0"/><path d="M10.5 11.5a2 2 0 0 1 3 0"/></svg>';

function savedUrl() {
  return (localStorage.getItem(STORE_KEY) || '').trim();
}

function normalizeUrl(value) {
  let url = String(value || '').trim();
  if (!url) return '';
  if (!/^https?:\/\//i.test(url)) url = 'http://' + url;
  return url;
}

function openInTab(url) {
  // noopener: the comms app must not get a handle on this window.
  window.open(url, '_blank', 'noopener');
}

async function openCommsPanel() {
  const Modals = await import('./modalManager.js');
  if (Modals.isRegistered('comms-modal') && Modals.isMinimized('comms-modal')) {
    Modals.restore('comms-modal');
    return;
  }
  let modal = document.getElementById('comms-modal');
  if (modal) {
    modal.style.display = '';
    modal.classList.remove('hidden');
    return;
  }

  modal = document.createElement('div');
  modal.className = 'modal';
  modal.id = 'comms-modal';
  modal.innerHTML = `
    <div class="modal-content" style="max-width:540px;">
      <div class="modal-header">
        <h4>Comms</h4>
        <button class="modal-close" id="comms-close" type="button">&times;</button>
      </div>
      <div class="modal-body">
        <p style="opacity:.8;margin-top:0;">
          Messages, files and maps from your edge node. The app runs on the node,
          so it keeps working when the internet does.
        </p>
        <label for="comms-url-input" style="font-size:12px;opacity:.7;">Node address</label>
        <input id="comms-url-input" type="url" inputmode="url" spellcheck="false"
               placeholder="http://192.168.44.10:7080"
               style="width:100%;margin:6px 0 12px;padding:8px 10px;border-radius:6px;border:1px solid var(--border,#3a3a3a);background:transparent;color:inherit;">
        <div style="display:flex;align-items:center;gap:10px;flex-wrap:wrap;">
          <button id="comms-open-btn" type="button"
                  style="padding:8px 14px;border-radius:6px;border:1px solid var(--border,#3a3a3a);background:var(--accent,#2a6);color:#fff;cursor:pointer;">
            Open Comms
          </button>
          <span id="comms-url-hint" style="font-size:12px;opacity:.65;"></span>
        </div>
      </div>
    </div>`;
  document.body.appendChild(modal);

  const input = modal.querySelector('#comms-url-input');
  const hint = modal.querySelector('#comms-url-hint');
  input.value = savedUrl();

  const open = () => {
    const url = normalizeUrl(input.value);
    if (!url) {
      hint.textContent = 'Enter the node address first.';
      input.focus();
      return;
    }
    input.value = url;
    localStorage.setItem(STORE_KEY, url);
    hint.textContent = 'Opened ' + url;
    openInTab(url);
  };

  modal.querySelector('#comms-open-btn').addEventListener('click', open);
  input.addEventListener('keydown', (e) => { if (e.key === 'Enter') open(); });
  modal.querySelector('#comms-close').addEventListener('click', () => Modals.close('comms-modal'));

  Modals.register('comms-modal', {
    railBtnId: 'rail-comms',
    sidebarBtnId: 'tool-comms-btn',
    label: 'Comms',
    icon: ICON,
    restoreFn: () => {},
    closeFn: () => { modal.remove(); },
  });
  Modals.injectMinimizeButton(modal, 'comms-modal');

  if (!savedUrl()) input.focus();
}

async function toggleComms() {
  const Modals = await import('./modalManager.js');
  if (!Modals.toggle('comms-modal')) await openCommsPanel();
}

for (const id of ['rail-comms', 'tool-comms-btn']) {
  const btn = document.getElementById(id);
  if (btn) btn.addEventListener('click', toggleComms);
}
