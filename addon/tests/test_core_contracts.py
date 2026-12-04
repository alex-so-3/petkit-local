"""The manufacturer-independent contracts in `petkit_local.core`."""
import pytest

from petkit_local.core.adapters import AdapterHost, DeviceSnapshot, ManufacturerAdapter
from petkit_local.core.capabilities import (
    Access, Capability, Support, is_valid_capability_id,
)
from petkit_local.core.commands import (
    CommandReceipt, CommandRequest, CommandState, can_transition,
)
from petkit_local.core.identity import DeviceIdentity, DeviceRelations
from petkit_local.events.history import DeviceIdentity as HistoryIdentity, event_key

PK = DeviceIdentity("petkit", "100")


# --- identity ---------------------------------------------------------------

def test_identity_is_namespaced_and_validated():
    assert PK.key == "petkit:100" and str(PK) == "petkit:100"
    assert DeviceIdentity("petkit", "100") == PK
    assert DeviceIdentity("petlibro", "100") != PK
    for bad in [("", "1"), ("PetKit", "1"), ("petkit", "")]:
        with pytest.raises(ValueError):
            DeviceIdentity(*bad)


def test_history_keeps_its_identity_and_keys_unchanged():
    """The 2.7.0 history keys are persisted; moving the class must not change them."""
    assert HistoryIdentity is DeviceIdentity
    assert event_key(PK, "e1", 5) == '["petkit","100","uid","e1"]'
    assert event_key(PK, None, 5) == '["petkit","100","row",5]'


def test_relations_default_to_none_and_empty():
    rel = DeviceRelations()
    assert rel.parent is None and rel.children == () and rel.channels == ()
    child = DeviceRelations(parent=PK, channels=("hopper1", "hopper2"))
    assert child.parent == PK


# --- capabilities -----------------------------------------------------------

def test_capability_ids_are_vocabulary_or_namespaced_extensions():
    assert is_valid_capability_id("food.dispense")
    assert is_valid_capability_id("x-petkit.n60.remaining")
    for bad in ("made.up", "x-.thing", "X-petkit.a", "x-petkit", "food dispense"):
        assert not is_valid_capability_id(bad), bad
    with pytest.raises(ValueError):
        Capability("made.up", frozenset({Access.READ}))


def test_a_capability_must_declare_access_and_a_sane_range():
    with pytest.raises(ValueError):
        Capability("food.dispense", frozenset())
    with pytest.raises(ValueError):
        Capability("food.dispense", frozenset({Access.EXECUTE}), minimum=5, maximum=1)
    cap = Capability("food.dispense", frozenset({Access.EXECUTE}), unit="portion",
                     minimum=1, maximum=10, channel="hopper1")
    assert cap.support is Support.UNKNOWN  # never better tested than declared
    assert cap.allows(Access.EXECUTE) and not cap.allows(Access.WRITE)


# --- commands ---------------------------------------------------------------

def test_a_request_freezes_its_arguments_and_knows_when_it_expires():
    req = CommandRequest(PK, "food.dispense", "feed_realtime", {"amount": 1},
                         issued_at=100.0, expires_at=160.0)
    with pytest.raises(TypeError):
        req.arguments["amount"] = 5
    assert not req.is_expired(159.9) and req.is_expired(160.0)
    assert not CommandRequest(PK, "device.timezone", "set", issued_at=1.0).is_expired(1e12)
    with pytest.raises(ValueError):
        CommandRequest(PK, "food.dispense", "feed", issued_at=10.0, expires_at=5.0)
    assert CommandRequest(PK, "food.dispense", "f").request_id != \
        CommandRequest(PK, "food.dispense", "f").request_id


def test_receipts_only_move_along_evidence():
    req = CommandRequest(PK, "food.dispense", "feed_realtime", issued_at=1.0)
    r = CommandReceipt.for_request(req)
    assert r.state is CommandState.REQUESTED
    r.advance(CommandState.QUEUED, at=2.0, transport="heartbeat-queue")
    r.advance(CommandState.SENT, at=3.0)
    r.advance(CommandState.CONFIRMED, at=4.0, detail="feed id echoed")
    assert r.is_terminal
    assert [s for s, _, _ in r.history] == ["requested", "queued", "sent", "confirmed"]
    with pytest.raises(ValueError):
        r.advance(CommandState.FAILED)
    assert r.to_dict()["device"] == "petkit:100"


def test_forbidden_shortcuts():
    S = CommandState
    assert not can_transition(S.REQUESTED, S.CONFIRMED)  # nothing was sent
    assert not can_transition(S.SENT, S.EXPIRED)         # too late to withhold it
    assert not can_transition(S.EXPIRED, S.SENT)         # never delivered late
    assert can_transition(S.QUEUED, S.EXPIRED)
    assert can_transition(S.UNKNOWN, S.CONFIRMED)        # late evidence still counts


# --- adapters ---------------------------------------------------------------

class _Fake:
    def __init__(self, name, log, fail_start=False, fail_stop=False):
        self.manufacturer = name
        self._log, self._fail_start, self._fail_stop = log, fail_start, fail_stop

    async def start(self):
        if self._fail_start:
            raise RuntimeError("boom")
        self._log.append(f"start {self.manufacturer}")

    async def stop(self):
        self._log.append(f"stop {self.manufacturer}")
        if self._fail_stop:
            raise RuntimeError("boom")

    async def list_devices(self):
        return [DeviceSnapshot(DeviceIdentity(self.manufacturer, "1"), model="m")]

    async def execute(self, request):
        return CommandReceipt.for_request(request)

    def capabilities(self, device):
        return []


def test_a_fake_satisfies_the_protocol():
    assert isinstance(_Fake("a", []), ManufacturerAdapter)


async def test_host_starts_in_order_and_stops_in_reverse():
    log = []
    host = AdapterHost([_Fake("a", log), _Fake("b", log, fail_stop=True), _Fake("c", log)])
    await host.start()
    await host.stop()
    assert log == ["start a", "start b", "start c", "stop c", "stop b", "stop a"]
    snaps = await host.list_devices()
    assert [s.identity.manufacturer for s in snaps] == ["a", "b", "c"]
    assert snaps[0].online is None and snaps[0].last_seen is None  # unknown, not offline


async def test_a_failed_start_unwinds_what_started():
    log = []
    host = AdapterHost([_Fake("a", log), _Fake("b", log, fail_start=True), _Fake("c", log)])
    with pytest.raises(RuntimeError):
        await host.start()
    assert log == ["start a", "stop a"]


async def test_host_routes_commands_by_manufacturer_and_rejects_duplicates():
    host = AdapterHost([_Fake("petkit", [])])
    with pytest.raises(ValueError):
        host.register(_Fake("petkit", []))
    receipt = await host.execute(CommandRequest(PK, "food.dispense", "feed"))
    assert receipt.device == PK
    with pytest.raises(LookupError):
        await host.execute(CommandRequest(DeviceIdentity("other", "1"), "food.dispense", "f"))
