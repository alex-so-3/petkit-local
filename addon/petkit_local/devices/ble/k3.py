"""K3 accessory readings carried by a parent device's telemetry."""
from __future__ import annotations

from typing import Any


def update_linked_k3(registry: Any, parent_id: int, state: Any) -> Any:
    """Merge only explicitly reported readings into the linked K3."""
    if registry is None or not isinstance(state, dict):
        return None
    accessory = registry.get_linked_k3(parent_id)
    if accessory is None:
        return None
    values = {key: state[key] for key in ('battery', 'liquid') if key in state}
    if not values:
        return None
    accessory.state.setdefault('consumables', {}).update(values)
    registry.mark_dirty()
    return accessory
