/**
 * markets.js — Markets tile panel for Jarvis HUD integration.
 * Displays daily hedge-fund analysis results including predictions,
 * actuals, error tracking, model weights, and agentic stock picks.
 * Data is sourced from the hedge-fund-daily skill output files.
 */

import { _loadJsonFromServer } from './marketsData.js?v=15770e10f1';

let _marketsModal = null;
let _marketsContent = null;

async function openMarkets() {
  if (_marketsModal) {
    _marketsModal.classList.remove('hidden');
    _refreshMarketsDisplay();
    _startRealtimeListener();
    return;
  }

  _buildMarketsModal();
  document.body.appendChild(_marketsModal);
  _marketsModal.classList.remove('hidden');
  _refreshMarketsDisplay();
  _startRealtimeListener();

  // Auto-refresh every 30 seconds while open
  if (!_marketsModal._refreshTimer) {
    _marketsModal._refreshTimer = setInterval(_refreshMarketsDisplay, 30000);
  }
}

function _startRealtimeListener() {
  if (_marketsModal._realtimeListener) return; // Already started

  // Listen for hedge-fund-daily predictions pushed via localStorage
  _marketsModal._realtimeListener = (e) => {
    if (e.key === 'hf_predictions') {
      try {
        const data = JSON.parse(e.newValue);
        if (data && data.predictions) {
          _updateMarketsFromRealtime(data);
        }
      } catch (err) {
        console.error('Failed to parse hf_predictions:', err);
      }
    }
  };
  window.addEventListener('storage', _marketsModal._realtimeListener);

  // Also check immediately in case prediction was pushed before modal opened
  try {
    const stored = localStorage.getItem('hf_predictions');
    if (stored) {
      const data = JSON.parse(stored);
      if (data && data.predictions) {
        _updateMarketsFromRealtime(data);
      }
    }
  } catch (err) {
    console.error('Failed to read initial hf_predictions:', err);
  }
}

function _updateMarketsFromRealtime(data) {
  // Update header with real-time timestamp
  const updatedEl = document.getElementById('markets-updated');
  if (updatedEl && data.timestamp) {
    updatedEl.textContent = new Date(data.timestamp).toLocaleString() + ' (live)';
    updatedEl.style.color = '#22c55e';
  }

  // Update last refresh time (when predictions were pushed)
  const lastRefreshEl = document.getElementById('markets-last-refresh');
  const lastRefreshTimeEl = document.getElementById('markets-last-refresh-time');
  if (lastRefreshEl && lastRefreshTimeEl) {
    lastRefreshTimeEl.textContent = new Date().toLocaleString();
    lastRefreshEl.style.display = 'block';
  }

  // Update prediction counts
  const predictions = data.predictions || [];
  const upward = predictions.filter(p => p.direction === 'UP').length;
  const downward = predictions.filter(p => p.direction === 'DOWN').length;
  const neutral = predictions.filter(p => p.direction === 'NEUTRAL').length;

  const upEl = document.getElementById('markets-upward');
  const downEl = document.getElementById('markets-downward');
  const neutralEl = document.getElementById('markets-neutral');
  if (upEl) upEl.textContent = upward;
  if (downEl) downEl.textContent = downward;
  if (neutralEl) neutralEl.textContent = neutral;

  // Update analyzed count
  const analyzedEl = document.getElementById('markets-analyzed');
  if (analyzedEl) analyzedEl.textContent = predictions.length;

  // Update predictions table with real-time data
  const tbody = document.getElementById('markets-predictions-table');
  if (tbody) {
    tbody.innerHTML = '';
    predictions.forEach(p => {
      const row = document.createElement('tr');
      const dirClass = p.direction === 'upward' ? 'text-green-600' :
                       p.direction === 'downward' ? 'text-red-600' : 'text-yellow-600';
      row.innerHTML = `
        <td style="padding:6px; font-weight:600;">${p.fund}</td>
        <td style="padding:6px;" class="${dirClass}">${p.direction}</td>
        <td style="padding:6px;">${(p.confidence * 100).toFixed(0)}%</td>
        <td style="padding:6px; text-align:right;">$${p.current_price?.toFixed(2) || '—'}</td>
        <td style="padding:6px; text-align:right;">$${p.dcf_value?.toFixed(2) || '—'}</td>
      `;
      tbody.appendChild(row);
    });
  }

  // Update top picks
  const picksEl = document.getElementById('markets-picks');
  if (picksEl) {
    const topPicks = predictions
      .filter(p => p.direction === 'UP' && p.confidence > 0.6)
      .slice(0, 5)
      .map(p => `${p.fund} (${(p.confidence * 100).toFixed(0)}%)`)
      .join('; ');
    picksEl.textContent = topPicks || 'No high-confidence upward picks';
  }

  // Show live indicator
  const liveIndicator = document.getElementById('markets-live-indicator');
  if (liveIndicator) {
    liveIndicator.textContent = '● LIVE';
    liveIndicator.style.color = '#22c55e';
  } else {
    // Create live indicator
    const header = document.querySelector('.markets-panel .modal-header');
    if (header) {
      const indicator = document.createElement('span');
      indicator.id = 'markets-live-indicator';
      indicator.style.cssText = 'font-size:10px; color:#22c55e; margin-left:8px; font-weight:bold;';
      indicator.textContent = '● LIVE';
      header.appendChild(indicator);
    }
  }
}

function _buildMarketsModal() {
  const modal = document.createElement('div');
  modal.id = 'markets-modal';
  modal.className = 'modal';
  modal.innerHTML = `
    <div class="modal-content markets-panel" style="max-width: 900px; max-height: 80vh;">
      <div class="modal-header" style="display:flex; align-items:center; justify-content:space-between; padding:12px 16px; border-bottom:1px solid #e2e8f0;">
        <div style="display:flex; align-items:center; gap:8px;">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="color:#f59e0b;">
            <rect x="3" y="3" width="18" height="18" rx="2"/>
            <line x1="7" y1="7" x2="7" y2="17"/>
            <line x1="17" y1="7" x2="17" y2="17"/>
            <line x1="7" y1="7" x2="17" y2="7"/>
            <line x1="7" y1="17" x2="17" y2="17"/>
          </svg>
          <h2 style="margin:0; font-size:16px;">Markets — Daily Hedge-Fund Analysis</h2>
        </div>
        <button class="modal-close" style="background:none; border:none; cursor:pointer; font-size:18px; color:#64748b;">×</button>
      </div>
      <div class="modal-body" style="padding:16px; overflow-y:auto; max-height:70vh;">
        <div id="markets-loading" style="text-align:center; padding:20px; color:#64748b;">Loading markets data...</div>
        <div id="markets-data" style="display:none;">
          <div style="margin-bottom:16px; padding:12px; background:#f8fafc; border-radius:8px; border-left:4px solid #3b82f6;">
            <div style="display:flex; justify-content:space-between; align-items:center; margin-bottom:8px;">
              <span style="font-weight:600; color:#1e293b;">Last Updated</span>
              <span id="markets-updated" style="font-size:12px; color:#64748b;">—</span>
            </div>
            <div id="markets-last-refresh" style="font-size:11px; color:#3b82f6; margin-bottom:8px; display:none;">
              Last manual refresh: <span id="markets-last-refresh-time">—</span>
            </div>
            <div style="display:flex; gap:16px; font-size:13px; color:#475569;">
              <span><strong>Analyzed:</strong> <span id="markets-analyzed">0</span> companies</span>
              <span><strong>Accuracy:</strong> <span id="markets-accuracy">0%</span></span>
              <span><strong>Avg Error:</strong> <span id="markets-error">0</span></span>
            </div>
          </div>

          <div style="display:flex; gap:12px; margin-bottom:16px;">
            <div style="flex:1; padding:12px; background:#dcfce7; border-radius:8px;">
              <div style="font-size:12px; color:#166534; font-weight:600; text-transform:uppercase;">Upward Picks</div>
              <div style="font-size:20px; font-weight:700; color:#166534;" id="markets-upward">0</div>
            </div>
            <div style="flex:1; padding:12px; background:#fee2e2; border-radius:8px;">
              <div style="font-size:12px; color:#991b1b; font-weight:600; text-transform:uppercase;">Downward Picks</div>
              <div style="font-size:20px; font-weight:700; color:#991b1b;" id="markets-downward">0</div>
            </div>
            <div style="flex:1; padding:12px; background:#fef3c7; border-radius:8px;">
              <div style="font-size:12px; color:#92400e; font-weight:600; text-transform:uppercase;">Neutral</div>
              <div style="font-size:20px; font-weight:700; color:#92400e;" id="markets-neutral">0</div>
            </div>
          </div>

          <div style="margin-bottom:16px;">
            <div style="font-weight:600; color:#1e293b; margin-bottom:8px;">Top Agentic Picks</div>
            <div id="markets-picks" style="font-size:13px; color:#475569;">—</div>
          </div>

          <div style="margin-bottom:16px;">
            <div style="font-weight:600; color:#1e293b; margin-bottom:8px;">Model Weights</div>
            <div style="display:flex; gap:12px; font-size:12px;">
              <div style="flex:1; padding:8px; background:#f1f5f9; border-radius:6px;">
                <div style="color:#64748b; font-size:11px;">WACC</div>
                <div style="color:#1e293b; font-weight:600;" id="markets-wacc">0%</div>
              </div>
              <div style="flex:1; padding:8px; background:#f1f5f9; border-radius:6px;">
                <div style="color:#64748b; font-size:11px;">FCF</div>
                <div style="color:#1e293b; font-weight:600;" id="markets-fcf">0%</div>
              </div>
              <div style="flex:1; padding:8px; background:#f1f5f9; border-radius:6px;">
                <div style="color:#64748b; font-size:11px;">DCF</div>
                <div style="color:#1e293b; font-weight:600;" id="markets-dcf">0%</div>
              </div>
              <div style="flex:1; padding:8px; background:#f1f5f9; border-radius:6px;">
                <div style="color:#64748b; font-size:11px;">Technical</div>
                <div style="color:#1e293b; font-weight:600;" id="markets-technical">0%</div>
              </div>
            </div>
          </div>

          <div style="margin-bottom:16px;">
            <div style="font-weight:600; color:#1e293b; margin-bottom:8px;">Recent Predictions</div>
            <table style="width:100%; border-collapse:collapse; font-size:12px;">
              <thead>
                <tr style="border-bottom:2px solid #e2e8f0;">
                  <th style="text-align:left; padding:6px; color:#64748b;">Ticker</th>
                  <th style="text-align:left; padding:6px; color:#64748b;">Direction</th>
                  <th style="text-align:left; padding:6px; color:#64748b;">Confidence</th>
                  <th style="text-align:right; padding:6px; color:#64748b;">Price</th>
                  <th style="text-align:right; padding:6px; color:#64748b;">DCF Value</th>
                </tr>
              </thead>
              <tbody id="markets-predictions-table"></tbody>
            </table>
          </div>

          <div id="markets-comparison" style="display:none; margin-bottom:16px;">
            <div style="font-weight:600; color:#1e293b; margin-bottom:8px;">Yesterday's Results (Prediction vs Actual)</div>
            <table style="width:100%; border-collapse:collapse; font-size:12px;">
              <thead>
                <tr style="border-bottom:2px solid #e2e8f0;">
                  <th style="text-align:left; padding:6px; color:#64748b;">Ticker</th>
                  <th style="text-align:left; padding:6px; color:#64748b;">Predicted</th>
                  <th style="text-align:left; padding:6px; color:#64748b;">Actual</th>
                  <th style="text-align:left; padding:6px; color:#64748b;">Match</th>
                  <th style="text-align:right; padding:6px; color:#64748b;">Error</th>
                </tr>
              </thead>
              <tbody id="markets-comparison-table"></tbody>
            </table>
          </div>

          <div style="margin-top:16px; padding:12px; background:#f0f9ff; border-radius:8px; border:1px solid #bae6fd;">
            <div style="font-size:11px; color:#0369a1;">Cron: Weekdays 21:00 UTC (after market close) | Models: WACC, FCF, DCF, Technical | Data: yfinance, SEC 10-K filings</div>
          </div>
        </div>
        <div id="markets-error" style="display:none; padding:16px; color:#dc2626; background:#fef2f2; border-radius:8px;"></div>
      </div>
      <div class="modal-footer" style="padding:12px 16px; border-top:1px solid #e2e8f0; display:flex; justify-content:flex-end; gap:8px;">
        <button id="markets-update-predictions-btn" style="padding:8px 16px; background:#f59e0b; color:white; border:none; border-radius:6px; cursor:pointer; font-size:13px;">Update Predictions</button>
        <button id="markets-refresh-btn" style="padding:8px 16px; background:#3b82f6; color:white; border:none; border-radius:6px; cursor:pointer; font-size:13px;">Refresh Data</button>
        <button id="markets-close-btn" style="padding:8px 16px; background:#f1f5f9; color:#475569; border:none; border-radius:6px; cursor:pointer; font-size:13px;">Close</button>
      </div>
    </div>
  `;

  // Close handlers
  modal.querySelector('.modal-close').onclick = () => closeMarkets();
  modal.querySelector('#markets-close-btn').onclick = () => closeMarkets();
  modal.querySelector('#markets-refresh-btn').onclick = () => _refreshMarketsDisplay();
  modal.querySelector('#markets-update-predictions-btn').onclick = () => _runHedgeFundDaily();

  // Close on backdrop click
  modal.onclick = (e) => {
    if (e.target === modal) closeMarkets();
  };

  return modal;
}

async function _runHedgeFundDaily() {
  const btn = document.getElementById('markets-update-predictions-btn');
  if (btn) {
    btn.disabled = true;
    btn.textContent = 'Updating...';
    btn.style.background = '#6b7280';
  }

  try {
    // Use the tool-actions system to execute the hedge-fund-daily skill
    const { executeToolAction } = await import('./tool-actions.js?v=0a23210eaa');
    await executeToolAction('tool-daily-report-btn', 'primary');
    
    // Refresh after a delay to show new predictions
    setTimeout(() => _refreshMarketsDisplay(), 5000);
  } catch (err) {
    console.error('Failed to run hedge-fund-daily:', err);
    alert('Failed to run hedge-fund-daily: ' + err.message);
  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = 'Update Predictions';
      btn.style.background = '#f59e0b';
    }
  }
}

function closeMarkets() {
  if (_marketsModal) {
    _marketsModal.classList.add('hidden');
    if (_marketsModal._refreshTimer) {
      clearInterval(_marketsModal._refreshTimer);
      _marketsModal._refreshTimer = null;
    }
    if (_marketsModal._realtimeListener) {
      window.removeEventListener('storage', _marketsModal._realtimeListener);
      _marketsModal._realtimeListener = null;
    }
  }
}

async function _refreshMarketsDisplay() {
  const loading = document.getElementById('markets-loading');
  const data = document.getElementById('markets-data');
  const errorDiv = document.getElementById('markets-error');

  loading.style.display = 'block';
  data.style.display = 'none';
  errorDiv.style.display = 'none';

  try {
    const markets = await _loadJsonFromServer('/api/skills/finance/hedge-fund-daily/markets_display.json');

    if (!markets || markets.error) {
      throw new Error(markets?.error || 'No markets data available');
    }

    // Update header
    document.getElementById('markets-updated').textContent = markets.updated_at || '—';
    
    // Update last manual refresh time
    const now = new Date();
    const lastRefreshEl = document.getElementById('markets-last-refresh');
    const lastRefreshTimeEl = document.getElementById('markets-last-refresh-time');
    if (lastRefreshEl && lastRefreshTimeEl) {
      lastRefreshTimeEl.textContent = now.toLocaleString();
      lastRefreshEl.style.display = 'block';
    }
    
    document.getElementById('markets-analyzed').textContent = markets.total_analyzed || 0;
    document.getElementById('markets-accuracy').textContent = (markets.accuracy * 100).toFixed(1) + '%' || '0%';
    document.getElementById('markets-error').textContent = markets.avg_error || '0';

    // Update counts
    document.getElementById('markets-upward').textContent = markets.upward_count || 0;
    document.getElementById('markets-downward').textContent = markets.downward_count || 0;
    document.getElementById('markets-neutral').textContent = markets.neutral_count || 0;

    // Update picks
    document.getElementById('markets-picks').textContent = markets.top_picks || 'No picks available';

    // Update model weights
    const w = markets.model_weights || {};
    document.getElementById('markets-wacc').textContent = (w.wacc_weight * 100).toFixed(0) + '%';
    document.getElementById('markets-fcf').textContent = (w.fcf_weight * 100).toFixed(0) + '%';
    document.getElementById('markets-dcf').textContent = (w.dcf_weight * 100).toFixed(0) + '%';
    document.getElementById('markets-technical').textContent = (w.technical_weight * 100).toFixed(0) + '%';

    // Update predictions table
    const tbody = document.getElementById('markets-predictions-table');
    tbody.innerHTML = '';
    const recent = markets.recent_predictions || [];
    recent.forEach(p => {
      const row = document.createElement('tr');
      const dirClass = p.predicted_direction === 'upward' ? 'text-green-600' : p.predicted_direction === 'downward' ? 'text-red-600' : 'text-yellow-600';
      row.innerHTML = `
        <td style="padding:6px; font-weight:600;">${p.ticker}</td>
        <td style="padding:6px;" class="${dirClass}">${p.predicted_direction}</td>
        <td style="padding:6px;">${(p.confidence_score * 100).toFixed(0)}%</td>
        <td style="padding:6px; text-align:right;">$${p.current_price?.toFixed(2) || '—'}</td>
        <td style="padding:6px; text-align:right;">$${p.dcf_value?.toFixed(2) || '—'}</td>
      `;
      tbody.appendChild(row);
    });

    // Show comparison if available
    const comparisonDiv = document.getElementById('markets-comparison');
    const comparisonTable = document.getElementById('markets-comparison-table');
    if (markets.latest_comparison && markets.latest_comparison.results) {
      comparisonTable.innerHTML = '';
      markets.latest_comparison.results.slice(0, 10).forEach(r => {
        const row = document.createElement('tr');
        const matchClass = r.direction_match ? 'text-green-600' : 'text-red-600';
        row.innerHTML = `
          <td style="padding:6px; font-weight:600;">${r.ticker}</td>
          <td style="padding:6px;">${r.predicted_direction}</td>
          <td style="padding:6px;">${r.actual_direction}</td>
          <td style="padding:6px;" class="${matchClass}">${r.direction_match ? '✓' : '✗'}</td>
          <td style="padding:6px; text-align:right;">${r.error?.toFixed(3) || '—'}</td>
        `;
        comparisonTable.appendChild(row);
      });
      comparisonDiv.style.display = 'block';
    } else {
      comparisonDiv.style.display = 'none';
    }

    loading.style.display = 'none';
    data.style.display = 'block';
  } catch (err) {
    console.error('Markets display error:', err);
    loading.style.display = 'none';
    errorDiv.style.display = 'block';
    errorDiv.textContent = 'Error loading markets data: ' + err.message;
  }
}

export { openMarkets, closeMarkets };