// ============================================
// Sidebar Layout — icon rail, hamburger cycling, mobile backdrop & swipe
// ============================================

import { executeToolAction } from './tool-actions.js';

let _syncRailSideFn = null;

/**
 * Get the current syncRailSide function reference.
 * Needed because it gets patched after initial setup.
 */
export function syncRailSide() {
  if (_syncRailSideFn) _syncRailSideFn();
}

/**
 * Initialize sidebar layout: icon rail, hamburger cycling, mobile backdrop, swipe gestures.
 * @param {Object} Storage - Storage module
 * @param {Object} opts
 * @param {Object} opts.documentModule - Document module (for swapSide)
 * @param {Function} opts._closeCompareIfActive
 * @param {Function} opts._deactivateIncognito
 * @param {Object} opts.presetsModule
 * @param {Object} opts.sessionModule
 * @param {Function} opts.el - Element lookup helper
 * @param {*} opts._defaultChat - Default chat config
 * @param {Function} opts._syncResearchIndicator
 */
export function initSidebarLayout(Storage, opts) {
  const {
    documentModule, _closeCompareIfActive, _deactivateIncognito,
    presetsModule, sessionModule, el, _defaultChat, _syncResearchIndicator
  } = opts;

  // ── Icon rail + sidebar toggle ──
  const iconRail = document.getElementById('icon-rail');
  const hamburgerBtn = document.getElementById('hamburger-btn');
  const SIDEBAR_MODE_KEY = 'odysseus-sidebar-mode';

  function _setSidebarModeClasses(mode) {
    document.documentElement.classList.remove('ody-mobile-startup-sidebar-hidden');
    document.documentElement.classList.toggle('ody-sidebar-mini', mode === 'mini');
    document.documentElement.classList.toggle('ody-sidebar-off', mode === 'off');
  }

  function _saveSidebarMode(mode) {
    try { localStorage.setItem(SIDEBAR_MODE_KEY, mode); } catch (_) {}
    _setSidebarModeClasses(mode);
  }

  function _applyStoredSidebarMode() {
    const sidebar = document.getElementById('sidebar');
    if (!sidebar) return;
    if (window.innerWidth < 768 && document.getElementById('app-loader')) {
      sidebar.classList.add('hidden');
      if (iconRail) {
        iconRail.classList.add('rail-hidden');
        iconRail.classList.remove('mobile-mini');
        iconRail.style.cssText = '';
      }
      _setSidebarModeClasses('off');
      return;
    }
    let mode = 'full';
    try { mode = localStorage.getItem(SIDEBAR_MODE_KEY) || 'full'; } catch (_) {}
    if (mode === 'mini') {
      sidebar.classList.add('hidden');
      if (iconRail) iconRail.classList.remove('rail-hidden');
    } else if (mode === 'off') {
      sidebar.classList.add('hidden');
      if (iconRail) iconRail.classList.add('rail-hidden');
    } else {
      sidebar.classList.remove('hidden');
      if (iconRail) iconRail.classList.remove('rail-hidden');
    }
    _setSidebarModeClasses(mode);
  }

  // Phones in landscape get the desktop layout, but the icon rail is too small to use there
  const _phoneLandscape = window.matchMedia('(pointer: coarse) and (max-height: 500px)');

  function _syncRailSideCore() {
    const sidebar = document.getElementById('sidebar');
    if (!iconRail) return;
    const isRight = sidebar.classList.contains('right-side');
    const sidebarHidden = sidebar.classList.contains('hidden');
    const railHidden = iconRail.classList.contains('rail-hidden') || _phoneLandscape.matches;
    const isMobileMini = iconRail.classList.contains('mobile-mini');
    iconRail.classList.toggle('right-side', isRight);
    // On mobile mini mode, JS already set inline styles — don't touch
    if (isMobileMini) {
      // Just update side positioning
      if (isRight) {
        iconRail.style.left = 'auto';
        iconRail.style.right = '0';
      } else {
        iconRail.style.left = '0';
        iconRail.style.right = 'auto';
      }
    } else {
      iconRail.style.display = (sidebarHidden && !railHidden) ? '' : 'none';
    }
    // Hamburger is always visible — just update body classes for CSS layout adjustments
    if (hamburgerBtn) {
      document.body.classList.toggle('hamburger-right', isRight);
      document.body.classList.toggle('hamburger-left', !isRight);
      document.body.classList.toggle('hamburger-only', sidebarHidden && railHidden);
      document.body.classList.toggle('sidebar-collapsed', sidebarHidden);
      _setSidebarModeClasses(!sidebarHidden ? 'full' : (railHidden ? 'off' : 'mini'));
    }
    // Keep incognito button clear of hamburger
    const incogBtn = document.getElementById('incognito-btn');
    if (incogBtn) {
      if (isRight && sidebarHidden) {
        incogBtn.style.right = '48px';
      } else {
        incogBtn.style.right = '';
      }
    }
  }

  // Set initial reference and expose globally
  _syncRailSideFn = _syncRailSideCore;
  window.syncRailSide = syncRailSide;
  _phoneLandscape.addEventListener('change', () => syncRailSide());

  // Restore sidebar side preference
  if (Storage.get(Storage.KEYS.SIDEBAR_SIDE) === 'right') {
    document.getElementById('sidebar').classList.add('right-side');
  }
  _applyStoredSidebarMode();
  syncRailSide();

  // In-sidebar toggle button — same behavior as hamburger
  const sidebarToggleBtn = document.getElementById('sidebar-toggle-btn');
  if (sidebarToggleBtn) {
    sidebarToggleBtn.addEventListener('click', (e) => {
      if (hamburgerBtn) hamburgerBtn.click();
    });
  }

  // Header-only new-chat aliases. #sidebar-new-chat-btn is wired in app.js
  // because it needs the full default-model/pending-chat flow; wiring it here
  // as well caused duplicate click handling and occasional no-op/race behavior.
  const chatNewBtn = document.getElementById('chat-new-btn');
  [chatNewBtn].forEach(btn => {
    if (btn) btn.addEventListener('click', () => {
      const brandBtn = document.getElementById('sidebar-brand-btn');
      if (brandBtn) brandBtn.click();
    });
  });

  // Hamburger cycles: full sidebar → mini → off → full
  let _userToggledSidebar = false;
  let _wasAutoCollapsed = false;
  let _wasMobileViewport = window.innerWidth < 768;

  function _restoreDesktopSidebarSide() {
    const sidebar = document.getElementById('sidebar');
    if (!sidebar) return;
    const wantRight = Storage.get(Storage.KEYS.SIDEBAR_SIDE) === 'right';
    const changed = sidebar.classList.contains('right-side') !== wantRight;
    sidebar.classList.toggle('right-side', wantRight);
    if (iconRail) {
      iconRail.classList.remove('mobile-mini');
      iconRail.style.cssText = '';
    }
    if (changed && documentModule && documentModule.swapSide) {
      try { documentModule.swapSide(); } catch (_) {}
    }
    syncRailSide();
  }

  // Deliberate "open the sidebar" used by the mobile swipe gesture (wired at
  // module scope). It MUST set _userToggledSidebar so the auto-collapse
  // MutationObserver doesn't immediately re-hide it (the swipe was opening it,
  // then checkSidebarAutoCollapse re-added .hidden because this flag was unset
  // — looked like nothing happened). Mirrors the hamburger's mobile-open path.
  window._odyOpenSidebar = function(side) {
    const sidebar = document.getElementById('sidebar');
    if (!sidebar) return;
    // On mobile, never open the sidebar while Compare is running — the panes
    // own the screen and stray gestures (swipe, dragging a dock chip to the X)
    // were popping it open. Blocking the open helper covers every path.
    const cc = document.getElementById('chat-container');
    if (window.innerWidth < 768 && cc && cc.classList.contains('compare-active')) return;
    _userToggledSidebar = true;
    // Optionally place the sidebar on a specific edge (the swipe gesture passes
    // the direction). Persist it + re-anchor the doc panel.
    if (side === 'left' || side === 'right') {
      const wantRight = side === 'right';
      if (sidebar.classList.contains('right-side') !== wantRight) {
        sidebar.classList.toggle('right-side', wantRight);
        // Swipe-selected sides are temporary on compact/mobile layouts. Do
        // not overwrite the user's desktop sidebar preference.
        if (window.innerWidth >= 768) {
          try { Storage.set(Storage.KEYS.SIDEBAR_SIDE, side); } catch (_) {}
        }
        if (documentModule && documentModule.swapSide) { try { documentModule.swapSide(); } catch (_) {} }
      }
    }
    const backdrop = document.getElementById('sidebar-backdrop');
    if (window.innerWidth < 768 && iconRail) { iconRail.classList.remove('mobile-mini'); iconRail.style.cssText = ''; }
    sidebar.classList.remove('hidden');
    if (backdrop && window.innerWidth < 768) backdrop.classList.add('visible');
    syncRailSide();
  };

  if (hamburgerBtn) {
    hamburgerBtn.addEventListener('click', (e) => {
      e.stopPropagation();
      const sidebar = document.getElementById('sidebar');

      _userToggledSidebar = true;
      const isSidebarVisible = !sidebar.classList.contains('hidden');

      if (window.innerWidth < 768) {
        // Mobile: full sidebar ↔ hidden — simple toggle, no mini rail
        const backdrop = document.getElementById('sidebar-backdrop');
        if (iconRail) { iconRail.classList.remove('mobile-mini'); iconRail.style.cssText = ''; }

        if (isSidebarVisible) {
          // Closing sidebar
          sidebar.classList.add('hidden');
          _saveSidebarMode('off');
          if (backdrop) backdrop.classList.remove('visible');
        } else {
          // Mobile: the hamburger always opens the sidebar from the RIGHT.
          // (Not persisted — keeps the desktop side preference untouched.)
          if (!sidebar.classList.contains('right-side')) {
            sidebar.classList.add('right-side');
            if (documentModule && documentModule.swapSide) { try { documentModule.swapSide(); } catch (_) {} }
          }
          // Opening sidebar — blur keyboard first, then open after layout settles
          if (document.activeElement && document.activeElement !== document.body
              && (document.activeElement.tagName === 'INPUT' || document.activeElement.tagName === 'TEXTAREA')) {
            document.activeElement.blur();
            // Wait for keyboard dismiss to settle, then open
            setTimeout(() => {
              sidebar.classList.remove('hidden');
              _saveSidebarMode('full');
              if (backdrop) backdrop.classList.add('visible');
              syncRailSide();
            }, 250);
          } else {
            sidebar.classList.remove('hidden');
            _saveSidebarMode('full');
            if (backdrop) backdrop.classList.add('visible');
          }
        }
        syncRailSide();
        return;
      }

      // Desktop: full sidebar ↔ mini (icon rail) — simple toggle
      if (isSidebarVisible) {
        sidebar.classList.add('hidden');
        if (iconRail) iconRail.classList.remove('rail-hidden');
        _saveSidebarMode('mini');
      } else {
        _wasAutoCollapsed = false;
        iconRail.classList.remove('rail-hidden');
        sidebar.classList.remove('hidden');
        _saveSidebarMode('full');
      }
      syncRailSide();
    });
  }

  // Icon rail section clicks — open sidebar and scroll to section
  if (iconRail) {
    iconRail.addEventListener('click', (e) => {
      const btn = e.target.closest('.icon-rail-btn');
      if (!btn || btn.id === 'rail-new-session' || btn.id === 'rail-delete-session' || btn.id === 'rail-search-btn' || btn.id === 'rail-settings' || btn.id === 'rail-admin') return;
      const sectionId = btn.dataset.section;
      if (!sectionId) return;
      const sidebar = document.getElementById('sidebar');
      sidebar.classList.remove('hidden');
      syncRailSide();
      const section = document.getElementById(sectionId);
      if (section) {
        section.scrollIntoView({ behavior: 'smooth', block: 'start' });
        section.classList.remove('collapsed');
      }
      // C-Suite: auto-generate analysis for most recent chat request
      if (btn.id === 'rail-c-suite') {
        // Prevent double-clicks while processing
        if (btn.dataset.processing === '1') return;
        btn.dataset.processing = '1';
        btn.classList.add('processing');
        btn.title = 'C-Suite (processing...)';
        const statusEl = document.getElementById('c-suite-status');
        if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }

        // Try to get the most recent user message from chat history
        let lastUserMessage = '';
        try {
          const sessionModule = window.sessionModule;
          if (sessionModule && sessionModule.getSessions) {
            const sessions = sessionModule.getSessions();
            if (sessions && sessions.length > 0) {
              const currentSession = sessions[sessions.length - 1];
              if (currentSession && currentSession.messages) {
                const userMessages = currentSession.messages.filter(m => m.role === 'user');
                if (userMessages && userMessages.length > 0) {
                  lastUserMessage = userMessages[userMessages.length - 1].content || '';
                }
              }
            }
          }
        } catch (_) {}

        // Fallback: try to get from DOM
        if (!lastUserMessage) {
          try {
            const userMsgs = document.querySelectorAll('.chat-message.user .content, .message.user .content, .user-message .message-content');
            if (userMsgs.length > 0) {
              lastUserMessage = userMsgs[userMsgs.length - 1].textContent || '';
            }
          } catch (_) {}
        }

        const msgInput = document.getElementById('message');
        if (msgInput) {
          const query = lastUserMessage
            ? 'C-Suite analyze ' + lastUserMessage.substring(0, 200).replace(/\s+/g, ' ').trim()
            : 'C-Suite analyze the most recent conversation and provide a consolidated multi-agent report';
          msgInput.value = query;
          msgInput.focus();
          msgInput.dispatchEvent(new Event('input', { bubbles: true }));

          // Auto-submit the message
          const sendBtn = document.querySelector('.send-btn') || document.getElementById('send-btn');
          if (sendBtn && !sendBtn.disabled) {
            setTimeout(() => {
              sendBtn.click();
            }, 100);
          } else {
            // Fallback: dispatch Enter key
            setTimeout(() => {
              const enterEvent = new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true });
              msgInput.dispatchEvent(enterEvent);
            }, 100);
          }
        }

        // Reset button state when chat streaming finishes (or after timeout)
        const resetCSuite = () => {
          btn.dataset.processing = '0';
          btn.classList.remove('processing');
          btn.title = 'C-Suite';
          const statusEl2 = document.getElementById('c-suite-status');
          if (statusEl2) { statusEl2.style.display = 'none'; statusEl2.textContent = 'Processing…'; }
        };
        let checks = 0;
        const maxChecks = 120; // ~60s
        const poll = setInterval(() => {
          checks++;
          const sendBtn = document.querySelector('.send-btn');
          const mode = sendBtn ? (sendBtn.dataset.mode || '') : '';
          const isStreaming = mode === 'streaming' || mode === 'stop';
          // Wait until we see streaming start, then wait for it to end
          if (checks > 10 && !isStreaming) { clearInterval(poll); resetCSuite(); return; }
          if (checks >= maxChecks) { clearInterval(poll); resetCSuite(); }
        }, 500);
      }
    });
  }

  // DISABLED: All legacy tool handlers (Hedge-Fund through Archivist) replaced by tool-actions.js system
  if (false) {
  // ── Hedge-Fund Analysis (Bloomberg/Morningstar style) ──
  const toolHedgeFund = document.getElementById('tool-hedge-fund-btn');
  if (toolHedgeFund && !toolHedgeFund._wired) {
    toolHedgeFund._wired = true;
    toolHedgeFund.addEventListener('click', (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (toolHedgeFund.dataset.processing === '1') return;

      // ── Clarifying questions before any calculation ──
      const answer = prompt(
        'Hedge-Fund Analysis\n\n' +
        'What would you like me to analyze?\n\n' +
        '• Ticker symbol (e.g., AAPL, TSLA, NVDA)\n' +
        '• Company name (e.g., Apple, Tesla)\n' +
        '• Industry/sector (e.g., semiconductor, biotech, banking)\n' +
        '• Investment fund (e.g., ARKK, Vanguard 500)\n\n' +
        'Leave blank to cancel.'
      );

      if (!answer || answer.trim() === '') {
        // User cancelled or left blank — no processing, no calculation
        return;
      }

      const target = answer.trim();

      toolHedgeFund.dataset.processing = '1';
      toolHedgeFund.classList.add('processing');
      const statusEl = document.getElementById('tool-hedge-fund-btn-status');
      if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }

      const msgInput = document.getElementById('message');
      if (msgInput) {
        const query = 'Hedge-Fund analyze ' + target + ' - provide Bloomberg Terminal style financial analysis using standard financial models: WACC (Weighted Average Cost of Capital), FCF (Free Cash Flow), DCF (Discounted Cash Flow) valuation, comparable company analysis, and precedent transactions. Include: company/fund overview, financial health metrics (P/E, debt/equity, ROE, profit margins, cash flow, EV/EBITDA), WACC calculation, FCF projection, DCF intrinsic value estimate, peer comparison against sector, investment thesis, risk factors, and stock price trend prediction (upward/downward) with confidence score. Also analyze the company\'s latest 10-K SEC filing (risk factors, MD&A, segment reporting, contingent liabilities, auditor comments) and trending stock price (technical indicators, moving averages, RSI, volume trends, momentum). Build a predictive model combining fundamental DCF valuation with technical trend signals to forecast stock price direction (upward/downward/neutral) over 3-12 months with confidence intervals. Explain all results in simple terms and walk through your analysis step by step, showing how each financial model, 10-K finding, and technical indicator was applied.';
        msgInput.value = query;
        msgInput.focus();
        msgInput.dispatchEvent(new Event('input', { bubbles: true }));
        const sendBtn = document.querySelector('.send-btn') || document.getElementById('send-btn');
        if (sendBtn && !sendBtn.disabled) {
          setTimeout(() => sendBtn.click(), 100);
        } else {
          setTimeout(() => {
            const enterEvent = new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true });
            msgInput.dispatchEvent(enterEvent);
          }, 100);
        }
      }

      const resetHedgeFund = () => {
        toolHedgeFund.dataset.processing = '0';
        toolHedgeFund.classList.remove('processing');
        if (statusEl) { statusEl.style.display = 'none'; statusEl.textContent = 'Processing…'; }
      };
      let hfChecks = 0;
      const hfMaxChecks = 120;
      const hfPoll = setInterval(() => {
        hfChecks++;
        const sendBtn = document.querySelector('.send-btn');
        const mode = sendBtn ? (sendBtn.dataset.mode || '') : '';
        const isStreaming = mode === 'streaming' || mode === 'stop';
        if (hfChecks > 10 && !isStreaming) { clearInterval(hfPoll); resetHedgeFund(); return; }
        if (hfChecks >= hfMaxChecks) { clearInterval(hfPoll); resetHedgeFund(); }
      }, 500);
    });
  }
  } // end if(false) Hedge-Fund

  // ── Daily Hedge-Fund Report ──
  // DISABLED: Replaced by tool-actions.js system
  if (false) {
  const toolDailyReport = document.getElementById('tool-daily-report-btn');
  if (toolDailyReport && !toolDailyReport._wired) {
    toolDailyReport._wired = true;
    toolDailyReport.addEventListener('click', (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (toolDailyReport.dataset.processing === '1') return;
      toolDailyReport.dataset.processing = '1';
      toolDailyReport.classList.add('processing');
      const statusEl = document.getElementById('tool-daily-report-btn-status');
      if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }

      const msgInput = document.getElementById('message');
      if (msgInput) {
        const query = 'Hedge-Fund daily report - show the latest daily analysis report including predictions, actual results, error tracking, model weight adjustments, and tomorrow\'s agentic stock picks. Use the hedge-fund-daily skill to review S&P500, NASDAQ, and Russell companies.';
        msgInput.value = query;
        msgInput.focus();
        msgInput.dispatchEvent(new Event('input', { bubbles: true }));
        const sendBtn = document.querySelector('.send-btn') || document.getElementById('send-btn');
        if (sendBtn && !sendBtn.disabled) {
          setTimeout(() => sendBtn.click(), 100);
        } else {
          setTimeout(() => {
            const enterEvent = new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true });
            msgInput.dispatchEvent(enterEvent);
          }, 100);
        }
      }

      const resetDailyReport = () => {
        toolDailyReport.dataset.processing = '0';
        toolDailyReport.classList.remove('processing');
        if (statusEl) { statusEl.style.display = 'none'; statusEl.textContent = 'Processing…'; }
      };
      let drChecks = 0;
      const drMaxChecks = 120;
      const drPoll = setInterval(() => {
        drChecks++;
        const sendBtn = document.querySelector('.send-btn');
        const mode = sendBtn ? (sendBtn.dataset.mode || '') : '';
        const isStreaming = mode === 'streaming' || mode === 'stop';
        if (drChecks > 10 && !isStreaming) { clearInterval(drPoll); resetDailyReport(); return; }
        if (drChecks >= drMaxChecks) { clearInterval(drPoll); resetDailyReport(); }
      }, 500);
    });
  }

  // ── Markets Tile ──
  const toolMarkets = document.getElementById('tool-markets-btn');
  if (toolMarkets && !toolMarkets._wired) {
    toolMarkets._wired = true;
    toolMarkets.addEventListener('click', async (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (toolMarkets.dataset.processing === '1') return;
      toolMarkets.dataset.processing = '1';
      toolMarkets.classList.add('processing');
      const statusEl = document.getElementById('tool-markets-btn-status');
      if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }

      // Open Markets panel directly
      try {
        const mod = await import('./markets.js?v=65581cda17');
        if (mod.openMarkets) mod.openMarkets();
      } catch (err) {
        console.error('Markets open failed:', err);
      } finally {
        setTimeout(() => {
          toolMarkets.dataset.processing = '0';
          toolMarkets.classList.remove('processing');
          if (statusEl) { statusEl.style.display = 'none'; statusEl.textContent = 'Processing…'; }
        }, 1000);
      }
    });
  }

  // ── Crypto Top 10 ──
  const toolCrypto = document.getElementById('tool-crypto-btn');
  if (toolCrypto && !toolCrypto._wired) {
    toolCrypto._wired = true;
    toolCrypto.addEventListener('click', async (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (toolCrypto.dataset.processing === '1') return;
      toolCrypto.dataset.processing = '1';
      toolCrypto.classList.add('processing');
      const statusEl = document.getElementById('tool-crypto-btn-status');
      if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }

      // Open Crypto panel directly
      try {
        const mod = await import('./crypto.js?v=4d99e108a8');
        if (mod.openCrypto) mod.openCrypto();
      } catch (err) {
        console.error('Crypto open failed:', err);
      } finally {
        setTimeout(() => {
          toolCrypto.dataset.processing = '0';
          toolCrypto.classList.remove('processing');
          if (statusEl) { statusEl.style.display = 'none'; statusEl.textContent = 'Processing…'; }
        }, 1000);
      }
    });
  }

  // ── Palpatine OSINT & Cyber Security ──
  const toolPalpatine = document.getElementById('tool-palpatine-btn');
  if (toolPalpatine && !toolPalpatine._wired) {
    toolPalpatine._wired = true;
    toolPalpatine.addEventListener('click', async (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (toolPalpatine.dataset.processing === '1') return;
      toolPalpatine.dataset.processing = '1';
      toolPalpatine.classList.add('processing');
      const statusEl = document.getElementById('tool-palpatine-btn-status');
      if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }

      // Extract personal information from chat context
      let chatContext = '';
      let previouslySent = '';
      const msgInput = document.getElementById('message');
      const typedInChatBox = msgInput && msgInput.value.trim() ? msgInput.value.trim() : '';
      try {
        // Prioritize whatever is currently typed in the chat box
        if (typedInChatBox) {
          chatContext = typedInChatBox;
        }
        // No message in chat box to send → default to the previously sent message
        if (!chatContext) {
          try {
            const { getLastUserMessageFromChatHistory } = await import('./composerArrowUpRecall.js');
            const last = getLastUserMessageFromChatHistory();
            if (last) { previouslySent = last; chatContext = last; }
          } catch (_) {}
        }
        // Fallback: real Odysseus chat structure (#chat-history .msg-user .body, data-raw)
        if (!chatContext) {
          const chatBox = document.getElementById('chat-history');
          const users = chatBox ? chatBox.querySelectorAll('.msg-user') : document.querySelectorAll('.msg-user');
          if (users.length > 0) {
            const msg = users[users.length - 1];
            const bodyEl = msg.querySelector('.body');
            const raw = (msg.dataset && msg.dataset.raw) || (bodyEl ? bodyEl.textContent : '') || '';
            if (raw) { previouslySent = raw; chatContext = raw; }
          }
        }
      } catch (_) {}

      // SEND the chat-box message AND start OSINT
      if (typedInChatBox) {
        const sendBtn = document.querySelector('.send-btn') || document.getElementById('send-btn');
        if (sendBtn && !sendBtn.disabled) {
          setTimeout(() => sendBtn.click(), 0);
        } else if (msgInput) {
          setTimeout(() => {
            const enterEvent = new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true });
            msgInput.dispatchEvent(enterEvent);
          }, 0);
        }
      }

      try {
        const mod = await import('./palpatine.js?v=5af2b9ff5a');
        if (mod.openPalpatine) mod.openPalpatine(chatContext);
      } catch (err) {
        console.error('Palpatine open failed:', err);
      } finally {
        setTimeout(() => {
          toolPalpatine.dataset.processing = '0';
          toolPalpatine.classList.remove('processing');
          if (statusEl) { statusEl.style.display = 'none'; statusEl.textContent = 'Processing…'; }
        }, 1000);
      }
    });
  }

  // ── Librarian — credible public-database sources only ──
  const toolLibrarian = document.getElementById('tool-librarian-btn');
  if (toolLibrarian && !toolLibrarian._wired) {
    toolLibrarian._wired = true;
    toolLibrarian.addEventListener('click', async (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (toolLibrarian.dataset.processing === '1') return;
      toolLibrarian.dataset.processing = '1';
      toolLibrarian.classList.add('processing');
      const statusEl = document.getElementById('tool-librarian-btn-status');
      if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }

      // Extract chat term; no message in chat box to send → default to previously sent message
      let chatContext = '';
      const msgInput = document.getElementById('message');
      const typed = msgInput && msgInput.value.trim() ? msgInput.value.trim() : '';
      if (typed) chatContext = typed;
      if (!chatContext) {
        try {
          const { getLastUserMessageFromChatHistory } = await import('./composerArrowUpRecall.js');
          const last = getLastUserMessageFromChatHistory();
          if (last) chatContext = last; // previously sent message
        } catch (_) {}
      }

      // SEND the chat-box message in chat AND start credible-source search
      if (typed) {
        const sendBtn = document.querySelector('.send-btn') || document.getElementById('send-btn');
        if (sendBtn && !sendBtn.disabled) {
          setTimeout(() => sendBtn.click(), 0);
        } else if (msgInput) {
          setTimeout(() => {
            const enterEvent = new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true });
            msgInput.dispatchEvent(enterEvent);
          }, 0);
        }
      }

      try {
        const mod = await import('./librarian.js?v=c4adb43b09');
        if (mod.openLibrarian) mod.openLibrarian(chatContext);
      } catch (err) {
        console.error('Librarian open failed:', err);
      } finally {
        setTimeout(() => {
          toolLibrarian.dataset.processing = '0';
          toolLibrarian.classList.remove('processing');
          if (statusEl) { statusEl.style.display = 'none'; statusEl.textContent = 'Processing…'; }
        }, 1000);
      }
    });
  }

  // ── Marketing hub ──
  const toolMarketing = document.getElementById('tool-marketing-btn');
  if (toolMarketing && !toolMarketing._wired) {
    toolMarketing._wired = true;
    toolMarketing.addEventListener('click', async (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (toolMarketing.dataset.processing === '1') return;
      toolMarketing.dataset.processing = '1';
      toolMarketing.classList.add('processing');
      const statusEl = document.getElementById('tool-marketing-btn-status');
      if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }
      try {
        const mod = await import('./marketing.js?v=ee9416e23e');
        if (mod.openMarketing) mod.openMarketing();
      } catch (err) { console.error('Marketing open failed:', err); }
      finally { setTimeout(() => { toolMarketing.dataset.processing = '0'; toolMarketing.classList.remove('processing'); if (statusEl) { statusEl.style.display = 'none'; statusEl.textContent = 'Processing…'; } }, 1000); }
    });
  }

  // ── Cyber Security ──
  const toolCyber = document.getElementById('tool-cybersecurity-btn');
  if (toolCyber && !toolCyber._wired) {
    toolCyber._wired = true;
    toolCyber.addEventListener('click', async (e) => {
      e.preventDefault(); e.stopPropagation();
      if (toolCyber.dataset.processing === '1') return;
      toolCyber.dataset.processing = '1'; toolCyber.classList.add('processing');
      const statusEl = document.getElementById('tool-cybersecurity-btn-status');
      if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }
      try { const mod = await import('./cyberSecurity.js?v=53c8911af2'); if (mod.openCyberSecurity) mod.openCyberSecurity(); }
      catch (err) { console.error('Cyber Security open failed:', err); }
      finally { setTimeout(() => { toolCyber.dataset.processing = '0'; toolCyber.classList.remove('processing'); if (statusEl) { statusEl.style.display = 'none'; statusEl.textContent = 'Processing…'; } }, 1000); }
    });
  }

  // ── Security Audit ──
  const toolAudit = document.getElementById('tool-security-audit-btn');
  if (toolAudit && !toolAudit._wired) {
    toolAudit._wired = true;
    toolAudit.addEventListener('click', async (e) => {
      e.preventDefault(); e.stopPropagation();
      if (toolAudit.dataset.processing === '1') return;
      toolAudit.dataset.processing = '1'; toolAudit.classList.add('processing');
      const statusEl = document.getElementById('tool-security-audit-btn-status');
      if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }
      try { const mod = await import('./securityAudit.js?v=fa7b29c288'); if (mod.openSecurityAudit) mod.openSecurityAudit(); }
      catch (err) { console.error('Security Audit open failed:', err); }
      finally { setTimeout(() => { toolAudit.dataset.processing = '0'; toolAudit.classList.remove('processing'); if (statusEl) { statusEl.style.display = 'none'; statusEl.textContent = 'Processing…'; } }, 1000); }
    });
  }

  // ── Optimize ──
  const toolOptimize = document.getElementById('tool-optimize-btn');
  if (toolOptimize && !toolOptimize._wired) {
    toolOptimize._wired = true;
    toolOptimize.addEventListener('click', async (e) => {
      e.preventDefault(); e.stopPropagation();
      if (toolOptimize.dataset.processing === '1') return;
      toolOptimize.dataset.processing = '1'; toolOptimize.classList.add('processing');
      const statusEl = document.getElementById('tool-optimize-btn-status');
      if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }
      try { const mod = await import('./optimize.js?v=9551a70850'); if (mod.openOptimize) mod.openOptimize(); }
      catch (err) { console.error('Optimize open failed:', err); }
      finally { setTimeout(() => { toolOptimize.dataset.processing = '0'; toolOptimize.classList.remove('processing'); if (statusEl) { statusEl.style.display = 'none'; statusEl.textContent = 'Processing…'; } }, 1000); }
    });
  }

  // ── Archivist ──
  const toolArchivist = document.getElementById('tool-archivist-btn');
  if (toolArchivist && !toolArchivist._wired) {
    toolArchivist._wired = true;
    toolArchivist.addEventListener('click', async (e) => {
      e.preventDefault(); e.stopPropagation();
      if (toolArchivist.dataset.processing === '1') return;
      toolArchivist.dataset.processing = '1'; toolArchivist.classList.add('processing');
      const statusEl = document.getElementById('tool-archivist-btn-status');
      if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }
      try { const mod = await import('./archivist.js?v=f2f41ad2ef'); if (mod.openArchivist) mod.openArchivist(); }
      catch (err) { console.error('Archivist open failed:', err); }
      finally { setTimeout(() => { toolArchivist.dataset.processing = '0'; toolArchivist.classList.remove('processing'); if (statusEl) { statusEl.style.display = 'none'; statusEl.textContent = 'Processing…'; } }, 1000); }
    });
  }
  } // end if(false) legacy tool handlers

  // Approval + global throbber
  try { import('./approvalThrobber.js?v=6c53d77447'); } catch (_) {}

  // Refresh Odysseus completely
  

// ── Tool processing state system ──
function setToolProcessing(btnId, isProcessing) {
  const btn = document.getElementById(btnId);
  if (!btn) return;
  const statusEl = document.getElementById(btnId + '-status');
  if (isProcessing) {
    btn.dataset.processingTool = '1';
    btn.classList.add('processing-tool');
    if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }
  } else {
    btn.dataset.processingTool = '0';
    btn.classList.remove('processing-tool');
    if (statusEl) { statusEl.style.display = 'none'; statusEl.textContent = 'Processing…'; }
  }
}

// Clear all tool processing states
function clearAllToolProcessing() {
  document.querySelectorAll('.list-item.processing-tool').forEach(btn => {
    setToolProcessing(btn.id, false);
  });
}

if (document.getElementById('tool-refresh-btn')) {
    document.getElementById('tool-refresh-btn').addEventListener('click', (e) => {
      e.stopPropagation();
      window.location.reload();
    });
  }

  // ── Workspace dropdown (Tools sidebar) ──
  // Row stays labelled "/workspace"; the menu switches the agent workspace
  // between the internal tools tree and the external projects tree.
  const toolWorkspace = document.getElementById('tool-workspace-btn');
  if (toolWorkspace && !toolWorkspace._wired) {
    toolWorkspace._wired = true;
    const wsMenu = document.getElementById('workspace-dropdown-menu');
    const wsItems = Array.from(toolWorkspace.querySelectorAll('.workspace-dropdown-item'));

    // Portal the menu to <body>. Inside the sidebar it would be clipped by
    // .sidebar-inner's scroll box and by .sidebar's backdrop-filter (which
    // makes position:fixed relative to the sidebar, not the viewport).
    if (wsMenu && wsMenu.parentElement !== document.body) {
      document.body.appendChild(wsMenu);
    }

    // Global popup dismissal (app.js closeAllPopups) removes `.open` from the
    // menu directly; keep the row's arrow/state in step with it.
    if (wsMenu && typeof MutationObserver !== 'undefined') {
      new MutationObserver(() => {
        const on = wsMenu.classList.contains('open');
        if (on !== toolWorkspace.classList.contains('open')) {
          toolWorkspace.classList.toggle('open', on);
        }
      }).observe(wsMenu, { attributes: true, attributeFilter: ['class'] });
    }

    const setWsMenuOpen = (open) => {
      toolWorkspace.classList.toggle('open', !!open);
      if (wsMenu) {
        wsMenu.classList.toggle('open', !!open);
        wsMenu.setAttribute('aria-hidden', open ? 'false' : 'true');
      }
    };

    // Position the fixed menu next to the row; flip above it when the
    // viewport has no room below (the row sits near the sidebar bottom).
    const placeWsMenu = () => {
      if (!wsMenu) return;
      const r = toolWorkspace.getBoundingClientRect();
      const h = wsMenu.offsetHeight || 0;
      const w = wsMenu.offsetWidth || 0;
      const openUp = (window.innerHeight - r.bottom) < (h + 12);
      wsMenu.style.left = Math.max(8, Math.min(r.left, window.innerWidth - w - 8)) + 'px';
      wsMenu.style.top = (openUp ? (r.top - h - 4) : (r.bottom + 4)) + 'px';
    };

    const syncWsMenuActive = (currentPath) => {
      const cur = String(currentPath || '').replace(/[\\/]+$/, '');
      wsItems.forEach((item) => {
        const p = String(item.dataset.path || '').replace(/[\\/]+$/, '');
        item.classList.toggle('active', !!cur && p === cur);
      });
    };

    // Row click toggles the menu; it must not act like a nav row.
    toolWorkspace.addEventListener('click', (e) => {
      if (e.target.closest('.workspace-dropdown-item')) return;
      e.preventDefault();
      e.stopPropagation();
      const willOpen = !toolWorkspace.classList.contains('open');
      setWsMenuOpen(willOpen);
      if (!willOpen) return;
      placeWsMenu();
      import('./workspace.js').then((mod) => {
        try { syncWsMenuActive(mod.getWorkspace ? mod.getWorkspace() : ''); } catch (_) {}
      }).catch(() => {});
    });

    wsItems.forEach((item) => {
      item.addEventListener('click', async (e) => {
        e.preventDefault();
        e.stopPropagation();
        const path = item.dataset.path;
        if (!path) return;
        try {
          const mod = await import('./workspace.js');
          // Validate server-side so the pill never shows a folder the
          // backend will refuse to bind.
          const res = mod.vetAndSetWorkspace ? await mod.vetAndSetWorkspace(path) : { ok: false };
          if (res && res.ok) {
            syncWsMenuActive(res.path || path);
            if (window.uiModule && window.uiModule.showToast) {
              window.uiModule.showToast('Workspace: ' + (res.path || path));
            }
          } else if (window.uiModule && window.uiModule.showError) {
            window.uiModule.showError('Cannot use workspace: ' + path);
          } else {
            console.error('Workspace switch rejected:', path);
          }
        } catch (err) {
          console.error('Workspace switch failed:', err);
        } finally {
          setWsMenuOpen(false);
        }
      });
    });

    // Close on outside click or Escape.
    document.addEventListener('click', (e) => {
      if (!toolWorkspace.classList.contains('open')) return;
      if (!e.target.closest('#tool-workspace-btn')) setWsMenuOpen(false);
    });
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && toolWorkspace.classList.contains('open')) setWsMenuOpen(false);
    });
    window.addEventListener('resize', () => {
      if (toolWorkspace.classList.contains('open')) placeWsMenu();
    });
  }

  // ── Tool processing handlers for all Tools menu buttons ──
  const toolButtonIds = [
    'tool-jarvis-btn', 'tool-crypto-btn', 'tool-phone-btn', 'tool-myyt-btn', 'tool-rtlsdr-btn',
    'tool-calendar-btn', 'tool-compare-btn', 'tool-cookbook-btn',
    'tool-research-btn', 'tool-gallery-btn', 'tool-library-btn',
    'tool-memory-btn', 'tool-notes-btn', 'tool-skills-btn', 'tool-tasks-btn',
    'tool-theme-btn'
  ];

  toolButtonIds.forEach(btnId => {
    const btn = document.getElementById(btnId);
    if (btn && !btn._toolProcessingWired) {
      btn._toolProcessingWired = true;
      btn.addEventListener('click', (e) => {
        setToolProcessing(btnId, true);
        // Clear processing after 5 seconds as safety net
        setTimeout(() => setToolProcessing(btnId, false), 5000);
      });
    }
  });

  // C-Suite in sidebar tools list - DISABLED: Replaced by tool-actions.js system
  if (false) {
  const toolCSuite = document.getElementById('tool-c-suite');
  if (toolCSuite && !toolCSuite._wired) {
    toolCSuite._wired = true;
    toolCSuite.addEventListener('click', (e) => {
      e.preventDefault();
      e.stopPropagation();
      if (toolCSuite.dataset.processing === '1') return;
      toolCSuite.dataset.processing = '1';
      toolCSuite.classList.add('processing');
      const statusEl = document.getElementById('c-suite-status');
      if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }

      let lastUserMessage = '';
      try {
        const userMsgs = document.querySelectorAll('.chat-message.user .content, .message.user .content, .user-message .message-content');
        if (userMsgs.length > 0) {
          lastUserMessage = userMsgs[userMsgs.length - 1].textContent || '';
        }
      } catch (_) {}

      const msgInput = document.getElementById('message');
      if (msgInput) {
        const query = lastUserMessage
          ? 'C-Suite analyze ' + lastUserMessage.substring(0, 200).replace(/\s+/g, ' ').trim()
          : 'C-Suite analyze the most recent conversation and provide a consolidated multi-agent report';
        msgInput.value = query;
        msgInput.focus();
        msgInput.dispatchEvent(new Event('input', { bubbles: true }));
        const sendBtn = document.querySelector('.send-btn') || document.getElementById('send-btn');
        if (sendBtn && !sendBtn.disabled) {
          setTimeout(() => sendBtn.click(), 100);
        } else {
          setTimeout(() => {
            const enterEvent = new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true });
            msgInput.dispatchEvent(enterEvent);
          }, 100);
        }
      }

      const resetCSuite = () => {
        toolCSuite.dataset.processing = '0';
        toolCSuite.classList.remove('processing');
        if (statusEl) { statusEl.style.display = 'none'; statusEl.textContent = 'Processing…'; }
      };
      let checks = 0;
      const maxChecks = 120;
      const poll = setInterval(() => {
        checks++;
        const sendBtn = document.querySelector('.send-btn');
        const mode = sendBtn ? (sendBtn.dataset.mode || '') : '';
        const isStreaming = mode === 'streaming' || mode === 'stop';
        if (checks > 10 && !isStreaming) { clearInterval(poll); resetCSuite(); return; }
        if (checks >= maxChecks) { clearInterval(poll); resetCSuite(); }
      }, 500);
    });
  }
  } // end if(false) C-Suite

  // Auto-collapse sidebar when window gets small or chat area is squeezed
  const AUTO_COLLAPSE_WIDTH = 700;
  const MIN_CHAT_WIDTH = 380; // collapse sidebar if chat gets narrower than this

  function checkSidebarAutoCollapse() {
    if (_userToggledSidebar) return;
    // Mobile uses a fixed overlay drawer.  Keyboard and orientation changes
    // emit resize events there, but should not run the desktop width-based
    // auto-collapse logic against an intentionally opened drawer.
    if (window.innerWidth < 768) return;
    const sidebar = document.getElementById('sidebar');
    if (!sidebar) return;
    const isHidden = sidebar.classList.contains('hidden');

    // Check if chat area is too narrow (e.g. sidebar + doc panel both open).
    // BUT — if a tile-snapped modal exists, IT is what's making chat narrow,
    // and that's the user's explicit choice. Don't auto-collapse the sidebar
    // in response, or we get a reactive loop: snap → narrow chat → hide
    // sidebar → safe-rect changes → reclamp modal → new chat width → ...
    const chatContainer = document.querySelector('.chat-container');
    const hasTileSnapped = document.querySelector('.modal-content[data-_tile-zone], .research-pane[data-_tile-zone]');
    const chatTooNarrow = chatContainer && chatContainer.offsetWidth < MIN_CHAT_WIDTH && !isHidden && !hasTileSnapped;

    if ((window.innerWidth < AUTO_COLLAPSE_WIDTH || chatTooNarrow) && !isHidden) {
      sidebar.classList.add('hidden');
      _wasAutoCollapsed = true;
      syncRailSide();
    } else if (window.innerWidth >= AUTO_COLLAPSE_WIDTH && isHidden && _wasAutoCollapsed) {
      // Only restore if chat won't be too narrow
      sidebar.classList.remove('hidden');
      void document.body.offsetWidth; // reflow
      if (chatContainer && chatContainer.offsetWidth < MIN_CHAT_WIDTH) {
        sidebar.classList.add('hidden');
      } else {
        _wasAutoCollapsed = false;
      }
      syncRailSide();
    }
  }

  window.addEventListener('resize', () => {
    const isMobileViewport = window.innerWidth < 768;
    if (_wasMobileViewport && !isMobileViewport) _restoreDesktopSidebarSide();
    _wasMobileViewport = isMobileViewport;
    if (!isMobileViewport) _userToggledSidebar = false; // allow auto-collapse on desktop resize
    requestAnimationFrame(checkSidebarAutoCollapse);
  });
  // Re-check when the document split is opened or closed. Do not react to
  // every body class mutation: floating tools (notably Research) add their
  // own view class, and re-evaluating a narrow document split there caused a
  // hide → restore → hide loop in the sidebar.
  let _lastDocView = document.body.classList.contains('doc-view');
  new MutationObserver(() => {
    const docView = document.body.classList.contains('doc-view');
    if (docView === _lastDocView) return;
    _lastDocView = docView;
    requestAnimationFrame(checkSidebarAutoCollapse);
  }).observe(document.body, { attributes: true, attributeFilter: ['class'] });

  // Auto-collapse on initial load if window is small
  if (window.innerWidth < AUTO_COLLAPSE_WIDTH) {
    const sidebar = document.getElementById('sidebar');
    if (sidebar && !sidebar.classList.contains('hidden')) {
      sidebar.classList.add('hidden');
      _wasAutoCollapsed = true;
      syncRailSide();
    }
  }

  // ── Mobile sidebar backdrop + swipe-to-close ──
  // Backdrop overlay: tapping it closes the sidebar
  const mobileBackdrop = document.createElement('div');
  mobileBackdrop.id = 'sidebar-backdrop';
  document.body.appendChild(mobileBackdrop);

  function updateMobileBackdrop() {
    if (window.innerWidth >= 768) { mobileBackdrop.classList.remove('visible'); return; }
    const sb = document.getElementById('sidebar');
    const rail = document.getElementById('icon-rail');
    const sidebarOpen = sb && !sb.classList.contains('hidden');
    const miniOpen = rail && rail.classList.contains('mobile-mini');
    mobileBackdrop.classList.toggle('visible', sidebarOpen || miniOpen);
  }

  // Suppress sidebar close briefly after dropdown actions
  window._suppressSidebarClose = false;
  mobileBackdrop.addEventListener('click', (e) => {
    if (window._suppressSidebarClose) return;
    // Don't close while a session is being renamed inline — the rename input
    // lives inside the sidebar, and a backdrop tap (e.g. to dismiss the
    // keyboard) would otherwise kick the user out mid-rename.
    if (document.querySelector('.session-rename-input')) return;
    // Don't close if a dropdown or submenu is visible
    const openDD = document.querySelector('.session-dropdown-menu[style*="display: block"], .session-dropdown-menu[style*="display:block"]');
    const openSub = document.querySelector('.session-folder-submenu[style*="display: block"], .session-folder-submenu[style*="display:block"]');
    if (openDD || openSub) {
      if (openSub) openSub.style.display = 'none';
      if (openDD) openDD.style.display = 'none';
      return;
    }
    const sb = document.getElementById('sidebar');
    if (sb && !sb.classList.contains('hidden')) {
      sb.classList.add('hidden');
    }
    mobileBackdrop.classList.remove('visible');
    syncRailSide();
  });

  // Patch syncRailSide to also update backdrop
  const _origSyncRailSideCore = _syncRailSideCore;
  _syncRailSideFn = function() { _origSyncRailSideCore(); updateMobileBackdrop(); };
  window.syncRailSide = syncRailSide;

  // Swipe sidebar toward edge to close
  const sidebar = document.getElementById('sidebar');
  if (sidebar && 'ontouchstart' in window) {
    let _swStartX = 0, _swStartY = 0, _swSwiping = false;
    sidebar.addEventListener('touchstart', (e) => {
      if (e.target.closest('.list-item')) { _swSwiping = false; return; }
      _swStartX = e.touches[0].clientX;
      _swStartY = e.touches[0].clientY;
      _swSwiping = true;
    }, { passive: true });
    sidebar.addEventListener('touchmove', (e) => {
      if (!_swSwiping) return;
      const dx = e.touches[0].clientX - _swStartX;
      const dy = Math.abs(e.touches[0].clientY - _swStartY);
      if (dy > 40) { _swSwiping = false; return; }
      const isRight = sidebar.classList.contains('right-side');
      if ((!isRight && dx < -60) || (isRight && dx > 60)) {
        _swSwiping = false;
        const _backdrop = document.getElementById('sidebar-backdrop');
        if (_backdrop) _backdrop.classList.remove('visible');
        sidebar.classList.add('hidden');
        syncRailSide();
      }
    }, { passive: true });
    sidebar.addEventListener('touchend', () => { _swSwiping = false; }, { passive: true });
  }

  // ── Click outside sidebar / icon rail to close (mobile only) ──
  document.addEventListener('click', (e) => {
    if (window.innerWidth >= 700) return; // desktop keeps sidebar open
    const sb = document.getElementById('sidebar');
    const rail = document.getElementById('icon-rail');
    // Ignore clicks on elements removed from DOM (e.g. session list re-render during folder toggle)
    if (!e.target.isConnected) return;
    // Ignore clicks on the sidebar, icon rail, or hamburger button itself
    if (e.target.closest('#sidebar') || e.target.closest('#icon-rail') || e.target.closest('#hamburger-btn')) return;
    // Ignore clicks inside modals or the chat input area
    if (e.target.closest('.modal') || e.target.closest('.input-bar') || e.target.closest('#message')) return;
    // Ignore clicks on session/folder dropdowns and the styled prompt
    // overlay — they're body-level elements logically tied to a sidebar
    // action (e.g. "Move to folder → New Folder…"), so closing the
    // sidebar when the user clicks one yanks the action mid-flight.
    if (e.target.closest('.session-dropdown, .folder-submenu, #styled-prompt-overlay, #styled-confirm-overlay')) return;
    // Close full sidebar if open (with animation)
    if (sb && !sb.classList.contains('hidden')) {
      const backdrop = document.getElementById('sidebar-backdrop');
      if (backdrop) backdrop.classList.remove('visible');
      sb.classList.add('hidden');
      syncRailSide();
      return;
    }
    // Close mobile-mini icon rail overlay if open
    if (rail && rail.classList.contains('mobile-mini')) {
      rail.classList.remove('mobile-mini');
      rail.style.cssText = '';
      const backdrop = document.getElementById('sidebar-backdrop');
      if (backdrop) backdrop.classList.remove('visible');
      syncRailSide();
    }
  });

  // ── Mobile: close sidebar/rail when a tool button is tapped ──
  // The user expects the sidebar to get out of the way the moment a tool
  // window opens — otherwise the modal lands behind the sidebar on phones.
  // We remember whether the sidebar was open at the moment the tool was
  // tapped so we can re-open it when the tool's modal is dismissed; that
  // way clicking around the app doesn't leave the sidebar permanently
  // shut.
  let _sidebarWasOpenBeforeTool = false;
  let _railWasOpenBeforeTool = false;
  document.addEventListener('click', (e) => {
    if (window.innerWidth >= 700) return;
    const btn = e.target.closest('[id^="tool-"], [id^="rail-"]');
    if (!btn) return;
    setTimeout(() => {
      const sb = document.getElementById('sidebar');
      const rail = document.getElementById('icon-rail');
      const backdrop = document.getElementById('sidebar-backdrop');
      let changed = false;
      if (sb && !sb.classList.contains('hidden')) {
        _sidebarWasOpenBeforeTool = true;
        sb.classList.add('hidden');
        changed = true;
      }
      if (rail && rail.classList.contains('mobile-mini')) {
        _railWasOpenBeforeTool = true;
        rail.classList.remove('mobile-mini');
        rail.style.cssText = '';
        changed = true;
      }
      if (changed) {
        if (backdrop) backdrop.classList.remove('visible');
        syncRailSide();
      }
    }, 0);
  });

  // When a tool is dismissed by swiping it down (ui.js fires `modal-dismissed`),
  // don't bounce the sidebar back open — the swipe should just dismiss the tool.
  // Button-close still restores the prior sidebar state (no event fired there).
  window.addEventListener('modal-dismissed', () => {
    _sidebarWasOpenBeforeTool = false;
    _railWasOpenBeforeTool = false;
  });

  // ── Mobile: when a tool modal closes, restore the sidebar/rail to
  // whatever state it was in before the tool was opened. ──
  // We watch every .modal for the .hidden class going on, and if our
  // remembered "sidebar-was-open" flag is set, undo the auto-close.
  if (window.innerWidth < 700) {
    const _restoreSidebar = () => {
      const sb = document.getElementById('sidebar');
      const rail = document.getElementById('icon-rail');
      const backdrop = document.getElementById('sidebar-backdrop');
      // Skip if any modal is still visible (.modal without .hidden) — we only
      // restore once the user is back to bare chat. A tool swiped DOWN to a
      // dock chip is minimized (display:none via .modal-minimized), not closed
      // — it's still "around", so don't bounce the sidebar open behind it. Only
      // a full close (no minimized modal, no dock chips) should restore.
      const anyOpen = [...document.querySelectorAll('.modal')]
        .some(m => (!m.classList.contains('hidden') && getComputedStyle(m).display !== 'none')
                   || m.classList.contains('modal-minimized'));
      const anyDocked = document.querySelectorAll('.minimized-dock-chip').length > 0;
      if (anyOpen || anyDocked) {
        // A tool is still minimized/docked. The user has left the "launched
        // from the sidebar" context — drop the restore intent so that later
        // FULLY closing the tool (e.g. dragging its chip to the trash) doesn't
        // bounce the sidebar open. (The modal-dismissed listener that normally
        // clears these gets blocked by modalManager's stopImmediatePropagation.)
        _sidebarWasOpenBeforeTool = false;
        _railWasOpenBeforeTool = false;
        return;
      }
      if (_sidebarWasOpenBeforeTool && sb && sb.classList.contains('hidden')) {
        sb.classList.remove('hidden');
        if (backdrop) backdrop.classList.add('visible');
      }
      if (_railWasOpenBeforeTool && rail && !rail.classList.contains('mobile-mini')) {
        rail.classList.add('mobile-mini');
      }
      _sidebarWasOpenBeforeTool = false;
      _railWasOpenBeforeTool = false;
      if (_sidebarWasOpenBeforeTool || _railWasOpenBeforeTool) syncRailSide();
    };
    const _modalObs = new MutationObserver((muts) => {
      let triggered = false;
      for (const m of muts) {
        if (m.type !== 'attributes' || m.attributeName !== 'class') continue;
        const t = m.target;
        if (!(t instanceof HTMLElement) || !t.classList) continue;
        if (t.classList.contains('modal')) { triggered = true; break; }
      }
      if (triggered) setTimeout(_restoreSidebar, 50);
    });
    _modalObs.observe(document.body, { subtree: true, attributes: true, attributeFilter: ['class'] });
  }

  // Initialize tool action buttons (two actions per tool)
  initToolActions();

  // (Mobile swipe-to-open-sidebar is wired at MODULE scope — see
  // _initChatSwipeToOpenSidebar() at the bottom of this file — so it attaches
  // independently of this init function completing.)
}

// ── Mobile: swipe horizontally on the splash/chat to open the sidebar ──
// Wired at MODULE scope (not inside initSidebarLayout) so a throw anywhere in
// that init can't drop this listener. Bound on `document` so it catches the
// touch regardless of which child element is under the finger. touchmove is
// NON-passive and calls preventDefault() once the gesture is locked
// horizontal — without that, Firefox (and others) treat the horizontal swipe
// as their own scroll/navigation gesture and our handler never gets to act.
function _initChatSwipeToOpenSidebar() {
  if (window.__odySwipeWired) return;
  window.__odySwipeWired = true;

  // Areas where a horizontal drag means something else (their own scroll/drag).
  const EXCLUDE = [
    '#sidebar', '#icon-rail', '.modal', '.input-bar', '.chat-input-bar', '#message',
    '#minimized-dock', '.minimized-dock-chip', '#dock-trash-zone',
    'pre', 'table', '.agent-tool-output', '.agent-thread-cmd',
    'input', 'textarea', 'select',
  ].join(', ');

  let sx = 0, sy = 0, track = false, decided = false;

  const reset = () => { track = false; decided = false; };

  document.addEventListener('touchstart', (e) => {
    reset();
    if (window.innerWidth >= 768) return;
    if (!e.touches || e.touches.length !== 1) return;
    if (window._chipDragging) return;
    const sb = document.getElementById('sidebar');
    if (sb && !sb.classList.contains('hidden')) return; // already open
    // Only in the chat / empty-chat view. Not when a document or PDF is open
    // (body.doc-view), notes is open (body.notes-view), or a tool modal is up.
    if (document.body.classList.contains('doc-view') ||
        document.body.classList.contains('notes-view')) return;
    // Not while Compare is running — it takes over #chat-container with its own
    // panes/scroll, and the swipe-to-open-sidebar gesture gets in the way there.
    const cc = document.getElementById('chat-container');
    if (cc && cc.classList.contains('compare-active')) return;
    const anyModalOpen = [...document.querySelectorAll('.modal')].some(
      m => !m.classList.contains('hidden') && getComputedStyle(m).display !== 'none');
    if (anyModalOpen) return;
    const t = e.target;
    if (t && t.closest && t.closest(EXCLUDE)) return;
    // The gesture must start within the chat area itself.
    if (!(t && t.closest && t.closest('#chat-container'))) return;
    sx = e.touches[0].clientX;
    sy = e.touches[0].clientY;
    track = true;
  }, { passive: true, capture: true });

  document.addEventListener('touchmove', (e) => {
    if (!track) return;
    if (window._chipDragging) { track = false; return; }
    if (!e.touches || !e.touches.length) return;
    const dx = e.touches[0].clientX - sx;
    const dy = e.touches[0].clientY - sy;
    const adx = Math.abs(dx), ady = Math.abs(dy);
    if (!decided) {
      if (adx < 10 && ady < 10) return;          // not enough travel to judge
      if (ady > adx) { track = false; return; }   // vertical-dominant → let it scroll
      decided = true;                             // locked into a horizontal swipe
    }
    // Claim the gesture from the browser so it doesn't scroll/navigate instead.
    if (e.cancelable) e.preventDefault();
    if (adx >= 40) {
      track = false;
      // Direction picks the side (per user preference): swipe LEFT → sidebar
      // on the left, swipe RIGHT → sidebar on the right. dx<0 is a leftward
      // finger motion; mapping it to 'right' (and dx>0 to 'left') is what makes
      // it feel correct in practice.
      const side = dx < 0 ? 'right' : 'left';
      // Use the deliberate-open helper (sets _userToggledSidebar so the
      // auto-collapse observer doesn't instantly re-hide it). Fall back to a
      // plain unhide if the helper isn't wired yet.
      if (typeof window._odyOpenSidebar === 'function') {
        window._odyOpenSidebar(side);
      } else {
        const sb = document.getElementById('sidebar');
        if (sb) { sb.classList.remove('hidden'); try { syncRailSide(); } catch (_) {} }
      }
    }
  }, { passive: false, capture: true });

  document.addEventListener('touchend', reset, { passive: true, capture: true });
  document.addEventListener('touchcancel', reset, { passive: true, capture: true });
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', _initChatSwipeToOpenSidebar);
} else {
  _initChatSwipeToOpenSidebar();
}

/**
 * Initialize tool action buttons - two actions per tool with skill injection
 */
function initToolActions() {
  const toolItems = document.querySelectorAll('.tool-action-item[data-tool-id]');
  
  toolItems.forEach(item => {
    const toolId = item.dataset.toolId;
    const actionButtons = item.querySelectorAll('.tool-action-btn');
    
    actionButtons.forEach(btn => {
      if (btn._wired) return;
      btn._wired = true;
      
      btn.addEventListener('click', async (e) => {
        e.preventDefault();
        e.stopPropagation();
        
        const actionType = btn.dataset.action;
        const itemEl = btn.closest('.tool-action-item');
        
        if (itemEl?.dataset.processing === '1') return;
        
        // Set processing state on parent item
        if (itemEl) {
          itemEl.dataset.processing = '1';
          itemEl.classList.add('processing');
          const statusEl = document.getElementById(toolId + '-status') || document.getElementById(toolId.replace('tool-', 'tool-') + '-btn-status');
          if (statusEl) { statusEl.style.display = 'inline-block'; statusEl.textContent = 'Processing…'; }
        }
        
        try {
          await executeToolAction(toolId, actionType);
        } catch (err) {
          console.error('Tool action failed:', err);
        }
        
        // Reset processing state (handled by executeToolAction's polling)
      });
    });
  });
  
  // Also handle click on the main tool item (for backward compatibility - primary action)
  toolItems.forEach(item => {
    if (item._mainWired) return;
    item._mainWired = true;
    
    item.addEventListener('click', (e) => {
      // Don't trigger if clicking on action buttons or dropdown
      if (e.target.closest('.tool-actions-dropdown') || e.target.closest('.workspace-dropdown-menu')) {
        return;
      }
      
      const toolId = item.dataset.toolId;
      if (item.dataset.processing === '1') return;
      
      // Default to primary action
      executeToolAction(toolId, 'primary');
    });
  });
}
