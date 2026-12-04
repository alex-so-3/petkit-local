"""A command's life, from request to whatever evidence says happened (ADR-0008).

A state is set only from evidence that exists for that device. A broker
publish is `SENT`, not done; a device reply is `ACKNOWLEDGED`, not done; only a
report that shows the effect is `CONFIRMED`. A queued actuator command that
outlives its `expires_at` is `EXPIRED` and is never delivered. Nothing here
retries anything.
"""
from __future__ import annotations

import time
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Any

from petkit_local.core.identity import DeviceIdentity


class CommandState(StrEnum):
    REQUESTED = "requested"        # accepted for processing, nothing sent yet
    REJECTED = "rejected"          # refused before sending (validation, safety)
    QUEUED = "queued"              # waiting for the device to poll for it
    SENT = "sent"                  # handed to the transport; no device evidence
    ACKNOWLEDGED = "acknowledged"  # the device replied to it; effect unproven
    CONFIRMED = "confirmed"        # a device report shows the effect
    FAILED = "failed"              # the device or transport reported failure
    EXPIRED = "expired"            # dropped undelivered after its deadline
    UNKNOWN = "unknown"            # delivered or not, no evidence either way


TERMINAL: frozenset[CommandState] = frozenset({
    CommandState.REJECTED, CommandState.CONFIRMED,
    CommandState.FAILED, CommandState.EXPIRED,
})

_S = CommandState
_TRANSITIONS: Mapping[CommandState, frozenset[CommandState]] = MappingProxyType({
    _S.REQUESTED: frozenset({_S.REJECTED, _S.QUEUED, _S.SENT, _S.FAILED}),
    _S.QUEUED: frozenset({_S.SENT, _S.EXPIRED, _S.FAILED, _S.UNKNOWN}),
    _S.SENT: frozenset({_S.ACKNOWLEDGED, _S.CONFIRMED, _S.FAILED, _S.UNKNOWN}),
    _S.ACKNOWLEDGED: frozenset({_S.CONFIRMED, _S.FAILED, _S.UNKNOWN}),
    # Late evidence may still arrive for a command we had given up on.
    _S.UNKNOWN: frozenset({_S.ACKNOWLEDGED, _S.CONFIRMED, _S.FAILED}),
    _S.REJECTED: frozenset(), _S.CONFIRMED: frozenset(),
    _S.FAILED: frozenset(), _S.EXPIRED: frozenset(),
})


def can_transition(current: CommandState, new: CommandState) -> bool:
    return new in _TRANSITIONS[current]


def new_request_id() -> str:
    return uuid.uuid4().hex


@dataclass(frozen=True)
class CommandRequest:
    """What was asked of which device, and until when it may still be sent.

    `capability` is a `core.capabilities` id; `action` the manufacturer's own
    name for the operation (kept so diagnostics can name what was sent).
    `expires_at` None means it never expires (settings writes, ADR-0008).
    """

    device: DeviceIdentity
    capability: str
    action: str
    arguments: Mapping[str, Any] = field(default_factory=dict)
    request_id: str = field(default_factory=new_request_id)
    issued_at: float = field(default_factory=time.time)
    expires_at: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "arguments", MappingProxyType(dict(self.arguments)))
        if self.expires_at is not None and self.expires_at < self.issued_at:
            raise ValueError("expires_at is before issued_at")

    def is_expired(self, now: float | None = None) -> bool:
        if self.expires_at is None:
            return False
        return (time.time() if now is None else now) >= self.expires_at


@dataclass
class CommandReceipt:
    """The current state of one request, and how it got there."""

    request_id: str
    device: DeviceIdentity
    state: CommandState = CommandState.REQUESTED
    updated_at: float = field(default_factory=time.time)
    transport: str | None = None
    detail: str = ""
    history: list[tuple[CommandState, float, str]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.history:
            self.history.append((self.state, self.updated_at, self.detail))

    @classmethod
    def for_request(cls, request: CommandRequest) -> CommandReceipt:
        return cls(request_id=request.request_id, device=request.device,
                   updated_at=request.issued_at)

    @property
    def is_terminal(self) -> bool:
        return self.state in TERMINAL

    def advance(self, state: CommandState, *, at: float | None = None,
                detail: str = "", transport: str | None = None) -> CommandReceipt:
        """Move to `state`; refuses a transition the evidence model forbids."""
        if state == self.state:
            return self
        if not can_transition(self.state, state):
            raise ValueError(f"illegal command transition {self.state} -> {state}")
        self.state = state
        self.updated_at = time.time() if at is None else at
        if detail:
            self.detail = detail
        if transport is not None:
            self.transport = transport
        self.history.append((state, self.updated_at, detail))
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "request_id": self.request_id, "device": self.device.key,
            "state": str(self.state), "updated_at": self.updated_at,
            "transport": self.transport, "detail": self.detail,
            "history": [{"state": str(s), "at": t, "detail": d}
                        for s, t, d in self.history],
        }
