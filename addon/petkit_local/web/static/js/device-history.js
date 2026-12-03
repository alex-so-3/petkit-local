import { api, esc } from './core.js';
import { onAction, onToggle } from './delegate.js';

const PAGE_SIZE = 50;
let initialized = false;
let offset = 0;
let nextOffset = null;
let activeQuery = null;
let requestNumber = 0;

function localDate(date) {
  const pad = n => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`;
}

async function initialize() {
  if (initialized) return;
  const result = document.getElementById('deviceHistoryResult');
  const devices = await api('devices');
  if (!Array.isArray(devices)) {
    result.textContent = 'Could not load devices: ' + (devices.error || 'unknown error');
    return;
  }
  const select = document.getElementById('deviceHistoryDevice');
  select.innerHTML =
    '<option value="">All devices</option>' +
    devices
      .map(d => `<option value="${esc(d.id)}">${esc(d.name)} (#${esc(d.id)})</option>`)
      .join('');
  const today = new Date();
  document.getElementById('deviceHistoryEnd').value = localDate(today);
  document.getElementById('deviceHistoryStart').value = localDate(
    new Date(today.getFullYear(), today.getMonth(), 1),
  );
  initialized = true;
  await startSearch();
}

async function startSearch() {
  activeQuery = {
    kind: document.getElementById('deviceHistoryKind').value,
    device: document.getElementById('deviceHistoryDevice').value,
    start: document.getElementById('deviceHistoryStart').value,
    end: document.getElementById('deviceHistoryEnd').value,
    type: document.getElementById('deviceHistoryType').value.trim(),
    group: document.getElementById('deviceHistoryGroup').value,
  };
  offset = 0;
  await loadPage();
}

async function loadPage() {
  if (!activeQuery) return;
  const serial = ++requestNumber;
  const result = document.getElementById('deviceHistoryResult');
  const summary = document.getElementById('deviceHistorySummary');
  const prev = document.getElementById('deviceHistoryPrev');
  const next = document.getElementById('deviceHistoryNext');
  prev.disabled = next.disabled = true;
  result.textContent = 'Loading history…';
  const query = new URLSearchParams({ limit: String(PAGE_SIZE), offset: String(offset) });
  for (const key of ['device', 'start', 'end', 'type']) {
    if (activeQuery[key]) query.set(key, activeQuery[key]);
  }
  const summaryQuery = new URLSearchParams({
    device: activeQuery.device,
    start: activeQuery.start,
    end: activeQuery.end,
    group: activeQuery.group,
  });
  const showSummary =
    activeQuery.kind === 'events' && activeQuery.device && activeQuery.start && activeQuery.end;
  const [data, totals] = await Promise.all([
    api('history/' + activeQuery.kind + '?' + query),
    showSummary ? api('history-summary?' + summaryQuery) : Promise.resolve(null),
  ]);
  if (serial !== requestNumber) return;
  if (!showSummary) {
    summary.textContent =
      'Activity totals are available for one device and a date range in Events.';
  } else if (totals.error) {
    summary.textContent = 'Summary unavailable: ' + totals.error;
  } else if (!totals.periods.length) {
    summary.textContent =
      'No qualifying HTTP visit or cleaning reports in this period; coverage is unknown.';
  } else {
    const periods = totals.periods
      .map(
        p =>
          `<tr><td>${esc(p.period)}</td><td>${esc(p.observed_toilet_visits)}</td><td>${esc(p.observed_cleaning_completions)}</td><td>${esc(p.receipt_time_episodes)}</td></tr>`,
      )
      .join('');
    summary.innerHTML = `<p class="sub">Observed numeric HTTP reports, all event types. MQTT reports are not included in totals; coverage is unknown.</p><table><thead><tr><th>Period</th><th>Toilet visits</th><th>Cleaning completions</th><th>Using receipt time</th></tr></thead><tbody>${periods}</tbody></table>`;
  }
  if (data.error) {
    result.textContent = data.error;
    prev.disabled = offset === 0;
    return;
  }
  nextOffset = data.next_offset;
  prev.disabled = offset === 0;
  next.disabled = nextOffset == null;
  if (!data.items.length) {
    result.textContent =
      'No records for these filters. Missing history is not proof of no activity.';
    return;
  }
  const isEvent = activeQuery.kind === 'events';
  const rows = data.items
    .map(item => {
      const ts = isEvent ? item.received_at : item.observed_at;
      const when = ts == null ? 'Unknown' : new Date(ts * 1000).toLocaleString();
      const type = isEvent
        ? `${item.label || 'Event'} (${item.event_type || 'unknown'})`
        : item.reading_type;
      const value = isEvent ? '—' : `${item.value} ${item.unit || ''}`;
      const provenance = isEvent ? 'Report' : item.provenance;
      return `<tr><td>${esc(when)}</td><td>${esc(item.device_type || 'Device')} #${esc(item.device_id)}</td><td>${esc(type)}</td><td>${esc(value)}</td><td>${esc(provenance)}</td><td>${esc(item.source || 'Unknown')}</td></tr>`;
    })
    .join('');
  result.innerHTML = `<p class="sub">Coverage is unknown. Page ${Math.floor(offset / PAGE_SIZE) + 1}; event times are receipt times.</p><table><thead><tr><th>Time</th><th>Device</th><th>Type</th><th>Value</th><th>Provenance</th><th>Source</th></tr></thead><tbody>${rows}</tbody></table>`;
}

onToggle('device-history-open', el => {
  if (el.open) initialize();
});
onAction('device-history-load', startSearch);
onAction('device-history-prev', () => {
  offset = Math.max(0, offset - PAGE_SIZE);
  loadPage();
});
onAction('device-history-next', () => {
  if (nextOffset == null) return;
  offset = nextOffset;
  loadPage();
});
