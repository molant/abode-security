---
status: in-progress
---

# Phase 9: Enable

Remove `"single_config_entry": true`, normalise the username used as the config entry's unique_id, update the docs, and cut the first beta for the #325 reporter.

## Context

Read [./README.md](./README.md): **How the work ships**, **Requirements → Accounts**, **Migrations** (the downgrade note).

Earlier phases produced:

| What | Where | Take from it |
|---|---|---|
| Two-account mock server (`test2@example.com` / `testpassword2`) and `test_multi_account_integration.py` | `tests/mock_server/`, `tests/` (Phase 7) | Already passing with two `MockConfigEntry`s; this phase opens the config flow to a second account |
| `async_remove_entry` deletes the account's schedules store and drops its targets | `__init__.py` (Phases 2 and 4) | The manual removal check below relies on both |
| Registry migration to MAC-based ids | `registry_migration.py` (Phase 6) | The downgrade caveat in the release notes |
| Option B panel | `frontend/src` (Phase 8) | The manual two-account check |

If any phase file in this folder is not `status: done`, stop.

Current state:
- `manifest.json` line `"single_config_entry": true`.
- `config_flow.py`: `VERSION = 1`. `_async_create_entry` (shared by the user, MFA and reauth paths) calls `async_set_unique_id(self._username)`, then on reauth `_abort_if_unique_id_mismatch(reason="reauth_wrong_account")`, otherwise `_abort_if_unique_id_configured`.
- `async_setup_entry` backfills `unique_id=entry.data[CONF_USERNAME]` (not normalised) for entries whose `unique_id` is `None`.
- `tests/test_config_flow.py::test_one_config_allowed` asserts the second flow aborts with `single_instance_allowed`, citing issue #5.
- `scripts/create-prerelease.sh` creates a GitHub pre-release from the current branch. Read it fully before running it.

## Structure

```
custom_components/abode_security/
  manifest.json                  # update (ALREADY EXISTS): drop single_config_entry
  helpers.py                     # update (ALREADY EXISTS): normalize_username
  config_flow.py                 # update (ALREADY EXISTS): normalised unique_id, MINOR_VERSION = 2
  __init__.py                    # update (ALREADY EXISTS): async_migrate_entry normalises existing unique_ids; normalised backfill
tests/
  test_config_flow.py            # update (ALREADY EXISTS): replace test_one_config_allowed
  test_init.py                   # update (ALREADY EXISTS): migrate_entry test
README.md                        # update (ALREADY EXISTS): multiple accounts section
docs/configuration.md            # update (ALREADY EXISTS): adding a second account; services' config_entry_id
docs/notifications.md            # update (ALREADY EXISTS): Abode automations vs integration actions
docs/ARCHITECTURE.md             # update (ALREADY EXISTS): final sweep
features/pending.md              # update (ALREADY EXISTS): legacy file cleanup entry
```

## Implementation Checklist

> **Remember**: update these checkboxes as you complete each task.

### Baseline Test Verification (before starting implementation)

- [x] `./scripts/check.sh` passes. Read the whole output.
- [x] `uv run pytest -m integration` with the mock server running. Phase 7's tests pass.
- [x] `cd frontend && npm test` passes.

### Sub-Phase A: Allow several accounts

- [x] Remove `"single_config_entry": true` from `manifest.json`.
- [x] `helpers.py`: `normalize_username(u: str) -> str` returns `u.strip().lower()`. Both `config_flow.py` and `__init__.py` import it from there; `__init__.py` must not import `config_flow.py`, which HA loads lazily. `_async_create_entry` passes `normalize_username(self._username)` to `async_set_unique_id`, which covers the user, MFA and reauth paths. Store the username in `entry.data` as typed: Abode may care about case at login, so only the unique_id is normalised.
- [x] Reauth: replace `_abort_if_unique_id_mismatch(reason="reauth_wrong_account")` with an explicit check that aborts with that reason when `normalize_username(reauth_entry.unique_id or <stored username>)` differs from the flow's normalised id. HA's check compares exact strings, and an entry that kept a mixed-case id, or no id, after a migration clash would otherwise never reauth. The add path keeps `_abort_if_unique_id_configured` (exact match), and the user step also runs it before logging in. The clash case, two entries for the same account differing only in case, predates this phase, and adding a third spelling of it is accepted.
- [x] `async_setup_entry`'s `unique_id is None` backfill uses `normalize_username(entry.data[CONF_USERNAME])`.
- [x] `MINOR_VERSION = 2`, plus `async_migrate_entry` in `__init__.py`: for `version == 1 and minor_version < 2`, set `unique_id` to the normalised username and bump `minor_version`. If another entry already holds the normalised id (a duplicate account added before normalisation), leave this entry's unique_id as it is, log a warning, and still bump. Never fail setup over it.
- [x] Delete any comment still saying a structure is safe "because single_config_entry" (`grep -rn single_config_entry custom_components docs tests`). The only hits left may be in archived `features/` specs.

#### Tests
- [x] `test_config_flow.py`: replace `test_one_config_allowed`. Adding `test2@example.com` after `test@example.com` creates a second entry (with the manifest flag still present it aborts with `single_instance_allowed`). Adding ` Test@Example.com` after `test@example.com` aborts with `already_configured`.
- [x] Reauth: a `MockConfigEntry(unique_id="Test@Example.com", data={CONF_USERNAME: "Test@Example.com", ...}, minor_version=2)`, so `async_migrate_entry` doesn't run and the unique_id stays mixed-case. Reauth with `test@example.com` succeeds. It fails with `reauth_wrong_account` if the reauth mismatch check doesn't normalise both sides, which is what this test catches.
- [x] `async_migrate_entry`: a v1.1 entry with unique_id `Test@Example.com` becomes `test@example.com`, minor version 2. With a clashing entry present, it keeps its id and logs a warning.
- [x] `test_init.py`: an entry with `unique_id=None` and username `Test@Example.com` gets `test@example.com` after setup.

### Sub-Phase B: Docs

- [ ] `README.md`: a short "Multiple Abode accounts" section. Add each account through Add integration; actions can target several panels; services take `config_entry_id` when more than one account is configured.
- [ ] `docs/configuration.md`: the same in more detail, plus that snapshot retention is a shared setting on the Cameras tab.
- [ ] `docs/notifications.md`: a section advising one place per rule. Don't recreate an automation that already exists in the Abode app as an integration action, since both would fire.
- [ ] `docs/ARCHITECTURE.md`: final sweep. No text may describe a single entry, domain-scoped per-account state, or `single_config_entry`.
- [ ] `features/pending.md`: add "Delete legacy `abode_security_actions` and `abode_security_schedules` storage files once multi-account has shipped stable", pointing to the Migrations section of `features/multi-account/README.md`.
- [ ] Set every phase file's and the README's `status` to `done`.

### Sub-Phase C: First beta

- [ ] Open the phase PR, get it reviewed and merged into `feature/multi-account`.
- [ ] Run `scripts/create-prerelease.sh` from `feature/multi-account`, **after asking the user to confirm**, since it publishes a GitHub pre-release. The release notes include:
  - how to add a second account
  - that actions now target panels, and existing actions were migrated
  - **downgrade caveat:** going back to 1.2.x keeps actions and schedules as they were before the upgrade (anything changed during the beta is lost), and recreates the Abode alarm switches and devices under their old ids, leaving the migrated ones unavailable until removed
- [ ] Draft a comment for #325 asking the reporter to try the beta (HACS → Abode Security → Redownload → enable "Show beta versions"). Show the draft to the user. Post it only when they approve.

### Build Verification (required before marking phase complete)

- [ ] `./scripts/check.sh`: zero errors. Read the whole output.
- [ ] `uv run pytest -m integration`: all pass, the Phase 7 tests included.
- [ ] `cd frontend && npm test` and the CI frontend checks pass.
- [ ] HACS validation (`.github/workflows/validate.yaml`) passes on the PR.
- [ ] Mark `status: done` only after all of the above pass.

### Manual Verification with MCP Tools

- [ ] Dev instance: add `test2@example.com` / `testpassword2` from Settings → Devices & services → Add integration. Both accounts load, and the sidebar panel shows both.
- [ ] Remove the second account. Its schedules are gone, actions that targeted only it are disabled with a repair issue, and the first account is unaffected.

## Constraints

- Merging `feature/multi-account` into `main` and cutting a stable release are not part of this phase: they happen after the reporter's feedback, as separate user decisions.
- One PR into `feature/multi-account`. Commit prefix `feat:`.
