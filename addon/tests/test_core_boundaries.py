"""`core/` stays manufacturer-, transport- and integration-free (ADR-0006).

Scans imports rather than trusting review: once one `from petkit_local.ha ...`
lands in `core`, every future manufacturer inherits Home Assistant.
"""
import ast
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "petkit_local"
CORE = PACKAGE / "core"
ALLOWED = {"core", "utils"}


def _petkit_imports(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(), filename=str(path))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:  # relative: anything above core/ is a violation
                if node.level > 1:
                    found.append("." * node.level + (node.module or ""))
                continue
            if node.module and node.module.startswith("petkit_local"):
                found.append(node.module)
        elif isinstance(node, ast.Import):
            found.extend(a.name for a in node.names if a.name.startswith("petkit_local"))
    return found


def test_core_imports_only_core_and_utils():
    offenders = {}
    for path in sorted(CORE.rglob("*.py")):
        bad = [m for m in _petkit_imports(path)
               if m.startswith(".") or m.split(".")[1] not in ALLOWED]
        if bad:
            offenders[path.name] = bad
    assert not offenders, f"core/ must not import these: {offenders}"


def test_the_scan_sees_a_forbidden_import(tmp_path):
    sample = tmp_path / "x.py"
    sample.write_text("from petkit_local.ha.commands import x\nimport petkit_local.mqtt\n")
    assert _petkit_imports(sample) == ["petkit_local.ha.commands", "petkit_local.mqtt"]
