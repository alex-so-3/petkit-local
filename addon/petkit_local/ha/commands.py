"""Translate HA entity commands into device commands.

Routing is driven by the entity definition (its `component` and `value_path`),
not by parsing an opaque payload. Every command that should reach the device
returns ``(service_suffix, mqtt_envelope)`` — the caller publishes it to
``/sys/{pk}/{dn}/thing/service/{suffix}`` (or falls back to the heartbeat queue
if the MQTT bridge is down). This matches the reference localkit stack, which
delivers ALL real-time control over MQTT `thing/service/*` topics, not heartbeat.

- **button**  -> a named action (litter start/end, feed, …).
- **switch/number/select** -> a settings write via `property.set`, with an
  optimistic local update so the HA entity reflects it immediately.
- **text** (schedules) -> raw JSON written to device config, served by
  dev_schedule_get / dev_feed_get.

Action codes and envelopes are cross-checked against pypetkitapi `LBCommand`
and localkit `ServiceStart/End/FeedRealtime/PropertySet`.
"""
from __future__ import annotations

import json
import logging
import time

from petkit_local.devices.base import Device, Refused
from petkit_local.devices.state_parsers import record_consumable_reset
from petkit_local.ha.discovery import EntityDef
from petkit_local.http.handlers.feed import _build_latest as _feed_latest
from petkit_local.http.handlers.feed import _compute_next_tick as _feed_next_tick
from petkit_local.manufacturers.petkit.commands import (
    ALL_ACTIONS, CAPABILITY_VALUE_PREFIX, CONSUMABLE_BUTTONS, LOCAL_VALUE_PREFIX,
    PROPERTY_SET_SUFFIX, SURPLUS_CONTROL_TO_STANDARD, Command, make_mqtt_property_set,
    store_setting,
)
from petkit_local.utils.coerce import to_bool, to_float

log = logging.getLogger(__name__)


def _coerce_switch(payload: str) -> int:
    """Coerce an HA switch payload ("ON"/"OFF") to the device's 0/1 form.

    Returns an `int`, not a `bool`: the value goes straight into a
    `property.set` params dict, and the device's settings fields are integers.
    An unrecognised payload is treated as OFF rather than rejected — a switch
    has no third state, so `default=False` reproduces the previous behaviour.
    """
    return int(to_bool(payload, False))


def _coerce_number(payload: str) -> int | float | None:
    """Coerce an HA number/select payload to the numeric form the device wants.

    Deliberately polymorphic: an integral value comes back as an `int` so the
    JSON reaching the device reads `{"volume": 7}` and not `{"volume": 7.0}`.
    A non-integral one stays a `float`.

    Returns:
        None for anything non-numeric — the caller logs and drops the command.
        Infinities and NaN count as non-numeric here, though bare `float()`
        accepts them: they serialise as bare `Infinity`/`NaN`, which is not
        valid JSON, and no setpoint the device understands is non-finite.
    """
    number = to_float(payload, None)
    if number is None:
        return None
    return int(number) if number.is_integer() else number


#: Seconds in a day. A time-of-day setting is `0 <= v < DAY_SECONDS`.
DAY_SECONDS = 24 * 60 * 60


def _coerce_time(payload: str) -> int | None:
    """Coerce HA's `HH:MM:SS` clock to the seconds-since-midnight the device wants.

    HA's MQTT time platform always publishes all three fields, but seconds are
    accepted as optional so a value typed by hand in the web panel — or pasted
    from the app's own `13:00` — is not rejected for a formatting detail.

    Returns:
        None for anything that is not a time, so the caller logs and drops the
        command rather than writing a number to somebody's fountain. `24:00:00`
        is refused too: it is the one value that looks valid, reads as
        `DAY_SECONDS`, and would be a schedule the device can never reach.
    """
    parts = str(payload).strip().split(":")
    if len(parts) not in (2, 3):
        return None
    try:
        hours, minutes = int(parts[0]), int(parts[1])
        seconds = int(parts[2]) if len(parts) == 3 else 0
    except ValueError:
        return None
    if not (0 <= minutes < 60 and 0 <= seconds < 60):
        return None
    total = hours * 3600 + minutes * 60 + seconds
    return total if 0 <= total < DAY_SECONDS else None


def _select_value(entity: EntityDef, payload: str) -> int | float | str | None:
    """Map an HA select LABEL back to the value the device expects.

    HA always sends a label, since that is what it was given as `options` (see
    ha/discovery.py::_select_value_template). The numeric fallback exists for
    an option list that was later renamed while HA still holds the old retained
    command payload, and for anyone publishing a raw value by hand.

    Returns:
        The `option_values` entry for the label, or its index when the entity
        has none; None if the payload is neither a known label nor a number.
    """
    label = str(payload).strip()
    if label in entity.options:
        idx = entity.options.index(label)
        if entity.option_values:
            return entity.option_values[idx]
        return idx
    return _coerce_number(label)


def _within_bounds(entity: EntityDef, value: float) -> bool:
    """True unless `value` breaks a bound the entity actually declared.

    An undeclared bound is not a bound. `min_value`/`max_value` are None until
    an EntityDef names them, and a `number` may legitimately have only one side
    or neither — a range invented here is enforced as a refusal below, so it
    would reject values the device accepts.
    """
    if entity.min_value is not None and value < entity.min_value:
        return False
    return not (entity.max_value is not None and value > entity.max_value)


def _bounds_text(entity: EntityDef) -> str:
    """The range clause of a refusal, worded for the bounds that exist."""
    if entity.min_value is not None and entity.max_value is not None:
        return f"between {entity.min_value} and {entity.max_value}"
    if entity.min_value is not None:
        return f"at least {entity.min_value}"
    return f"at most {entity.max_value}"


def handle_ha_command(device: Device, entity: EntityDef, payload: str) -> Command | None:
    """Route one HA command for `entity`, mutating `device` where it applies.

    Settings writes are applied to `device.config` optimistically BEFORE the
    device confirms anything, so the HA control stops bouncing back to its old
    position while the command is in flight; the device's next property post
    overwrites it either way.

    Returns:
        ``(service_suffix, envelope)`` for the caller to deliver to the device,
        or None when nothing needs to be sent — because the command was handled
        entirely locally (capability toggles, schedule text) or because it
        could not be routed at all (unknown action, uncoercible payload, an
        entity with no settings field). Both are logged; neither raises.
    """
    if entity is None:
        return None

    comp = entity.component

    if comp == "switch" and entity.value_path.startswith(CAPABILITY_VALUE_PREFIX):
        cap = entity.value_path[len(CAPABILITY_VALUE_PREFIX):]
        value = bool(_coerce_switch(payload))
        device.config.setdefault("capabilities", {})[cap] = value
        log.info("Capability %s=%s for device %d (STS is the control point - "
                "takes effect on the next dev_oss_sts_info_new_v2 poll)",
                cap, value, device.petkit_id)
        return None

    if comp == "button":
        # A consumable reset is recorded HERE, not inferred from the device's
        # answer, because for the N50 there will never be one: it has no field
        # in any report and PetKit keeps its replacement date in their own
        # account database. Being the cloud is the point of this add-on, and
        # this is where that has to mean remembering something ourselves. The
        # device command is still sent where one exists -- on the N60 it really
        # does reset the box's own stamp.
        which = CONSUMABLE_BUTTONS.get(entity.key)
        if which:
            ts = record_consumable_reset(device, which)
            log.info("Recorded %s replacement for device %d at %s",
                     which.upper(), device.petkit_id, ts)

        action = ALL_ACTIONS.get(entity.key)
        if not action:
            log.warning("Unknown button action '%s' for device %d", entity.key, device.petkit_id)
            return None
        log.info("Action '%s' for device %d", entity.key, device.petkit_id)
        # Every action takes the device, whether or not it reads it: which
        # field a feed puts its portion in is per model, and a table of
        # zero-argument lambdas is exactly what made that impossible to express.
        return action(device)

    if comp == "text":
        key = entity.value_path
        if not key:
            return None
        try:
            parsed = json.loads(payload)
        except (json.JSONDecodeError, TypeError):
            log.warning("text '%s' payload is not valid JSON - storing raw", entity.key)
            parsed = payload
        device.config[key] = parsed
        log.info("Set config[%s] for device %d", key, device.petkit_id)
        if key == "feed_schedule" and isinstance(parsed, dict):
            # A raw save is current-format by definition — the stamp keeps the
            # one-time minute migration (feed.migrate_minute_schedule) off it.
            parsed["v"] = 2
            device.command_queue.append({"msgType": 1,
                                         "payload": {"feed_get": "1"},
                                         "timestamp": int(time.time())})
            latest = _feed_latest(parsed, time.time())
            wire_groups = [{"re": g.get("re", ""), "it": g.get("it", [])}
                           for g in parsed.get("schedule", [])]
            wire = {
                "schedule": wire_groups,
                "nextTick": _feed_next_tick(latest),
                "latest": latest,
            }
            return (PROPERTY_SET_SUFFIX, make_mqtt_property_set(
                {"feed": json.dumps(wire, separators=(",", ":"))}))
        if key == "schedule" and isinstance(parsed, (dict, list)):
            return (PROPERTY_SET_SUFFIX, make_mqtt_property_set(
                {"schedule": json.dumps(parsed, separators=(",", ":"))}))
        return None

    if comp not in ("switch", "number", "select", "time"):
        return None

    field = entity.setting_field
    if not field:
        log.warning("Entity '%s' has no settings field (value_path=%r)", entity.key, entity.value_path)
        return None

    if entity.value_path.startswith(LOCAL_VALUE_PREFIX):
        value = _coerce_number(payload) if comp != "switch" else _coerce_switch(payload)
        if value is None:
            log.warning("Could not coerce payload %r for entity '%s'", payload, entity.key)
            return None
        if comp == "number" and not _within_bounds(entity, value):
            raise Refused(f"{entity.name} must be {_bounds_text(entity)}")
        device.config.setdefault("local", {})[field] = value
        log.info("Local %s=%s for device %d (no device command)",
                 field, value, device.petkit_id)
        return None

    # `surplus_level` writes a PAIR, not a single field: `surplusControl`
    # carries on/off and level together (0/30/60/80), `surplusStandard`
    # mirrors the level (1/2/3) and is left untouched when switching off —
    # see ha/entities/selects.py::FEEDER_SELECTS.
    if comp == "select" and entity.key == "surplus_level":
        value = _select_value(entity, payload)
        if value is None:
            log.warning("Could not coerce payload %r for entity '%s'", payload, entity.key)
            return None
        store_setting(device, "surplusControl", value)
        params = {"surplusControl": value}
        level = SURPLUS_CONTROL_TO_STANDARD.get(value)
        if level is not None:
            store_setting(device, "surplusStandard", level)
            params["surplusStandard"] = level
        log.info("Setting surplusControl=%s (surplusStandard=%s) for device %d",
                 value, level, device.petkit_id)
        return (PROPERTY_SET_SUFFIX, make_mqtt_property_set(params))

    if comp == "switch":
        value = _coerce_switch(payload)
    elif comp == "number":
        value = _coerce_number(payload)
        # REFUSED, not clamped. `min_value`/`max_value` bound HA's own control
        # and the panel's spinner, but neither binds a raw API call, and the
        # accepted value does not just render: it is stored in
        # `config["settings"]`, which `to_device_info` serves straight back to
        # the device. So an out-of-range number would be pushed to hardware.
        #
        # Clamping would silently write a value nobody asked for, which is the
        # thing this project does not do anywhere else. Refusing leaves the
        # setting as it was and says why.
        if value is not None and not _within_bounds(entity, value):
            log.warning("Refusing %s=%s for device %d: not %s",
                        field, value, device.petkit_id, _bounds_text(entity))
            raise Refused(f"{entity.name} must be {_bounds_text(entity)}")
    elif comp == "time":
        # No range check of its own: `_coerce_time` already refuses anything
        # that is not a time within the day, and `min_value`/`max_value` on a
        # `time` entity mean nothing (HA publishes no bounds for the platform).
        value = _coerce_time(payload)
    else:
        value = _select_value(entity, payload)

    if value is None:
        log.warning("Could not coerce payload %r for entity '%s'", payload, entity.key)
        return None

    store_setting(device, field, value)
    log.info("Setting %s=%s for device %d (optimistic + MQTT)", field, value, device.petkit_id)
    return (PROPERTY_SET_SUFFIX, make_mqtt_property_set({field: value}))
