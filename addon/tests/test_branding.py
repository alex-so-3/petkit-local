"""The public name is LocalPaw (formerly PetKit Home); identifiers stay frozen.

See docs/MIGRATION.md. Two guards: the old names must not creep back into text a user
reads, and the identifiers that installed instances depend on must not change by
accident while someone is editing names.
"""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

USER_FACING = [
    "README.md", "addon/README.md", "addon/DOCS.md", "addon/config.yaml", "repository.yaml",
    "addon/petkit_local/web/templates/index.html", "addon/petkit_local/web/static/styles.css",
    "addon/petkit_local/main/cli.py", "addon/petkit_local/main/__init__.py",
    "website/index.html", "DESIGN.md", "SECURITY.md", "CONTRIBUTING.md",
]
#: Files that legitimately mention a rejected or former name, as history.
HISTORY = {"TODO.md", "docs/MIGRATION.md", "addon/CHANGELOG.md", "addon/tests/test_branding.py"}


def _read(rel: str) -> str:
    return (ROOT / rel).read_text()


def _tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True)
    return [f for f in out.stdout.splitlines() if f]


def test_the_old_product_name_only_appears_as_formerly():
    for rel in USER_FACING:
        for line in _read(rel).splitlines():
            assert not re.search(r"(?<!formerly )PetKit Home", line), (rel, line.strip()[:120])


def test_the_rejected_name_is_gone_outside_history():
    """OpenPaw is taken (PyPI, a GitHub organisation, many active repos)."""
    offenders = []
    for rel in _tracked():
        if rel in HISTORY or rel.startswith((".agents/", "addon/tests/fixtures/")):
            continue
        path = ROOT / rel
        if path.suffix not in {".md", ".yaml", ".yml", ".py", ".html", ".css", ".js", ".toml", ".txt"}:
            continue
        text = path.read_text()
        if rel == "docs/LocalPaw_Interactive.html":
            # The checklist's browser localStorage key. Renaming it would silently discard
            # a user's saved progress, so it is frozen like any other stored identifier.
            text = text.replace("openpaw-spec-v2", "")
        if "openpaw" in text.lower() or "openpaw" in rel.lower():
            offenders.append(rel)
    assert not offenders, f"OpenPaw still named in: {offenders}"


def test_the_readme_says_what_this_used_to_be_called():
    first = "\n".join(_read("README.md").splitlines()[:6])
    assert "LocalPaw (formerly PetKit Home)" in first
    # ...and still credits the project it forked.
    assert "alex-so-3/petkit-local" in _read("README.md")


def test_display_names_changed():
    config = _read("addon/config.yaml")
    assert re.search(r'^name: "LocalPaw"$', config, re.M)
    assert re.search(r'^panel_title: "LocalPaw"$', config, re.M)
    assert re.search(r'^name: "LocalPaw Add-ons"$', _read("repository.yaml"), re.M)


def test_frozen_identifiers_did_not_move():
    """Renaming any of these makes Home Assistant treat the install as a different one."""
    config = _read("addon/config.yaml")
    assert re.search(r'^slug: "petkitlocal"$', config, re.M)
    assert re.search(r'^image: "ghcr\.io/eduardoribeiro/petkit-local"$', config, re.M)
    assert (ROOT / "addon" / "petkit_local" / "__init__.py").exists()
    compose = _read("docker-compose.yml")
    assert "image: ghcr.io/eduardoribeiro/petkit-local" in compose
    assert "container_name: petkit-local" in compose
    discovery = _read("addon/petkit_local/ha/discovery.py")
    assert '"manufacturer": "PetKit"' in discovery  # names the device maker, not this project
    assert 'f"petkit-local/{device_id}/cmd/' in discovery  # MQTT command topic prefix
