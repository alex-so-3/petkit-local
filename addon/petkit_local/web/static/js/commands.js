import { api, toast } from './core.js';
import { onAction, onChange } from './delegate.js';
import { PENDING_EDITS, editKey } from './entities.js';
import { loadDevices, scheduleRefresh, scheduleDetail } from './devices.js';

onChange('set-entity-switch', el =>
  setEntity(
    Number(el.dataset.id),
    el.dataset.key,
    el.checked ? 'ON' : 'OFF',
    null,
    el.dataset.kind,
  ),
);
onChange('set-entity-select', el =>
  setEntity(Number(el.dataset.id), el.dataset.key, el.value, null, el.dataset.kind),
);
onAction('set-entity-time', el => {
  const input = el.closest('.cn').querySelector('input');
  if (!input.value) return toast('Pick a time first');
  // Sent verbatim. The server parses it, and it is the only place that decides
  // what a valid time is — the browser's own picker is not the authority.
  setEntity(Number(el.dataset.id), el.dataset.key, input.value, null, el.dataset.kind);
});
onAction('set-entity-number', el => {
  const input = el.closest('.cn').querySelector('input');
  const v = Number(input.value);
  const min = Number(input.min),
    max = Number(input.max);
  // The min/max attributes only bound the spinner and the browser's own
  // validity flag; nothing stops a typed value going straight through. Out of
  // range is refused here rather than clamped, because a silently different
  // number is worse than being told no -- and the server refuses it too, since
  // the panel is not the only way in.
  if (input.value === '' || Number.isNaN(v)) return toast('Enter a number');
  if (v < min || v > max) return toast(`Must be between ${min} and ${max}`);
  setEntity(
    Number(el.dataset.id),
    el.dataset.key,
    input.value,
    () => {
      PENDING_EDITS.delete(editKey(el.dataset.id, el.dataset.key));
      input.classList.remove('dirty');
    },
    el.dataset.kind,
  );
});

onAction('send-action', el =>
  sendAction(
    el,
    Number(el.dataset.id),
    el.dataset.key,
    el.dataset.destructive === '1',
    el.dataset.name,
    el.dataset.prompt,
  ),
);
async function sendAction(el, id, action, destructive, name, prompt) {
  if (
    action === 'finish_litter_calibration' &&
    !confirm(
      'Fill litter to the MAX line, double-press OK on the device, and wait for leveling to finish. Confirm the current litter level as full?',
    )
  )
    return;
  if (destructive && !confirm(prompt || 'Send "' + name + '" to the device?')) return;
  post(id, { action }, r => {
    const msg = r.ok
      ? r.delivered === 'mqtt'
        ? 'Sent over MQTT'
        : 'Queued — delivers on next heartbeat (~10s)'
      : 'Error: ' + r.error;
    // Found by walking up from the button that was pressed, not by a global id:
    // with a panel per device those ids would collide, and every device's
    // result would land in the first panel's slot.
    const card = el.closest('.card');
    const o = card && card.querySelector('.cmd-out');
    if (o) o.textContent = msg;
    toast(msg);
  });
}
async function setEntity(id, key, value, onAccepted, kind) {
  // A BLE accessory no longer echoes writes — its ACK proves nothing, so only
  // its next status counts. Until that read lands the control would snap back
  // to the old value on the next repaint and read as a failed write, so the
  // choice is held as pending (marked dirty) and `controlRow` drops it when
  // the device reports it, or refuses it. Real devices still get the server's
  // optimistic state, so they need none of this.
  const hold = kind === 'ble';
  if (hold) PENDING_EDITS.set(editKey(id, key), value);
  post(
    id,
    { entity: key, value },
    r => {
      if (r.ok) {
        if (onAccepted) onAccepted();
      } else if (hold) {
        PENDING_EDITS.delete(editKey(id, key));
      }
      toast(
        r.ok
          ? r.delivered === 'mqtt'
            ? 'Updated (MQTT)'
            : r.delivered === 'local'
              ? 'Saved'
              : r.delivered === 'ble'
                ? 'Sent over Bluetooth'
                : 'Queued for heartbeat'
          : 'Error: ' + r.error,
      );
    },
    kind,
  );
}
// A `button` entity, as opposed to a device ACTION (`send-action`). The two
// look identical on screen and are different things underneath: an action is
// looked up in `ALL_ACTIONS` and posted as `{action}`, while a button entity is
// one of the device's own entities and is posted as `{entity}` like every other
// control. A BLE accessory only has the second kind.
onAction('press-entity', el =>
  setEntity(Number(el.dataset.id), el.dataset.key, '', null, el.dataset.kind),
);
onAction('send-raw', el => sendRaw(el, Number(el.dataset.id)));
async function sendRaw(el, id) {
  const box = el.closest('details');
  const ta = box && box.querySelector('.cmd-raw');
  let b;
  try {
    b = JSON.parse(ta.value);
  } catch (e) {
    return toast('Invalid JSON');
  }
  post(id, b, r => toast(r.ok ? 'Sent via ' + r.delivered : 'Error: ' + r.error));
}
async function post(id, body, cb, kind) {
  // A BLE accessory has its own route: it is reachable only while its parent
  // is on MQTT, so there is no heartbeat queue to fall back to and the server
  // answers 409 rather than pretending to have queued something.
  const path = kind === 'ble' ? 'ble/' + id + '/command' : 'devices/' + id + '/command';
  const r = await api(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (cb) cb(r);
  if (kind === 'ble') {
    if (r && r.error) toast('Error: ' + r.error);
    loadDevices();
    return;
  }
  // reflect optimistic changes + queue count
  scheduleRefresh();
  scheduleDetail(id);
}

export { setEntity };
