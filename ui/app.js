// State
const state = {
  prices: {},
  prevPrices: {},
  positions: [],
  strategies: [],
  signals: [],
  pnlSeries: [],
};

// --- WebSocket ---
let ws;
function connectWS() {
  ws = new WebSocket(`ws://${location.host}/ws`);

  ws.onopen = () => {
    setStatus(true);
    // Keep-alive ping every 20s
    setInterval(() => ws.readyState === 1 && ws.send("ping"), 20000);
  };

  ws.onclose = () => {
    setStatus(false);
    setTimeout(connectWS, 3000);
  };

  ws.onmessage = (evt) => {
    const msg = JSON.parse(evt.data);
    switch (msg.type) {
      case "snapshot":
        state.prices = msg.data.prices || {};
        state.positions = msg.data.positions || [];
        state.strategies = msg.data.strategies || [];
        renderAll();
        break;
      case "prices":
        state.prevPrices = { ...state.prices };
        state.prices = { ...state.prices, ...msg.data };
        renderPrices();
        renderPositions();
        updateSummary();
        break;
      case "positions":
        state.positions = msg.data;
        renderPositions();
        updateSummary();
        break;
      case "signal":
        state.signals.unshift(msg.data);
        renderSignals();
        break;
      case "position_opened":
        fetchPositions();
        break;
      case "position_closed":
        fetchPositions();
        fetchPerformance();
        fetchTrades();
        break;
    }
  };
}

function setStatus(connected) {
  document.getElementById("status-dot").className = connected ? "connected" : "";
  document.getElementById("status-text").textContent = connected ? "Connected to IBKR" : "Disconnected — reconnecting...";
}

// --- Fetchers ---
async function fetchPositions() {
  const res = await fetch("/api/positions");
  state.positions = await res.json();
  renderPositions();
  updateSummary();
}

async function fetchStrategies() {
  const res = await fetch("/api/strategies");
  state.strategies = await res.json();
  renderStrategies();
}

async function fetchPerformance() {
  const res = await fetch("/api/performance");
  const data = await res.json();
  renderPerformance(data);
}

async function fetchTrades() {
  const res = await fetch("/api/trades?limit=100");
  const trades = await res.json();
  renderTrades(trades);
}

async function fetchSignals() {
  const res = await fetch("/api/signals");
  state.signals = await res.json();
  renderSignals();
}

// --- Render functions ---
function renderAll() {
  renderPrices();
  renderPositions();
  renderStrategies();
  updateSummary();
  fetchSignals();
}

function fmt(n, decimals = 2) {
  if (n === undefined || n === null) return "—";
  return Number(n).toFixed(decimals);
}

function pnlClass(n) {
  return n > 0 ? "up" : n < 0 ? "down" : "neutral";
}

function renderPrices() {
  const tbody = document.getElementById("prices-tbody");
  const syms = Object.keys(state.prices);
  if (!syms.length) return;

  const openBySymbol = {};
  state.positions.forEach(p => {
    openBySymbol[p.symbol] = (openBySymbol[p.symbol] || 0) + 1;
  });

  tbody.innerHTML = syms.map(sym => {
    const price = state.prices[sym];
    const prev = state.prevPrices[sym] || price;
    const change = prev ? ((price - prev) / prev * 100) : 0;
    const cls = change > 0 ? "up" : change < 0 ? "down" : "neutral";
    const sign = change > 0 ? "+" : "";
    const pos = openBySymbol[sym];
    const posBadge = pos ? `<span class="badge badge-green">${pos} open</span>` : "—";
    return `<tr>
      <td><b>${sym}</b></td>
      <td>$${fmt(price)}</td>
      <td class="${cls}">${sign}${fmt(change)}%</td>
      <td>${posBadge}</td>
    </tr>`;
  }).join("");
}

function renderPositions() {
  const tbody = document.getElementById("positions-tbody");
  if (!state.positions.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="empty-state">No open positions</td></tr>`;
    return;
  }
  tbody.innerHTML = state.positions.map(p => {
    const cls = pnlClass(p.unrealized_pnl);
    return `<tr>
      <td><b>${p.symbol}</b></td>
      <td>${p.side === "BUY" ? '<span class="badge badge-green">BUY</span>' : '<span class="badge badge-red">SELL</span>'}</td>
      <td>${p.quantity}</td>
      <td>$${fmt(p.entry_price)}</td>
      <td>$${fmt(p.current_price)}</td>
      <td class="${cls}">$${fmt(p.unrealized_pnl)} (${fmt(p.pnl_pct)}%)</td>
    </tr>`;
  }).join("");
}

function renderStrategies() {
  const tbody = document.getElementById("strategies-tbody");
  if (!state.strategies.length) {
    tbody.innerHTML = `<tr><td colspan="8" class="empty-state">No strategies loaded</td></tr>`;
    return;
  }
  tbody.innerHTML = state.strategies.map(s => `<tr>
    <td><b>${s.name}</b><br><small style="color:var(--muted)">${s.description || ""}</small></td>
    <td>${s.timeframe}</td>
    <td>${s.entry_side}</td>
    <td class="up">+${s.tp_pct}%</td>
    <td class="down">-${s.sl_pct}%</td>
    <td>$${fmt(s.max_position_value, 0)}</td>
    <td>${s.enabled
      ? '<span class="badge badge-green">Active</span>'
      : '<span class="badge badge-gray">Disabled</span>'}</td>
    <td><button class="toggle-btn" onclick="toggleStrategy('${s.name}')">${s.enabled ? "Disable" : "Enable"}</button></td>
  </tr>`).join("");
}

function renderSignals() {
  const el = document.getElementById("signals-log");
  if (!state.signals.length) {
    el.innerHTML = `<div class="empty-state">No signals yet</div>`;
    return;
  }
  el.innerHTML = state.signals.slice(0, 30).map(s => {
    const t = new Date(s.time).toLocaleTimeString();
    const cls = s.side === "BUY" ? "up" : "down";
    return `<div class="signal-item">
      <span class="signal-time">${t}</span>
      <span class="signal-symbol">${s.symbol}</span>
      <span class="${cls}">${s.side}</span>
      <span>@ $${fmt(s.price)}</span>
      <span style="color:var(--muted)">${s.strategy}</span>
    </div>`;
  }).join("");
}

let pnlChart;
function renderPerformance(data) {
  const overall = data.overall || {};
  const byStrategy = data.by_strategy || {};

  const stats = document.getElementById("perf-stats");
  stats.innerHTML = [
    { label: "Total Trades", value: overall.total_trades || 0 },
    { label: "Win Rate", value: (overall.win_rate || 0) + "%", cls: overall.win_rate >= 50 ? "up" : "down" },
    { label: "Total P&L", value: "$" + fmt(overall.total_pnl || 0), cls: pnlClass(overall.total_pnl) },
    { label: "Max Drawdown", value: "$" + fmt(overall.max_drawdown || 0), cls: "down" },
  ].map(s => `<div class="stat-card">
    <div class="value ${s.cls || ""}">${s.value}</div>
    <div class="label">${s.label}</div>
  </div>`).join("");

  // Equity curve
  const series = overall.pnl_series || [];
  const cumulative = series.reduce((acc, v) => {
    acc.push((acc[acc.length - 1] || 0) + v);
    return acc;
  }, []);

  if (pnlChart) pnlChart.destroy();
  const ctx = document.getElementById("pnl-chart").getContext("2d");
  pnlChart = new Chart(ctx, {
    type: "line",
    data: {
      labels: cumulative.map((_, i) => `Trade ${i + 1}`),
      datasets: [{
        label: "Cumulative P&L",
        data: cumulative,
        borderColor: cumulative[cumulative.length - 1] >= 0 ? "#3fb950" : "#f85149",
        backgroundColor: "transparent",
        borderWidth: 2,
        pointRadius: 3,
        tension: 0.3,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { color: "#7d8590" }, grid: { color: "#21262d" } },
        y: { ticks: { color: "#7d8590" }, grid: { color: "#21262d" } },
      },
    },
  });

  // Per-strategy table
  const tbody = document.getElementById("strategy-perf-tbody");
  const entries = Object.entries(byStrategy);
  if (!entries.length) {
    tbody.innerHTML = `<tr><td colspan="6" class="empty-state">No closed trades yet</td></tr>`;
    return;
  }
  tbody.innerHTML = entries.map(([name, s]) => `<tr>
    <td>${name}</td>
    <td>${s.total_trades}</td>
    <td class="${s.win_rate >= 50 ? "up" : "down"}">${s.win_rate}%</td>
    <td class="${pnlClass(s.total_pnl)}">$${fmt(s.total_pnl)}</td>
    <td class="up">$${fmt(s.avg_win)}</td>
    <td class="down">$${fmt(s.avg_loss)}</td>
  </tr>`).join("");
}

function renderTrades(trades) {
  const tbody = document.getElementById("trades-tbody");
  if (!trades.length) {
    tbody.innerHTML = `<tr><td colspan="9" class="empty-state">No trades yet</td></tr>`;
    return;
  }
  tbody.innerHTML = trades.map(t => {
    const time = new Date(t.exit_time).toLocaleString();
    const cls = pnlClass(t.pnl);
    return `<tr>
      <td>${time}</td>
      <td><b>${t.symbol}</b></td>
      <td>${t.strategy}</td>
      <td>${t.side}</td>
      <td>${t.quantity}</td>
      <td>$${fmt(t.entry_price)}</td>
      <td>$${fmt(t.exit_price)}</td>
      <td class="${cls}">$${fmt(t.pnl)} (${fmt(t.pnl_pct)}%)</td>
      <td><span class="badge ${t.exit_reason === "take_profit" ? "badge-green" : t.exit_reason === "stop_loss" ? "badge-red" : "badge-gray"}">${t.exit_reason}</span></td>
    </tr>`;
  }).join("");
}

function updateSummary() {
  const unrealized = state.positions.reduce((s, p) => s + (p.unrealized_pnl || 0), 0);
  const uEl = document.getElementById("unrealized-pnl");
  uEl.textContent = "$" + fmt(unrealized);
  uEl.className = "value " + pnlClass(unrealized);

  document.getElementById("open-count").textContent = state.positions.length;

  // Realized from /api/portfolio/summary (fetched on demand)
}

// --- Actions ---
async function toggleStrategy(name) {
  await fetch(`/api/strategies/${encodeURIComponent(name)}/toggle`, { method: "POST" });
  await fetchStrategies();
}

// --- Tab switching ---
function switchTab(name, btn) {
  document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
  document.querySelectorAll("nav button").forEach(b => b.classList.remove("active"));
  document.getElementById("tab-" + name).classList.add("active");
  btn.classList.add("active");

  // Lazy-load tab data
  if (name === "strategies") fetchStrategies();
  if (name === "performance") fetchPerformance();
  if (name === "trades") fetchTrades();
}

// --- Init ---
connectWS();

// Poll portfolio summary every 5s
setInterval(async () => {
  const res = await fetch("/api/portfolio/summary");
  const data = await res.json();
  const rEl = document.getElementById("realized-pnl");
  if (rEl) {
    rEl.textContent = "$" + fmt(data.realized_pnl);
    rEl.className = "value " + pnlClass(data.realized_pnl);
  }
}, 5000);
