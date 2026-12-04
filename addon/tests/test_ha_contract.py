"""The Home Assistant contract and the integration boundary (ADR-0006, ADR-0009).

1. Every discovery config this add-on publishes -- topic, unique id, name,
   `value_template`, everything -- is pinned by a SHA-256 per topic. Entity
   keys are user state: a refactor must not move a single byte of them. A
   DELIBERATE change regenerates the fixture and says why in its commit:

       cd addon && python -m tests._ha_golden > tests/fixtures/ha_discovery_golden.json

2. Transports and the panel API may import `ha.*` only where the HA entity
   catalogue is still the shared settings vocabulary. That list is pinned here
   and may only shrink.
"""
import ast
import json
from pathlib import Path

from tests._ha_golden import digests, render

ADDON = Path(__file__).resolve().parents[1]
FIXTURE = ADDON / "tests" / "fixtures" / "ha_discovery_golden.json"
PACKAGE = ADDON / "petkit_local"


async def test_discovery_is_byte_identical_to_the_pinned_contract():
    expected = json.loads(FIXTURE.read_text())
    actual = digests(await render())
    added = sorted(set(actual) - set(expected))
    removed = sorted(set(expected) - set(actual))
    changed = sorted(t for t in set(actual) & set(expected) if actual[t] != expected[t])
    assert not (added or removed or changed), (
        f"HA discovery changed — added {added[:5]}, removed {removed[:5]}, "
        f"changed {changed[:5]}. If deliberate, regenerate the fixture (see docstring).")


#: `ha.*` imports still allowed outside `ha/`, each for a stated reason.
#: Remove an entry when its coupling is gone; never add one.
ALLOWED_HA_IMPORTS = {
    # The entity catalogue decides which settings a device has; the bridge
    # routes property/post keys back into them, proxy learning reads them.
    ("mqtt/bridge.py", "petkit_local.ha.categories"),
    ("mqtt/upstream.py", "petkit_local.ha.learn"),
    ("http/middleware/proxy.py", "petkit_local.ha.learn"),
    # The panel renders and writes the same entities HA does.
    ("web/api/devices.py", "petkit_local.ha.categories"),
    ("web/api/devices.py", "petkit_local.ha.commands"),
    ("web/api/ble.py", "petkit_local.ha.entities.ble"),
    # Composition root and panel wiring: they construct the publisher.
    ("main/wiring.py", "petkit_local.ha.publisher"),
    ("web/panel.py", "petkit_local.ha.publisher"),
}


def _ha_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and \
                node.module.startswith("petkit_local.ha"):
            found.add(node.module)
        elif isinstance(node, ast.Import):
            found.update(a.name for a in node.names if a.name.startswith("petkit_local.ha"))
    return found


def _is_type_checking_only(path: Path, module: str) -> bool:
    tree = ast.parse(path.read_text())
    for node in ast.walk(tree):
        if isinstance(node, ast.If) and isinstance(node.test, ast.Name) \
                and node.test.id == "TYPE_CHECKING":
            for inner in ast.walk(node):
                if isinstance(inner, ast.ImportFrom) and inner.module == module:
                    return True
    return False


def test_nothing_outside_ha_gains_a_new_dependency_on_it():
    offenders = []
    for path in sorted(PACKAGE.rglob("*.py")):
        rel = path.relative_to(PACKAGE).as_posix()
        if rel.startswith("ha/"):
            continue
        for module in _ha_imports(path):
            if (rel, module) in ALLOWED_HA_IMPORTS or _is_type_checking_only(path, module):
                continue
            offenders.append((rel, module))
    assert not offenders, f"new ha.* dependencies outside ha/: {offenders}"


def test_the_allowlist_has_no_stale_entries():
    """An entry whose import is gone must be removed, so the list only shrinks."""
    stale = [(rel, mod) for rel, mod in ALLOWED_HA_IMPORTS
             if mod not in _ha_imports(PACKAGE / rel)]
    assert not stale, f"remove these from ALLOWED_HA_IMPORTS: {stale}"
