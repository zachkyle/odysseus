/**
 * crypto.js — Crypto tile panel for Jarvis HUD integration.
 * Displays top 10 cryptocurrencies with prices, 24h changes, and volume.
 * Updated hourly via scheduled task, manual refresh available.
 * Data sourced from CoinGecko API.
 */

let _cryptoModal = null;
let _cryptoRefreshTimer = null;
let _cryptoRealtimeListener = null;

async function openCrypto() {
  if (_cryptoModal) {
    _cryptoModal.classList.remove('hidden');
    _refreshCryptoDisplay();
    _startRealtimeListener();
    return;
  }

  _buildCryptoModal();
  document.body.appendChild(_cryptoModal);
  _cryptoModal.classList.remove('hidden');
  _refreshCryptoDisplay();
  _startRealtimeListener();

  // Auto-refresh every 60 minutes while open
  if (!_cryptoRefreshTimer) {
    _cryptoRefreshTimer = setInterval(_refreshCryptoDisplay, 60 * 60 * 1000);
  }
}

function _buildCryptoModal() {
  const modal = document.createElement('div');
  modal.id = 'crypto-modal';
  modal.className = 'modal';
  modal.innerHTML = `
    <div class="modal-content crypto-panel" style="max-width: 900px; max-height: 80vh;">
      <div class="modal-header" style="display:flex; align-items:center; justify-content:space-between; padding:12px 16px; border-bottom:1px solid #e2e8f0;">
        <div style="display:flex; align-items:center; gap:8px;">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#f7931a" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <circle cx="12" cy="12" r="10"/>
            <path d="M12 2a10 10 0 0 1 10 10 4 4 0 0 1-4 4 4 4 0 0 1-4-4 10 10 0 0 1 10-10z"/>
            <path d="M12 16v-8M8 12h8"/>
          </svg>
          <h2 style="margin:0; font-size:16px;">Crypto — Top 10 Coins</h2>
        </div>
        <button class="modal-close" style="background:none; border:none; cursor:pointer; font-size:18px; color:#64748b;">×</button>
      </div>
      <div class="modal-body" style="padding:16px; overflow-y:auto; max-height:70vh;">
        <div id="crypto-loading" style="text-align:center; padding:20px; color:#64748b;">Loading crypto data...</div>
        <div id="crypto-data" style="display:none;">
          <div style="margin-bottom:16px; padding:12px; background:#fffbeb; border-radius:8px; border-left:4px solid #f59e0b;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
              <span style="font-weight:600; color:#1e293b;">Last Updated</span>
              <span id="crypto-updated" style="font-size:12px; color:#64748b;">—</span>
            </div>
            <div id="crypto-last-refresh" style="font-size:11px; color:#f59e0b; margin-bottom:8px; display:none;">
              Last manual refresh: <span id="crypto-last-refresh-time">—</span>
            </div>
            <div style="display:flex; gap:16px; font-size:13px; color:#475569;">
              <span><strong>Tracked:</strong> <span id="crypto-tracked">0</span> coins</span>
              <span><strong>Gainers:</strong> <span id="crypto-gainers" style="color:#22c55e;">0</span></span>
              <span><strong>Losers:</strong> <span id="crypto-losers" style="color:#ef4444;">0</span></span>
            </div>
          </div>

          <div style="margin-bottom:16px;">
            <div style="font-weight:600; color:#1e293b; margin-bottom:8px;">Top 10 by Market Cap</div>
            <table style="width:100%; border-collapse:collapse; font-size:12px;">
              <thead>
                <tr style="border-bottom:2px solid #e2e8f0;">
                  <th style="text-align:left; padding:6px; color:#64748b;">#</th>
                  <th style="text-align:left; padding:6px; color:#64748b;">Coin</th>
                  <th style="text-align:right; padding:6px; color:#64748b;">Price</th>
                  <th style="text-align:right; padding:6px; color:#64748b;">24h %</th>
                  <th style="text-align:right; padding:6px; color:#64748b;">24h Vol</th>
                  <th style="text-align:right; padding:6px; color:#64748b;">Market Cap</th>
                </tr>
              </thead>
              <tbody id="crypto-table"></tbody>
            </table>
          </div>

          <div style="margin-top:16px; padding:12px; background:#f0f9ff; border-radius:8px; border:1px solid #bae6fd;">
            <div style="font-size:11px; color:#0369a1;">Auto-refresh: Every 60 minutes | Data: CoinGecko API | Top 10 by market cap</div>
          </div>
        </div>
        <div id="crypto-error" style="display:none; padding:16px; color:#dc2626; background:#fef2f2; border-radius:8px;"></div>
      </div>
      <div class="modal-footer" style="padding:12px 16px; border-top:1px solid #e2e8f0; display:flex; justify-content:flex-end; gap:8px;">
        <button id="crypto-refresh-btn" style="padding:8px 16px; background:#f59e0b; color:white; border:none; border-radius:6px; cursor:pointer; font-size:13px;">Update Prices</button>
        <button id="crypto-close-btn" style="padding:8px 16px; background:#f1f5f9; color:#475569; border:none; border-radius:6px; cursor:pointer; font-size:13px;">Close</button>
      </div>
    </div>
  `;

  // Close handlers
  modal.querySelector('.modal-close').onclick = () => closeCrypto();
  modal.querySelector('#crypto-close-btn').onclick = () => closeCrypto();
  modal.querySelector('#crypto-refresh-btn').onclick = () => _refreshCryptoDisplay();

  // Close on backdrop click
  modal.onclick = (e) => {
    if (e.target === modal) closeCrypto();
  };

  return modal;
}

function closeCrypto() {
  if (_cryptoModal) {
    _cryptoModal.classList.add('hidden');
    if (_cryptoRefreshTimer) {
      clearInterval(_cryptoRefreshTimer);
      _cryptoRefreshTimer = null;
    }
    if (_cryptoRealtimeListener) {
      window.removeEventListener('storage', _cryptoRealtimeListener);
      _cryptoRealtimeListener = null;
    }
  }
}

function _startRealtimeListener() {
  if (_cryptoModal._realtimeListener) return;

  _cryptoModal._realtimeListener = (e) => {
    if (e.key === 'crypto_top10') {
      try {
        const data = JSON.parse(e.newValue);
        if (data && data.coins) {
          _updateCryptoFromRealtime(data);
        }
      } catch (err) {
        console.error('Failed to parse crypto_top10:', err);
      }
    }
  };
  window.addEventListener('storage', _cryptoModal._realtimeListener);

  // Check immediately in case data was pushed before modal opened
  try {
    const stored = localStorage.getItem('crypto_top10');
    if (stored) {
      const data = JSON.parse(stored);
      if (data && data.coins) {
        _updateCryptoFromRealtime(data);
      }
    }
  } catch (err) {
    console.error('Failed to read initial crypto_top10:', err);
  }
}

function _updateCryptoFromRealtime(data) {
  const updatedEl = document.getElementById('crypto-updated');
  if (updatedEl && data.timestamp) {
    updatedEl.textContent = new Date(data.timestamp).toLocaleString() + ' (live)';
    updatedEl.style.color = '#22c55e';
  }

  const lastRefreshEl = document.getElementById('crypto-last-refresh');
  const lastRefreshTimeEl = document.getElementById('crypto-last-refresh-time');
  if (lastRefreshEl && lastRefreshTimeEl) {
    lastRefreshTimeEl.textContent = new Date().toLocaleString();
    lastRefreshEl.style.display = 'block';
  }

  const coins = data.coins || [];
  const gainers = coins.filter(c => c.change_24h > 0).length;
  const losers = coins.filter(c => c.change_24h < 0).length;

  const gainersEl = document.getElementById('crypto-gainers');
  const losersEl = document.getElementById('crypto-losers');
  const trackedEl = document.getElementById('crypto-tracked');
  if (gainersEl) gainersEl.textContent = gainers;
  if (losersEl) losersEl.textContent = losers;
  if (trackedEl) trackedEl.textContent = coins.length;

  // Update table with real-time data
  const tbody = document.getElementById('crypto-table');
  if (tbody) {
    tbody.innerHTML = '';
    coins.forEach((coin, idx) => {
      const row = document.createElement('tr');
      const changeClass = coin.change_24h > 0 ? 'text-green-600' : coin.change_24h < 0 ? 'text-red-600' : '';
      const changeSign = coin.change_24h > 0 ? '+' : '';
      row.innerHTML = `
        <td style="padding:6px; font-weight:600;">${coin.rank}</td>
        <td style="padding:6px;">
          <span style="display:inline-flex; align-items:center; gap:4px;">
            ${coin.symbol.toUpperCase()}
            <span style="font-size:10px; color:#64748b;">(${coin.name})</span>
          </span>
        </td>
        <td style="padding:6px; text-align:right;">$${coin.price_usd.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 6})}</td>
        <td style="padding:6px; text-align:right;" class="${changeClass}">${changeSign}${coin.change_24h.toFixed(2)}%</td>
        <td style="padding:6px; text-align:right;">$${_formatNumber(coin.volume_24h)}</td>
        <td style="padding:6px; text-align:right;">$${_formatNumber(coin.market_cap)}</td>
      `;
      tbody.appendChild(row);
    });
  }

  // Show live indicator
  let liveIndicator = document.getElementById('crypto-live-indicator');
  if (!liveIndicator) {
    const header = document.querySelector('.crypto-panel .modal-header');
    if (header) {
      liveIndicator = document.createElement('span');
      liveIndicator.id = 'crypto-live-indicator';
      liveIndicator.style.cssText = 'font-size:10px; color:#22c55e; margin-left:8px; font-weight:bold;';
      liveIndicator.textContent = '● LIVE';
      header.appendChild(liveIndicator);
    }
  }
  if (liveIndicator) {
    liveIndicator.textContent = '● LIVE';
    liveIndicator.style.color = '#22c55e';
  }
}

function _formatNumber(num) {
  if (num >= 1e12) return (num / 1e12).toFixed(2) + 'T';
  if (num >= 1e9) return (num / 1e9).toFixed(2) + 'B';
  if (num >= 1e6) return (num / 1e6).toFixed(2) + 'M';
  if (num >= 1e3) return (num / 1e3).toFixed(2) + 'K';
  return num.toFixed(2);
}

async function _refreshCryptoDisplay() {
  const loading = document.getElementById('crypto-loading');
  const data = document.getElementById('crypto-data');
  const errorDiv = document.getElementById('crypto-error');

  loading.style.display = 'block';
  data.style.display = 'none';
  errorDiv.style.display = 'none';

  try {
    const crypto = await _loadJsonFromServer('/api/skills/finance/crypto-top10/display.json');

    if (!crypto || crypto.error) {
      throw new Error(crypto?.error || 'No crypto data available');
    }

    // Update header
    document.getElementById('crypto-updated').textContent = crypto.updated_at || '—';

    // Update last manual refresh time
    const now = new Date();
    const lastRefreshEl = document.getElementById('crypto-last-refresh');
    const lastRefreshTimeEl = document.getElementById('crypto-last-refresh-time');
    if (lastRefreshEl && lastRefreshTimeEl) {
      lastRefreshTimeEl.textContent = now.toLocaleString();
      lastRefreshEl.style.display = 'block';
    }

    // Update counts
    const coins = crypto.coins || [];
    const gainers = coins.filter(c => c.change_24h > 0).length;
    const losers = coins.filter(c => c.change_24h < 0).length;
    document.getElementById('crypto-tracked').textContent = coins.length;
    document.getElementById('crypto-gainers').textContent = gainers;
    document.getElementById('crypto-losers').textContent = losers;

    // Update table
    const tbody = document.getElementById('crypto-table');
    tbody.innerHTML = '';
    coins.forEach(coin => {
      const row = document.createElement('tr');
      const changeClass = coin.change_24h > 0 ? 'text-green-600' : coin.change_24h < 0 ? 'text-red-600' : '';
      const changeSign = coin.change_24h > 0 ? '+' : '';
      row.innerHTML = `
        <td style="padding:6px; font-weight:600;">${coin.rank}</td>
        <td style="padding:6px;">
          <span style="display:inline-flex; align-items:center; gap:4px;">
            ${coin.symbol.toUpperCase()}
            <span style="font-size:10px; color:#64748b;">(${coin.name})</span>
          </span>
        </td>
        <td style="padding:6px; text-align:right;">$${coin.price_usd.toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 6})}</td>
        <td style="padding:6px; text-align:right;" class="${changeClass}">${changeSign}${coin.change_24h.toFixed(2)}%</td>
        <td style="padding:6px; text-align:right;">$${_formatNumber(coin.volume_24h)}</td>
        <td style="padding:6px; text-align:right;">$${_formatNumber(coin.market_cap)}</td>
      `;
      tbody.appendChild(row);
    });

    loading.style.display = 'none';
    data.style.display = 'block';
  } catch (err) {
    console.error('Crypto display error:', err);
    loading.style.display = 'none';
    errorDiv.style.display = 'block';
    errorDiv.textContent = 'Error loading crypto data: ' + err.message;
  }
}

async function _loadJsonFromServer(url) {
  try {
    const res = await fetch(url, { credentials: 'include' });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    return await res.json();
  } catch (err) {
    console.error('Failed to load JSON from', url, err);
    return { error: err.message };
  }
}

export { openCrypto, closeCrypto };