// The Live view player — the browser half of the in-panel live view.
//
// The backend half is a same-origin proxy for the streaming subset of go2rtc's
// loopback API (`web/api/stream.py`): `api/webrtc` (WHEP-style SDP exchange),
// `api/frame.jpeg` (single frames). This module owns the watching side: a
// Watch-live button on the device's Camera & media card that opens the panel's
// modal with a <video> — WebRTC first, one-frame-per-second JPEG snapshots as
// the fallback — and the cooldown the device's camera demands.
//
// WHY A MODAL AND NOT AN INLINE <video>: the devices panel is re-rendered
// wholesale through innerHTML on every WS refresh (see devices.js), which
// would destroy a playing MediaStream's element mid-stream. The modal sits
// outside that subtree, so the stream survives refreshes; the card itself only
// carries re-render-safe markup — a button whose state is read back from this
// module's maps at render time.
//
// WHY THE COOLDOWN: go2rtc holds ONE connection to the device however many
// viewers attach, and drops the producer when the last viewer leaves — but the
// device's tserver needs seconds between opens (measured: back-to-back opens
// fail, six seconds apart all succeed; see media/go2rtc.py's docstring). So
// stopping and failing arm a short cooldown during which the button is
// disabled with a countdown, instead of the user watching a connect that
// cannot succeed.
//
// Closing the modal is media.js's business (✕ and backdrop), and this module
// must not reach into its handler table — one name, one handler. The hidden
// class every close path adds is therefore the teardown trigger, watched with
// a MutationObserver, so each path releases the camera and arms the cooldown
// exactly once.

import { BASE, esc, toast } from './core.js';
import { onAction, onSection } from './delegate.js';

//: Six seconds, not the roadmap's five: that is the gap the device's tserver
//: was measured to need (media/go2rtc.py), and a countdown that expires a
//: second early just reproduces the failure the cooldown exists to prevent.
const COOLDOWN_MS = 6000;
//: Wait for our ICE candidates to finish gathering before the POST, so the
//: offer go2rtc answers carries them all. Bounded: a browser that never
//: completes gathering still gets answered against partial candidates.
const GATHER_TIMEOUT_MS = 2500;
//: Snapshot cadence. One frame per second already reads as motion; faster
//: mostly burns the device's camera budget.
const SNAP_INTERVAL_MS = 1000;
const SNAP_MAX_FAILURES = 3;
const IDLE_NOTE = 'The camera wakes only while you watch — it goes back to sleep when you stop.';

const SESSIONS = new Map(); // device id -> live session
const COOLDOWN_UNTIL = new Map(); // device id -> epoch ms
let cooldownTicker = null;

const sleep = ms => new Promise(res => setTimeout(res, ms));

function setStatus(id, text) {
  const el = document.querySelector(`[data-live="${CSS.escape(id)}"] .live-status`);
  if (el) el.textContent = text;
}

function setMode(id, text) {
  const el = document.querySelector(`[data-live="${CSS.escape(id)}"] .live-mode`);
  if (el) el.textContent = text;
}

function stopSession(id, { cooldown = true } = {}) {
  const s = SESSIONS.get(id);
  if (!s) return;
  SESSIONS.delete(id);
  clearInterval(s.timer);
  if (s.pc) {
    try {
      s.pc.ontrack = null;
      s.pc.onconnectionstatechange = null;
      s.pc.close();
    } catch (_) {
      // close() on an already-closed peer is the only thing this can throw
    }
  }
  if (s.img && s.img.src.startsWith('blob:')) URL.revokeObjectURL(s.img.src);
  if (cooldown) armCooldown(id);
}

function armCooldown(id) {
  COOLDOWN_UNTIL.set(String(id), Date.now() + COOLDOWN_MS);
  if (!cooldownTicker) cooldownTicker = setInterval(tickCooldown, 250);
  tickCooldown();
}

function tickCooldown() {
  const now = Date.now();
  for (const [id, until] of [...COOLDOWN_UNTIL]) {
    const btn = document.querySelector(`[data-action="live-open"][data-id="${CSS.escape(id)}"]`);
    const note = btn && btn.parentElement ? btn.parentElement.querySelector('.live-note') : null;
    if (until <= now) {
      COOLDOWN_UNTIL.delete(id);
      if (btn) {
        btn.disabled = false;
        btn.textContent = '▶ Watch live';
      }
      if (note) note.textContent = IDLE_NOTE;
    } else if (btn) {
      btn.disabled = true;
      btn.textContent = `Wait ${Math.ceil((until - now) / 1000)} s`;
      if (note) note.textContent = 'The camera needs a few seconds between connections.';
    }
  }
  if (!COOLDOWN_UNTIL.size) {
    clearInterval(cooldownTicker);
    cooldownTicker = null;
  }
}

function fail(session, msg) {
  if (SESSIONS.get(session.id) !== session) return;
  // The modal stays open with the error in it: the toast is gone in three
  // seconds, the status line is not, and "what just happened" is exactly
  // what someone who pressed Play wants to read.
  setStatus(session.id, 'Live view failed: ' + msg);
  setMode(session.id, '');
  toast('Live view: ' + msg);
  stopSession(session.id);
}

// The same two statements media.js's own close-modal runs. Duplicated rather
// than reached through it because the delegation table holds ONE handler per
// name and 'close-modal' belongs to media.js; the observer at the bottom of
// this file makes the duplication safe — teardown rides on the hidden class,
// whichever path added it.
function hideModal() {
  document.getElementById('mediaModal').classList.add('hidden');
  document.getElementById('modalBody').innerHTML = '';
}

async function startWebRTC(session, id, video) {
  let iceServers = [];
  try {
    const r = await fetch(BASE + 'api/turn');
    if (r.ok) iceServers = (await r.json()).iceServers || [];
  } catch (_) {
    // TURN is the off-LAN relay and usually unconfigured; LAN-direct is fine.
  }
  const pc = new RTCPeerConnection({ iceServers });
  session.pc = pc;
  pc.addTransceiver('video', { direction: 'recvonly' });
  pc.addTransceiver('audio', { direction: 'recvonly' });
  pc.ontrack = ev => {
    if (!video.srcObject) video.srcObject = new MediaStream();
    video.srcObject.addTrack(ev.track);
    video.play().catch(() => {});
    if (session.mode !== 'webrtc') {
      session.mode = 'webrtc';
      setStatus(id, 'Live · WebRTC');
      setMode(id, iceServers.length ? 'relayed via TURN' : 'LAN direct');
      const mute = document.querySelector(
        `[data-live="${CSS.escape(id)}"] [data-action="live-mute"]`,
      );
      if (mute) mute.hidden = false;
    }
  };
  pc.onconnectionstatechange = () => {
    // A connection that was live and then died is a failure worth saying out
    // loud; one that never connected is caught by the no-media timeout below.
    if (session.mode === 'webrtc' && ['failed', 'closed'].includes(pc.connectionState)) {
      fail(session, 'WebRTC connection lost');
    }
  };
  const offer = await pc.createOffer();
  await pc.setLocalDescription(offer);
  await Promise.race([
    new Promise(res => {
      if (pc.iceGatheringState === 'complete') return res();
      pc.addEventListener('icegatheringstatechange', () => {
        if (pc.iceGatheringState === 'complete') res();
      });
    }),
    sleep(GATHER_TIMEOUT_MS),
  ]);
  const resp = await fetch(`${BASE}api/stream/api/webrtc?src=${encodeURIComponent(id)}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/sdp' },
    body: pc.localDescription.sdp,
  });
  if (!resp.ok) throw new Error('go2rtc WebRTC: HTTP ' + resp.status);
  await pc.setRemoteDescription({ type: 'answer', sdp: await resp.text() });
  // An answer is not a stream: bound the wait for the first track, or a
  // go2rtc that accepted the offer but has no producer would hang on
  // "Connecting…" forever instead of falling back.
  await sleep(3000);
  if (session.mode !== 'webrtc') throw new Error('no media after the offer');
}

async function startSnapshots(session, id, body) {
  const stage = body.querySelector('.live-stage');
  if (!stage) throw new Error('the modal was closed mid-connect');
  stage.innerHTML = '<img class="live-video" alt="live snapshot">';
  session.img = stage.querySelector('img');
  session.mode = 'snap';
  setStatus(id, 'Snapshot mode · ~1 fps');
  setMode(id, 'WebRTC unavailable — snapshots through the stream proxy');
  const base = `${BASE}api/stream/api/frame.jpeg?src=${encodeURIComponent(id)}`;
  const tick = async () => {
    if (SESSIONS.get(id) !== session) return;
    try {
      const r = await fetch(`${base}&t=${Date.now()}`, { cache: 'no-store' });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      const url = URL.createObjectURL(await r.blob());
      const old = session.img.src;
      session.img.src = url;
      if (old.startsWith('blob:')) URL.revokeObjectURL(old);
      session.fails = 0;
    } catch (_) {
      if (++session.fails >= SNAP_MAX_FAILURES) fail(session, 'camera stream unreachable');
    }
  };
  session.timer = setInterval(tick, SNAP_INTERVAL_MS);
  await tick();
}

// The card's Watch-live control. Registered as a SECTION so devices.js can
// drop it into the Camera & media card without importing this module — the
// dependency stays one-way, the same contract schedules.js uses.
onSection('live', d => {
  if (!d || !d.streams || !d.streams.rtsp) return '';
  const id = String(d.id);
  const until = COOLDOWN_UNTIL.get(id) || 0;
  const cooling = until > Date.now();
  return `<div class="live-bar">
    <button class="act" data-action="live-open" data-id="${esc(id)}" data-name="${esc(d.name || '')}"${cooling ? ' disabled' : ''}>${
      cooling ? `Wait ${Math.ceil((until - Date.now()) / 1000)} s` : '▶ Watch live'
    }</button>
    <span class="live-note mut">${cooling ? 'The camera needs a few seconds between connections.' : IDLE_NOTE}</span>
  </div>`;
});

onAction('live-open', async el => {
  const id = el.dataset.id;
  const until = COOLDOWN_UNTIL.get(id) || 0;
  if (until > Date.now()) {
    toast(`The camera is still waking up — wait ${Math.ceil((until - Date.now()) / 1000)} s`);
    return;
  }
  // A new viewer replacing an old one releases the old one's camera, and that
  // release is a producer drop — so it earns the cooldown like any other stop.
  for (const sid of [...SESSIONS.keys()]) stopSession(sid);
  const body = document.getElementById('modalBody');
  body.innerHTML = `<div class="live-wrap" data-live="${esc(id)}">
    <h3>Live — ${esc(el.dataset.name || id)}</h3>
    <div class="live-stage"><video class="live-video" autoplay playsinline muted></video></div>
    <div class="row" style="margin-top:8px">
      <button class="act" data-action="live-stop">Stop</button>
      <button class="mini" data-action="live-mute" hidden>🔊 Unmute</button>
      <span class="live-status mut">Connecting…</span>
      <span class="grow"></span>
      <span class="live-mode mut"></span>
    </div>
    <p class="sub">WebRTC through go2rtc, sub-second; when WebRTC is unreachable
    this falls back to one-frame-per-second snapshots. The device tolerates a
    single camera connection and needs seconds between opens, so stopping arms
    a short cooldown.</p>
  </div>`;
  document.getElementById('mediaModal').classList.remove('hidden');
  const session = { id, pc: null, img: null, timer: null, mode: '', fails: 0 };
  SESSIONS.set(id, session);
  const video = body.querySelector('video');
  try {
    await startWebRTC(session, id, video);
  } catch (e) {
    if (SESSIONS.get(id) !== session) return; // closed or replaced mid-connect
    try {
      await startSnapshots(session, id, body);
    } catch (e2) {
      fail(session, (e2 && e2.message) || String(e2));
    }
  }
});

onAction('live-stop', () => {
  // No direct teardown here: hiding the modal is the signal, and the observer
  // below runs the teardown (with the cooldown) for EVERY close path alike.
  hideModal();
});

onAction('live-mute', el => {
  const wrap = el.closest('[data-live]');
  const video = wrap && wrap.querySelector('video');
  if (!video) return;
  video.muted = !video.muted;
  el.textContent = video.muted ? '🔊 Unmute' : '🔇 Mute';
});

// The teardown trigger for every close path this module does not own: ✕ and
// backdrop both route through media.js's closeModal, which adds `hidden`.
const modal = document.getElementById('mediaModal');
if (modal) {
  new MutationObserver(() => {
    if (!modal.classList.contains('hidden')) return;
    for (const sid of [...SESSIONS.keys()]) stopSession(sid);
  }).observe(modal, { attributes: true, attributeFilter: ['class'] });
}
