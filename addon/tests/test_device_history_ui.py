"""Exercise the device-history controls and paging against a stubbed API."""
import shutil
import subprocess
from pathlib import Path

import pytest

MODULE = (Path(__file__).resolve().parents[1] /
          "petkit_local/web/static/js/device-history.js")


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_history_controls_filter_page_and_escape_device_data(tmp_path):
    harness = tmp_path / "history.mjs"
    harness.write_text("""
const listeners = {};
const elements = {};
function el(id) { return elements[id] ||= {value: '', innerHTML: '', textContent: '', disabled: false}; }
el('deviceHistoryKind').value = 'events';
el('deviceHistoryGroup').value = 'day';
globalThis.document = {
  addEventListener: (name, handler) => { listeners[name] = handler; },
  getElementById: el,
};
globalThis.location = {pathname: '/'};
const requests = [];
globalThis.fetch = async url => {
  requests.push(url);
  const parsed = new URL(url, 'http://example.test');
  let result;
  if (parsed.pathname.endsWith('/devices')) result = [{id: 1, name: '<cat>'}];
  else if (parsed.pathname.endsWith('/history-summary')) result = {periods: [{
    period: '2026-11-30', observed_toilet_visits: 1, observed_cleaning_completions: 2,
    receipt_time_episodes: 1}]};
  else if (parsed.pathname.endsWith('/history/readings')) result = {items: [{
    observed_at: 1800000000, device_id: 1, device_type: 't5', reading_type: 'litter.level',
    value: 40, unit: '%', provenance: 'reported', source: 'mqtt'}], next_offset: null};
  else result = {items: [{received_at: 1800000000, device_id: 1,
    device_type: 't5', event_type: '10', label: '<visit>', source: 'http'}],
    next_offset: parsed.searchParams.get('offset') === '0' ? 50 : null};
  return {ok: true, json: async () => result};
};
await import(MODULE_URL);
const flush = async () => { for (let i=0; i<5; i++) await new Promise(setImmediate); };
function trigger(name, key, value, extra = {}) {
  listeners[name]({target: {closest: () => ({dataset: {[key]: value}, ...extra})}});
}
trigger('toggle', 'toggle', 'device-history-open', {open: true});
await flush();
if (!el('deviceHistoryDevice').innerHTML.includes('&lt;cat&gt;')) throw Error('device not escaped');
if (!el('deviceHistoryResult').innerHTML.includes('&lt;visit&gt;')) throw Error('event not escaped');
if (el('deviceHistoryNext').disabled) throw Error('next page unavailable');
trigger('click', 'action', 'device-history-next');
await flush();
if (!requests.at(-1).includes('offset=50') || !el('deviceHistoryNext').disabled)
  throw Error('pagination failed');
el('deviceHistoryDevice').value = '1';
trigger('click', 'action', 'device-history-load');
await flush();
if (!el('deviceHistorySummary').innerHTML.includes('2026-11-30')) throw Error('summary not shown');
el('deviceHistoryKind').value = 'readings';
el('deviceHistoryType').value = 'litter.level';
trigger('click', 'action', 'device-history-load');
await flush();
if (!requests.at(-1).includes('type=litter.level') || !requests.at(-1).includes('device=1'))
  throw Error('filters not sent');
if (!el('deviceHistoryResult').innerHTML.includes('40 %')) throw Error('reading not shown');
console.log('HISTORY_OK');
""".replace("MODULE_URL", repr(MODULE.as_uri())))
    result = subprocess.run(["node", str(harness)], capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr
    assert "HISTORY_OK" in result.stdout
