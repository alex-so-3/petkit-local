import { api, esc } from './core.js';
import { onAction, onToggle } from './delegate.js';

let initialized = false;
const dateString = d => {
  const pad = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
};

async function initialize() {
  if (initialized) return;
  const result = document.getElementById('feedingHistoryResult');
  const devices = await api('devices');
  if (!Array.isArray(devices)) {
    result.textContent = 'Could not load feeders: ' + (devices.error || 'unknown error');
    return;
  }
  const select = document.getElementById('historyDevice');
  const feeders = devices.filter(d => String(d.type).toLowerCase() === 'd4s');
  select.innerHTML = feeders
    .map(d => `<option value="${esc(d.id)}">${esc(d.name)} (#${esc(d.id)})</option>`)
    .join('');
  if (!feeders.length) {
    result.textContent = 'No D4S feeder is registered.';
    return;
  }
  const today = new Date();
  document.getElementById('historyEnd').value = dateString(today);
  document.getElementById('historyStart').value = dateString(
    new Date(today.getFullYear(), today.getMonth(), 1),
  );
  initialized = true;
  await loadHistory();
}

async function loadHistory() {
  const result = document.getElementById('feedingHistoryResult');
  const params = new URLSearchParams({
    device: document.getElementById('historyDevice').value,
    start: document.getElementById('historyStart').value,
    end: document.getElementById('historyEnd').value,
    group: document.getElementById('historyGroup').value,
  });
  result.textContent = 'Loading history…';
  const history = await api('feeding-history?' + params);
  if (history.error) {
    result.textContent = history.error;
    return;
  }
  if (!history.periods.length) {
    result.textContent =
      'No feeding completions were recorded for this period. Missing history is not proof of no feeds.';
    return;
  }
  const quantity = value => (value == null ? 'Unknown' : esc(value));
  result.innerHTML = `<p class="sub">Coverage is unknown; older or offline events may be missing. Manual feeds require a matching locally issued command ID.</p>
    <table><thead><tr><th>Period</th><th>Dispenses observed</th><th>Hopper 1 portions</th><th>Hopper 2 portions</th><th>Manual</th><th>Origin unknown</th></tr></thead><tbody>${history.periods.map(p => `<tr><td>${esc(p.period)}</td><td>${esc(p.dispenses)}</td><td>${quantity(p.hopper1_portions)}</td><td>${quantity(p.hopper2_portions)}</td><td>${esc(p.origin_manual)}</td><td>${esc(p.origin_unknown)}</td></tr>`).join('')}</tbody></table>`;
}

onToggle('feeding-history-open', el => {
  if (el.open) initialize();
});
onAction('feeding-history-load', loadHistory);
