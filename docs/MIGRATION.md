# Rename and migration plan

Status: **name chosen, Stage B (user-facing text) done** (2026-12-04). The public name is **LocalPaw**,
formerly PetKit Home. The brief's rule stands for the external steps: the name is a working identity
until trademark, domain, package namespace and repository availability are reviewed, and no repository
rename, organisation, domain or package is created without explicit approval (Stage C).

Decisions so far (owner, 2026-12-04):
- The public name is **not** OpenPaw (see "Name clearance"); the owner chose **LocalPaw**.
- User-facing text was renamed in one change; **identifiers stay frozen**.
- The internal documents that used "OpenPaw" as a working codename now say LocalPaw; the files
  `docs/OPENPAW_MASTER_SPEC.md` and `docs/OpenPaw_Interactive.html` were renamed to `LOCALPAW_...` and
  `LocalPaw_...`. `.agents/prompts/architecture.md`, the owner's original brief, is left as written.

## Name clearance

OpenPaw was checked on 2026-12-04 using public registries and APIs. This is **not legal advice and not
a trademark search**; availability changes.

| Check | OpenPaw |
|---|---|
| PyPI `openpaw` | **taken**: a personal AI-assistant package |
| GitHub organisation `OpenPaw` | **exists**: a robotics engineering organisation |
| GitHub repositories | about 11 recently active repositories with the name, mostly AI-agent projects |
| npm `openpaw` | free |

Conclusion: a clash in the same ecosystem this project is moving into (AI agents, MCP), so it is
unsuitable as a public name.

**Chosen: `localpaw`.** Candidates checked the same way (PyPI, npm, GitHub account, repositories named exactly; DNS shows
whether a domain has name servers, which is a hint, not proof of availability):

| Candidate | PyPI | npm | GitHub account | Exact-name repos* | Domains with no name servers |
|---|---|---|---|---|---|
| `localpaw` | free | free | none | 0 | .org .io .dev .app (`.com` is parked) |
| `hearthpaw` | free | free | none | 2 | .io .dev .app (`.com`, `.org` registered) |
| `pawmesh` | free | free | organisation exists, 0 repos | 0 | .org .io .dev .app (`.com` is parked) |
| `pawgate` | free | free | user exists | 1 | not checked |
| `pawbridge`, `pawlink`, `pawport`, `pawhaven` | free | free | exist | 17, 62, 21, 64 | not checked: crowded |

\* Counted from the first 100 GitHub search results, so approximate.

Still open before any **Stage C** step (repository rename, organisation, domains, package names), and
not needed for the text rename: search trademark registers in the relevant classes and
jurisdictions for the shortlist, confirm the name does not collide with a pet-device manufacturer
(the project must never look like it speaks for one), and say the name aloud next to "Home Assistant"
and "PetKit" to check it reads clearly as an independent project.

## Frozen identifiers

None of these change as part of the rename. Each is user state: something an installation, a Home
Assistant database, an automation or a script already depends on.

| Identifier | Value today | Why it is frozen |
|---|---|---|
| Python package | `petkit_local` | Imports, entry point `python -m petkit_local.main`, the Docker image's start command |
| Add-on slug | `petkitlocal` (`addon/config.yaml`) | Home Assistant derives the add-on's identity, data directory and backups from it; a new slug is a different add-on with empty data |
| Container image | `ghcr.io/eduardoribeiro/petkit-local` | Installed add-ons and compose files pull it by name |
| Compose service and container | `petkit-local` | Operators' scripts and logs refer to it |
| GitHub repository and URLs | `eduardoribeiro/petkit-home` | Add-on `url`, links in issues and docs; renaming is a separate, approved step |
| MQTT topics | `petkit-local/{id}/state`, `/cmd/{suffix}`, `/event/{suffix}`, `petkit-local/pet/...`, availability | Home Assistant entities and automations subscribe to them |
| HA unique ids and device identifiers | `petkit_{id}_{suffix}`, `petkit_{id}` | Changing one orphans a live entity and its history |
| HA entity keys | every `EntityDef.key` | Entity keys are user state (AGENTS.md); pinned by a test against 729 discovery configs |
| Device manufacturer | `"PetKit"` in discovery | It names who made the device, not this project |
| Storage paths | `/data/petkit.db`, `devices.json`, `ble_devices.json`, captures, media | Existing data lives there |
| Device-facing endpoints and topics | `/6/...`, Aliyun-shaped MQTT topics | Dictated by the firmware |
| API paths | `/api/...`, `/api/v2/...` | Scripts and the front end; v2 is versioned (ADR-0009) |
| Options and flags | `mqtt_strict_auth`, `--no-ha`, and the rest of `config.yaml` options | Operators' configuration |

## What changes, and what stays PetKit

**Changed in Stage B** (user-facing text only; the old product name was "PetKit Home"):

| Where | Today |
|---|---|
| `addon/config.yaml` | `name: "PetKit Home"`, `panel_title: "PetKit Home"` |
| `repository.yaml` | `name: "PetKit Home Add-ons"` |
| `README.md`, `addon/README.md`, `addon/DOCS.md` | title and body text |
| Panel | `<title>` and heading in `web/templates/index.html`, the stylesheet header comment |
| CLI and log | `main/cli.py` description, the `Starting PetKit Home` log line |
| Website | `website/index.html` title, description and wordmark (built from HTML text) |
| Design doc | `DESIGN.md` |
| Test | the `"PetKit Home" in text` assertion in `tests/test_panel.py` |
| Internal docs | "OpenPaw" codename in `docs/`, `ARCHITECTURE.md`, `AGENTS.md`, `TODO.md`, ADRs |

**Does not change:**
- **Logos.** The logo files (`addon/logo.png`, `addon/icon.png`, and both `logo.svg` copies) are a
  pictorial mark with no text, so they need no change. The website's wordmark is HTML text.
- **"PetKit" as the device maker.** The project supports PetKit devices; documents keep saying so.
- **Attribution.** The README keeps crediting alex-so-3/petkit-local, the project this one forked, and every
  contributor and reference credit. A rename adds a name; it removes no attribution (brief section 24).
- **Honest scope.** Text must not imply support that does not exist. Until another manufacturer
  ships, LocalPaw is described as supporting PetKit devices, with other manufacturers as planned.

The README's first lines should read, in substance: "LocalPaw (formerly PetKit Home) is an independent
fork of PetKit Local that ...", so existing users recognise it.

## Staged plan

1. **Stage A.** Plan and name check; name chosen by the owner. Done.
2. **Stage B: user-facing text. Done in this change.** One PR changed exactly the places in the table above, added the
   "formerly PetKit Home" line, and updated the internal docs' codename. `tests/test_branding.py` fails if an old
   name appears in a user-facing file without the "formerly" context. No identifier changed. Releases as a
   minor version, with its own version-bump PR.
3. **Stage C, only with separate approval: external names.** Renaming the GitHub repository
   (GitHub redirects the old URL; the add-on `url` and the README links then move), creating an
   organisation, registering domains and reserving package names. Each is its own decision.
4. **Stage D, only if ever needed: identifiers.** Moving the add-on slug, image name, MQTT topics or
   storage paths. Not planned. Each would need a migration with a tested rollback: a **new slug is a
   new add-on**, so it would need an export/import of `/data` and a documented restore; **topics** would be
   published under both names for a stated period before the old ones stop; **unique ids** are never
   changed, because HA would orphan the entities.

## Rollback

Stage B is text only: reverting the PR restores the old name, and nothing stored depends on it. Home
Assistant keys the add-on by slug, so a display-name change does not affect installed instances, their
data or their backups. A Stage C or D step must ship its own rollback before it is approved.

## Open questions

- The public name (see the clearance table), and whether the website's "petkit<span>home</span>"
  wordmark should be redesigned as text or replaced by a mark-only header.
- Whether the repository rename (Stage C) is wanted at all: GitHub's redirect makes it cheap, but the
  image name `petkit-local` and the slug would still carry the old names.
- Whether the add-on store listing needs a release note explaining the new display name.
