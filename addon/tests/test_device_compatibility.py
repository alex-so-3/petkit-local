"""`docs/DEVICE_COMPATIBILITY.md` stays in step with the code and the README.

A catalogue that drifts is worse than none: it states evidence nobody can check.
"""
import re
from pathlib import Path

from petkit_local.utils.const import DEVICE_TYPES_ALL, DEVICE_TYPES_BLE_ONLY

ROOT = Path(__file__).resolve().parents[2]
CATALOGUE = (ROOT / "docs" / "DEVICE_COMPATIBILITY.md").read_text()
README = (ROOT / "README.md").read_text()

STATUSES = {"confirmed", "protocol-verified", "supported-untested"}
LINKS = {"Wi-Fi", "Wi-Fi (no Bluetooth radio)", "BLE via parent"}
LOCALITY = {"unclassified", "L0", "L1", "L2", "L3", "L4"}
COLUMNS = ["Product", "Codename", "Link", "Hardware status", "Firmware seen", "Locality",
           "Known issues and notes"]


def _rows() -> list[dict[str, str]]:
    rows = []
    for line in CATALOGUE.splitlines():
        if not line.startswith("|") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells[0] == "Product" or len(cells) != len(COLUMNS):
            continue
        rows.append(dict(zip(COLUMNS, cells, strict=True)))
    return rows


def _codenames(cell: str) -> set[str]:
    return {c.strip().lower() for c in re.split(r"[,/]", cell) if c.strip()}


def test_every_model_in_the_code_has_a_row_and_nothing_else_does():
    listed = set().union(*(_codenames(r["Codename"]) for r in _rows()))
    assert listed == DEVICE_TYPES_ALL, (
        f"missing {sorted(DEVICE_TYPES_ALL - listed)}, unknown {sorted(listed - DEVICE_TYPES_ALL)}")


def test_cells_use_the_stated_vocabulary():
    for row in _rows():
        assert row["Hardware status"] in STATUSES, row
        assert row["Link"] in LINKS, row
        assert row["Locality"] in LOCALITY, row


def test_the_link_column_matches_the_code():
    for row in _rows():
        ble = row["Link"] == "BLE via parent"
        for codename in _codenames(row["Codename"]):
            assert (codename in DEVICE_TYPES_BLE_ONLY) == ble, (codename, row["Link"])


def test_no_locality_is_claimed_without_evidence():
    """Every row is `unclassified` until a provisioning route and a WAN-blocked
    reconnect are recorded; change this test in the same PR that records them."""
    assert {r["Locality"] for r in _rows()} == {"unclassified"}


def test_the_catalogue_and_the_readme_agree_on_what_is_confirmed():
    confirmed_section = README.split("**Confirmed working.**", 1)[1].split("**Should work.**", 1)[0]
    readme = set()
    for line in confirmed_section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and len(cells) >= 2 and cells[0] not in ("Product", "---"):
            readme |= _codenames(cells[1].replace("†", ""))
    catalogue = set()
    for row in _rows():
        if row["Hardware status"] == "confirmed":
            catalogue |= _codenames(row["Codename"])
    assert catalogue == readme, f"README {sorted(readme)} vs catalogue {sorted(catalogue)}"
