---
status: done
---

# Phase 3: Panel per account

Bind each account's schedule manager and mode changer to that account's own `alarm_control_panel`, and let the modes and schedules WebSocket commands address one account. Add `abode_security/accounts/list`, which the Phase 8 frontend uses to render one card per account.

This phase removes the worst multi-account risk: a schedule arming the wrong base unit.

## Context

Read [./README.md](./README.md): **Account**, **Requirements → Schedules**, **Authorization**.

Phase 2 produced:

| What | Where | Take from it |
|---|---|---|
| `SharedRuntime`, `DATA_SHARED`, `async_acquire_shared` / `async_release_shared` | `custom_components/abode_security/shared_runtime.py` | Shared objects live here. Never in `hass.data[DOMAIN][key]`. |
| `AbodeSystem.schedule_manager`, `.mode_changer`, `.clock`, `.schedule_clock` | `models.py` | The per-account schedule stack, on `entry.runtime_data` |
| `SchedulesStore(hass, entry_id, migrations)` | `scheduling/store.py` | Per-account storage key |
| `_get_schedule_manager` / `_get_mode_changer` returning the sole loaded entry's object through `helpers.sole_loaded_system` | `websocket_schedules.py`, `websocket_api.py`, `helpers.py` | This phase replaces that rule with `entry_id` and `resolve_entry`, and deletes `sole_loaded_system`. With two loaded entries those commands answer `not_ready` today (`test_list_not_ready_with_two_loaded_entries`); Sub-Phase B turns that into `entry_required`. |
| `install_loaded_entry(hass, *, schedule_manager, mode_changer)` | `tests/common.py` | A LOADED `MockConfigEntry` whose `runtime_data` carries only the schedule stack. Create the entry first, then build the manager with its `entry_id` and assign it to `entry.runtime_data`. |

If any of these is missing or has a different shape, Phase 2 is not done. Stop.

Current state:
- `helpers.find_abode_alarm_panel(hass)` returns the first `alarm_control_panel` registry entry with platform `abode_security`, falling back to scanning states whose entity_id starts with `alarm_control_panel.abode`. Callers: `action_trigger._get_current_mode`, `websocket_api` (`modes/list`), `scheduling/mode_changer.HAModeChanger.async_set_mode`, and `scheduling/manager.ScheduleManager._panel_entity_id` / `_panel_state`.
- `ScheduleManager.__init__(hass, store, clock, scheduler_clock, mode_changer)`. Its own comment calls `_panel_entity_id` / `_panel_state` the "single read path; never call hass.states.get directly". Keep it that way.
- Many existing tests create the panel only with `hass.states.async_set("alarm_control_panel.abode_…", …)` and no registry entry, relying on the prefix fallback: `test_mode_changer.py`, `test_schedule_runtime.py` (`_set_panel`), `test_schedule_integration.py`, `test_websocket_api.py`. The per-entry lookup below has no fallback, so those tests find no panel until they register one. `test_schedule_manager.py` and `test_websocket_schedules.py` build `ScheduleManager` / `HAModeChanger` without a panel and only need the new `entry_id` argument.

## Structure

```
custom_components/abode_security/
  helpers.py                     # update (ALREADY EXISTS): find_abode_alarm_panel(hass, entry_id=None), loaded_abode_entries + resolve_entry helpers
  scheduling/manager.py          # update (ALREADY EXISTS): entry_id constructor arg, passed to find_abode_alarm_panel
  scheduling/mode_changer.py     # update (ALREADY EXISTS): HAModeChanger(hass, entry_id)
  __init__.py                    # update (ALREADY EXISTS): pass entry.entry_id when constructing both
  websocket_api.py               # update (ALREADY EXISTS): accounts/list; entry_id on modes/list + modes/set
  websocket_schedules.py         # update (ALREADY EXISTS): entry_id on every schedules/* command
tests/
  common.py                      # update (ALREADY EXISTS): register_abode_panel helper
  test_helpers.py                # new: find_abode_alarm_panel + resolve_entry tests
  test_schedule_manager.py       # update (ALREADY EXISTS)
  test_mode_changer.py           # update (ALREADY EXISTS)
  test_schedule_runtime.py       # update (ALREADY EXISTS): register the panel per entry
  test_schedule_integration.py   # update (ALREADY EXISTS): same
  test_websocket_api.py          # update (ALREADY EXISTS)
  test_websocket_schedules.py    # update (ALREADY EXISTS)
docs/ARCHITECTURE.md             # update (ALREADY EXISTS): panel lookup is per entry
```

## Implementation Checklist

> **Remember**: update these checkboxes as you complete each task.

### Baseline Test Verification (before starting implementation)

- [x] `./scripts/check.sh` passes. Read the whole output.
- [x] `uv run pytest -m integration` with the mock server running. Note the baseline. (Baseline: 110 passed, 8 failed, all in `test_socketio_push.py`, with the mock server on a non-default port.)
- [x] `cd frontend && npm test` passes.

### Sub-Phase A: Panel lookup by account

- [x] `find_abode_alarm_panel(hass, entry_id: str | None = None)`. When `entry_id` is given, return the state of the registry entry with domain `alarm_control_panel`, platform `DOMAIN` and `config_entry_id == entry_id`, or `None`. **No entity_id prefix fallback on that path**: the fallback cannot tell accounts apart, and a wrong panel is worse than no panel. With `entry_id=None`, behaviour is exactly as today; only `action_trigger` still uses it, and Phase 4 removes that.
- [x] `ScheduleManager(..., mode_changer, entry_id: str)`: keyword-only, required. `_panel_entity_id` and `_panel_state` pass it on. No other line of the manager changes.
- [x] `HAModeChanger(hass, entry_id: str)`: required, no default. `async_set_mode` passes it on. Never fall back to `find_abode_alarm_panel(hass)` without an id when `entry_id` is missing. That fallback would arm whichever panel the registry lists first.
- [x] `__init__.py` passes `entry.entry_id` to both.
- [x] `helpers.loaded_abode_entries(hass) -> list[ConfigEntry]`: every `abode_security` entry whose `state is ConfigEntryState.LOADED`.
- [x] `helpers.resolve_entry(hass, entry_id: str | None) -> ConfigEntry | None`: given an id, the `abode_security` entry with that id whose `state is ConfigEntryState.LOADED`, else `None`. Given `None`, the sole loaded `abode_security` entry, else `None` (zero or several). The WebSocket commands and Phase 5's services both use it. `resolve_entry(hass, None)` returns `None` both for zero and for several loaded entries. Callers that must tell those apart (`entry_required` vs `not_ready` below, `config_entry_required` vs `config_entry_not_loaded` in Phase 5) check `len(loaded_abode_entries(hass))`. Don't send one error for both cases.
- [x] `tests/common.py`: add `register_abode_panel(hass, entry: MockConfigEntry, entity_id: str = "alarm_control_panel.abode_alarm") -> None`, which creates the registry entry (domain `alarm_control_panel`, platform `DOMAIN`, `config_entry=entry`) with that entity_id. Port every test listed in Context to call it and pass `entry.entry_id` to `HAModeChanger` / `ScheduleManager`. Keep each test's assertion.

#### Tests (`tests/test_helpers.py` unless noted)

To get a "loaded" entry without a real Abode login, use `MockConfigEntry(domain=DOMAIN, state=ConfigEntryState.LOADED, ...)`, then `add_to_hass` and set `entry.runtime_data` by hand where the code under test reads it.

- [x] `resolve_entry`: an id of a loaded entry returns it; an id of a `SETUP_RETRY` entry returns `None`; `None` with one loaded entry returns it; `None` with two returns `None`.
- [x] `find_abode_alarm_panel(hass, entry_id=B)` returns B's panel when the registry holds panels for A and B, both named `alarm_control_panel.abode_alarm*`. With the prefix fallback still on that path, the test can return A's panel; that is what it checks.
- [x] `find_abode_alarm_panel(hass, entry_id=B)` returns `None` when only A's panel is registered.
- [x] `test_mode_changer.py`: `HAModeChanger(hass, entry_id=B).async_set_mode(...)` calls the service with B's panel entity_id while A's panel also exists.
- [x] `test_schedule_manager.py`: existing tests pass with `entry_id` added to the constructor in the fixture. Add one: two managers for A and B; B's arm edge calls the mode changer for B only.

### Sub-Phase B: WebSocket scoping

New command, not admin (same level as `modes/list`):

```python
# abode_security/accounts/list → result
{"accounts": [
  {"config_entry_id": str, "title": str, "username": str | None,
   "panel_entity_id": str | None, "loaded": bool}
]}   # sorted by title; includes entries that are not loaded (loaded: false)
```

- [x] Register `accounts/list` in `async_register_websocket_commands`. `username` comes from `entry.data[CONF_USERNAME]` when `connection.user.is_admin`, else `None` (README → Authorization). Test: a non-admin connection gets `username: None` for every account. `panel_entity_id` comes from `find_abode_alarm_panel(hass, entry_id)`.
- [x] Add optional `vol.Optional("entry_id"): str` to `modes/list`, `modes/set`, and every `schedules/*` command (`list`, `get`, `create`, `update`, `delete`). Resolve with `resolve_entry`. Errors, sent with `connection.send_error`:
  - id given but not a loaded `abode_security` entry → `"not_found"`
  - id omitted and more than one entry loaded → `"entry_required"`
  - id omitted and none loaded → today's response: `schedules/*` and `modes/set` send `not_ready`; `modes/list` sends its result with `panel_entity_id: null`
- [x] `modes/list` uses the resolved entry's panel for `panel_entity_id` and the active mode. Action counts stay as today; Phase 4 makes them per account.
- [x] Remove the "sole loaded entry" fallbacks added to `_get_schedule_manager` / `_get_mode_changer` in Phase 2. They now take the resolved entry and read its `runtime_data`.
- [x] The frontend is unchanged in this phase. It sends no `entry_id`, which resolves to the sole account.

#### Tests
- [x] `accounts/list` with two entries (one loaded, one not) returns both, sorted by title, with `loaded` set correctly.
- [x] `schedules/create` with `entry_id=B` stores the pair in B's store and not A's (inspect both managers' `get_all()`).
- [x] Each scoped command: omitted `entry_id` with two loaded entries returns `entry_required`. A non-abode entry id returns `not_found`. Omitted `entry_id` with zero loaded entries returns `not_ready` (or, for `modes/list`, a result with `panel_entity_id: null`). Parametrize over the command list so a forgotten command fails.
- [x] Omitted `entry_id` with one loaded entry behaves as before. The existing tests prove it; they must pass without adding `entry_id`.

### Sub-Phase C: Docs

- [x] `docs/ARCHITECTURE.md`: `find_abode_alarm_panel` resolves per entry (no entity_id fallback on that path), `ScheduleManager` and `HAModeChanger` take `entry_id`, and the `entry_id` parameter and its errors on the modes and schedules commands. Add `accounts/list` to the WebSocket command list.

### Build Verification (required before marking phase complete)

- [x] `./scripts/check.sh`: zero errors. Read the whole output.
- [x] `uv run pytest -m integration`: no new failures compared with the baseline.
- [x] `cd frontend && npm test` passes. The frontend is untouched and must still work.
- [x] Mark `status: done` only after all of the above pass.

### Manual Verification with MCP Tools

Skipped (no Docker in the implementing session); tracked in [`features/pending.md`](../pending.md).

- [ ] Dev instance, browser MCP: the Modes tab still shows the active mode, Switch mode works, and creating and deleting a schedule works.

## Constraints

- No change to scheduling behaviour beyond which panel is read and written.
- `entry_id` stays optional everywhere until Phase 8 makes the frontend send it.
- One PR into `feature/multi-account`. Commit prefixes: `refactor:` for Sub-Phase A, `feat:` for B (it adds `accounts/list`), `docs:` for C.
