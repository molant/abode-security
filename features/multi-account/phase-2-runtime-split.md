---
status: done
---

# Phase 2: Runtime split

Split today's single `hass.data[DOMAIN]` dict into one reference-counted shared runtime (actions, action trigger, config, snapshot purge) and a per-account runtime (the schedule stack) on `entry.runtime_data`. Namespace the schedules store per account. Move snapshot retention from the options flow into the shared `ConfigStore`. Add the migrations marker store.

With one account, behaviour is unchanged except that snapshot retention is no longer in the options dialog. Its value carries over.

## Context

Read [./README.md](./README.md): **Shared runtime vs per-account runtime**, **Migrations**, **Requirements → Accounts**.

[#326](https://github.com/molant/abode-security/issues/326) is merged and on `feature/multi-account`. `async_setup_entry` reads its setup options through `helpers.setup_options(entry.options, entry.data)`. The options flow is an `OptionsFlowWithReload` whose `automatic_reload` is true only when those setup options change, so retention and `debug_logging` never trigger a reload. Removing retention from the form must keep that decision unchanged.

Phase 1 produced:

| What | Where | Take from it |
|---|---|---|
| `_async_register_frontend(hass)` | `custom_components/abode_security/__init__.py` | Panel and static path register once. Don't touch it here. |
| `DATA_FRONTEND_REGISTERED`, `DATA_FRONTEND_LOCK` | `const.py` | Separate top-level keys (a set of completed steps and its lock), so clearing `hass.data[DOMAIN]` doesn't affect them |

If either is missing or has a different shape, Phase 1 is not done. Stop.

Current state (anchor on the symbol names; line numbers drift):
- `async_setup_entry` in `__init__.py` fills `hass.data[DOMAIN]` with the keys `action_manager`, `clock`, `schedule_clock`, `mode_changer`, `schedule_manager`, `config`, `config_store`, `action_trigger` and `unsub_purge`. A comment there cites `single_config_entry` and issue #5. Delete that comment in this phase.
- `_async_teardown_runtime(hass, abode_system)` shuts down the schedule manager **first**, then stops events, logs out and cleans up the client, then stops the coordinator and pops the domain keys. `docs/ARCHITECTURE.md` ("Unload quiesces the schedule manager first", "That whole sequence is gated on the platform unload succeeding", the `FAILED_UNLOAD` paragraphs) explains why. Read those paragraphs before touching teardown. Their invariants still hold per account.
- Readers of the domain dict: `websocket_api.py` (`_get_action_manager`, `_get_trigger_coordinator`, `_get_mode_changer`, `_get_config_store`, and `websocket_config_set`, which writes `hass.data[DOMAIN]["config"]`), `websocket_schedules.py` (`_get_schedule_manager`), `services.py` (`_fire_test_notification` reads `action_trigger`), `action_trigger.py` (`ActionTriggerCoordinator._should_trigger` reads `hass.data[DOMAIN]["config"]["debounce_seconds"]`), `diagnostics.py` (reads `hass.data.get("abode_security", {}).get("schedule_manager")` with a string literal, so a grep for `DOMAIN` misses it).
- Snapshot purge: `async_setup_entry`'s `_purge_callback` reads `entry.options[CONF_SNAPSHOT_RETENTION_DAYS]` (default `DEFAULT_SNAPSHOT_RETENTION_DAYS`) and is scheduled with a daily `async_track_time_interval` plus a startup run through `entry.async_create_background_task`. The unsubscribe goes to both `entry.async_on_unload` and `hass.data[DOMAIN]["unsub_purge"]`.
- `SchedulesStore(hass)` (`scheduling/store.py`) uses `STORAGE_KEY_SCHEDULES = "abode_security_schedules"` (`const.py`). Its `async_load` raises or clears the repair issue `REPAIR_ISSUE_CORRUPT_SCHEDULES` through `scheduling/repair.py`, under one fixed issue id.
- `ConfigStore` (`config_store.py`): `DEFAULT_CONFIG = {"debounce_seconds": 1.0}`. `async_set` and `async_update` raise `ValueError` for keys not in `DEFAULT_CONFIG`.
- Tests that read or write `hass.data[DOMAIN][...]` directly: `test_action_trigger.py`, `test_actions_integration.py`, `test_config_flow.py`, `test_init.py`, `test_schedule_integration.py`, `test_socketio_push.py`, `test_websocket_api.py`, `test_websocket_schedules.py`.
- `test_init.py::test_purge_task_uses_configured_retention` sets retention through `entry.options`, and `test_config_flow.py` has `test_options_flow_includes_snapshot_retention` and `test_options_flow_persists_snapshot_retention`. All three pin the behaviour this phase removes.

## Structure

```
custom_components/abode_security/
  shared_runtime.py              # new: SharedRuntime dataclass, async_acquire_shared / async_release_shared, MigrationsStore
  __init__.py                    # update (ALREADY EXISTS): use shared runtime; per-entry schedule stack; teardown and remove changes
  models.py                      # update (ALREADY EXISTS): AbodeSystem gains schedule fields
  scheduling/store.py            # update (ALREADY EXISTS): SchedulesStore(hass, entry_id, migrations) + legacy import
  scheduling/repair.py           # update (ALREADY EXISTS): corrupt-schedules issue id per entry
  diagnostics.py                 # update (ALREADY EXISTS): schedule manager from entry.runtime_data
  config_store.py                # update (ALREADY EXISTS): snapshot_retention_days default + range check
  config_flow.py                 # update (ALREADY EXISTS): drop snapshot_retention_days from the options flow
  strings.json                   # update (ALREADY EXISTS): drop the retention option strings
  translations/en.json           # update (ALREADY EXISTS): same as strings.json
  websocket_api.py               # update (ALREADY EXISTS): getters read SharedRuntime; config/get + config/set handle retention
  websocket_schedules.py         # update (ALREADY EXISTS): _get_schedule_manager resolves the sole loaded entry (Phase 3 adds entry_id)
  services.py                    # update (ALREADY EXISTS): fire_test_notification reads SharedRuntime
  action_trigger.py              # update (ALREADY EXISTS): debounce from ConfigStore
tests/
  test_shared_runtime.py         # new
  test_init.py                   # update (ALREADY EXISTS)
  test_schedule_store.py         # update (ALREADY EXISTS)
  test_websocket_api.py          # update (ALREADY EXISTS): fixture builds SharedRuntime instead of writing dict keys
  test_websocket_schedules.py    # update (ALREADY EXISTS): same
  test_schedule_integration.py   # update (ALREADY EXISTS): same
  test_action_trigger.py         # update (ALREADY EXISTS): same
  test_actions_integration.py    # update (ALREADY EXISTS): same
  test_socketio_push.py          # update (ALREADY EXISTS): same
  test_config_flow.py            # update (ALREADY EXISTS): options flow no longer shows retention
docs/ARCHITECTURE.md             # update (ALREADY EXISTS): runtime section, teardown section, the "domain-scoped" sentence about clocks
```

## Implementation Checklist

> **Remember**: update these checkboxes as you complete each task.

### Baseline Test Verification (before starting implementation)

- [x] `./scripts/check.sh` passes. Read the whole output.
- [x] `uv run pytest -m integration` with the mock server running. Note the baseline. (118 passed.)
- [x] `cd frontend && npm test` passes.

### Sub-Phase A: SharedRuntime and reference counting

Once `hass.data[DOMAIN]` holds a `SharedRuntime`, the schedule stack, its two WebSocket getters and the purge timer can no longer stay in the dict. So this sub-phase also does B's first bullet (the stack on `entry.runtime_data`), B's getter bullet, the `entry_id` argument to `_async_teardown_runtime`, and C's purge-timer move, with the callback reading the creating entry's `entry.options` until C switches it to the `ConfigStore`.

```python
# shared_runtime.py
@dataclass
class SharedRuntime:
    action_manager: ActionManager
    trigger: ActionTriggerCoordinator
    config_store: ConfigStore
    migrations: MigrationsStore
    unsub_purge: CALLBACK_TYPE | None
    entry_ids: set[str]           # entries currently holding a reference

DATA_SHARED: HassKey[SharedRuntime] = HassKey(DOMAIN)          # hass.data[DOMAIN]
DATA_SHARED_LOCK: HassKey[asyncio.Lock] = HassKey(f"{DOMAIN}_shared_lock")

async def async_acquire_shared(hass: HomeAssistant, entry: ConfigEntry) -> SharedRuntime: ...
async def async_release_shared(hass: HomeAssistant, entry_id: str) -> None: ...
```

- [x] `async_acquire_shared` takes `DATA_SHARED_LOCK` (created with `hass.data.setdefault`). If `DATA_SHARED` exists, it adds `entry.entry_id` to `entry_ids` and returns it. Otherwise it builds everything **in the order `async_setup_entry` builds it today**: `MigrationsStore` load, `ActionManager.async_setup`, `ConfigStore.async_load`, the retention migration (Sub-Phase C), the coordinator (`set_trigger_coordinator`, `async_start`), then the purge timer (Sub-Phase C). Then it stores the result and returns it. Building and storing happen under the lock, so two entries set up concurrently create exactly one runtime.
- [x] `async_release_shared` takes the lock, removes the id (a no-op if absent, so calling it twice is safe) and, when `entry_ids` becomes empty, stops the coordinator through `_async_teardown_step`, cancels `unsub_purge` through `_teardown_step` (it is a sync callback), and pops `DATA_SHARED`, so a failure in one step logs instead of aborting the rest. Move both `_teardown_step` and `_async_teardown_step` into `shared_runtime.py` and import them from `__init__.py`.
- [x] `MigrationsStore`: `Store(hass, 1, "abode_security_migrations")`, data `{"done": [...]}`, with methods `is_done(name) -> bool` and `async_mark_done(name)`. Missing or corrupt data counts as empty. Log a warning on corrupt data; don't raise a repair issue, since nothing is lost.
- [x] `async_setup_entry` calls `async_acquire_shared` where it builds the domain dict today. Delete every `hass.data[DOMAIN][...] =` line and the `hass.data.setdefault(DOMAIN, {})` call.
- [x] Every shared-object reader listed in Context reads `hass.data.get(DATA_SHARED)` and handles `None` as "not loaded", the way each reader handles a missing dict key today. `websocket_config_set` stops writing `hass.data[DOMAIN]["config"]`. `_should_trigger` reads `debounce_seconds` from `config_store.get_config()` at the moment of use. The coordinator gets the `ConfigStore` in its constructor: `ActionTriggerCoordinator(hass, action_manager, config_store)`. `config_store` is required and has no default. Don't make it `ConfigStore | None = None` with a hard-coded 1.0 fallback to avoid editing the ~50 constructions in `test_action_trigger.py`: that fallback would silently ignore `config/set`. Add one test-local helper that builds the coordinator with a loaded `ConfigStore` and call it from those sites. `diagnostics.py` reads `entry.runtime_data.schedule_manager` (Sub-Phase B) instead of `hass.data`.
- [x] Port every test listed in Context that reads or writes `hass.data[DOMAIN][...]` to `hass.data[DATA_SHARED]` (shared objects) or `entry.runtime_data` (schedule stack). Keep each test's assertion.

#### Tests (`tests/test_shared_runtime.py`)
- [x] Two acquires for two entry ids, run with `asyncio.gather`, create one `ActionManager`. Patch `custom_components.abode_security.shared_runtime.ActionManager` and count constructions: exactly 1. This needs `shared_runtime.py` to import `ActionManager`, `ActionTriggerCoordinator` and `ConfigStore` at module level.
- [x] Releasing the first of two ids leaves the coordinator running (assert `async_stop` not called). Releasing the second stops it and removes `DATA_SHARED`.
- [x] Releasing an id twice does not raise and does not stop a runtime another id still holds.
- [x] A `_async_teardown_step` failure in the coordinator stop still cancels `unsub_purge`.

### Sub-Phase B: Per-account schedule stack and store

- [x] (done in A) `AbodeSystem` (`models.py`) gains `schedule_manager: ScheduleManager | None = None`, `mode_changer`, `clock`, `schedule_clock` (same optional pattern). `async_setup_entry` builds them where it does today and assigns them to `entry.runtime_data` instead of `hass.data`.
- [x] `SchedulesStore(hass, entry_id, migrations: MigrationsStore)` uses key `f"{STORAGE_KEY_SCHEDULES}.{entry_id}"`. Both new parameters are required and have no defaults. A default `entry_id` would bring back the shared legacy key. Update every `SchedulesStore(` call in `tests/` (`test_schedule_store.py` has 9). Keep `STORAGE_KEY_SCHEDULES` as the legacy name. `async_setup_entry` passes `entry.entry_id` and `shared.migrations`.
- [x] Corrupt-schedules issue per account: `async_raise_corrupt_issue` and `async_clear_corrupt_issue` (`scheduling/repair.py`) take `entry_id` and use issue id `f"{REPAIR_ISSUE_CORRUPT_SCHEDULES}_{entry_id}"` (translation key unchanged). With one fixed id, a clean load of one account's store would clear another account's issue. `async_clear_corrupt_issue` also deletes the old un-suffixed id, so an issue raised before the upgrade does not linger.
- [x] Legacy import, in `SchedulesStore.async_load`: when the per-entry file does not exist, `"schedules"` is not done, and a legacy `abode_security_schedules` file exists, load the legacy data with a read-only `Store(hass, 1, STORAGE_KEY_SCHEDULES)`, save it under the per-entry key, then `async_mark_done("schedules")`. Never write or remove the legacy file. When the per-entry file does not exist and `"schedules"` is done, start empty. The check-import-mark sequence holds `MigrationsStore.lock`, so two accounts set up together import the legacy file once, not once each.
- [x] (done in A) `websocket_schedules._get_schedule_manager` and `websocket_api._get_mode_changer` take `hass`, collect `entry.runtime_data` from loaded `abode_security` entries and return the sole one's object. With zero loaded entries they return `None`. With more than one they return `None` too and log at debug; Phase 3 replaces this with an `entry_id` parameter, and until Phase 9 a second entry cannot exist.
- [x] (done in A) `_async_teardown_runtime(hass, abode_system, entry_id)`: shuts down `abode_system.schedule_manager` first, then events, logout, cleanup (unchanged order), then `await async_release_shared(hass, entry_id)`. `async_unload_entry` passes `entry.entry_id`. The `FAILED_UNLOAD` gate (`return False` before teardown when platforms fail to unload) is unchanged.
- [x] Release on failed setup: HA never calls `async_unload_entry` for an entry whose setup raised, so `async_setup_entry` wraps everything after `async_acquire_shared` in `try/except BaseException`. On any exception, it unloads the platforms if forwarding had started, then runs the full teardown, `await _async_teardown_runtime(hass, abode_system, entry.entry_id)` (schedule manager, events, logout, client cleanup, shared release, each through `_async_teardown_step`), deletes `entry.runtime_data` so a later removal is a no-op, and re-raises. Without this, an entry stuck in `SETUP_RETRY` leaks a client session per attempt and keeps the coordinator and purge timer alive after every other account unloads.
- [x] `async_remove_entry`: runs the teardown as today, then removes the account's schedules store with `Store(hass, 1, schedules_storage_key(entry.entry_id)).async_remove()` and clears its `corrupt_schedule_records_<entry_id>` issue, which no later load would clear. It never touches the legacy file.

#### Tests
- [x] `test_schedule_store.py`: legacy file present and marker not set → the per-entry file holds the legacy pairs, the legacy file's bytes are unchanged (read it before and after and compare), and the marker is set.
- [x] `test_init.py`: one entry, `ScheduleManager.async_setup` patched to raise → setup fails, `DATA_SHARED` is gone, the coordinator's `async_stop` was called and the client's `logout` and `cleanup` were awaited. Without the release, the entry's id stays in `entry_ids` and the coordinator keeps running.
- [x] Legacy file present and marker set → per-entry store starts empty. This is the remove-then-re-add case; without the marker the pairs would come back.
- [x] `test_schedule_store.py`: store A loads a corrupt record, store B loads clean → the issue `corrupt_schedule_records_<A>` still exists. With one shared issue id, B's clean load deletes it and the test fails.
- [x] `test_init.py`: `test_unload_quiesces_schedules_before_the_session` still passes unchanged; it asserts order. Add: removing an entry deletes `abode_security_schedules.<entry_id>` and leaves `abode_security_schedules` in place.
- [x] `test_init.py`: two `MockConfigEntry`s, each added with `add_to_hass` and set up with `hass.config_entries.async_setup(entry.entry_id)`, with the `mock_abode` fixture active and `patch("custom_components.abode_security.PLATFORMS", [])`. Both entries share the one `mock_abode` client, so with platforms forwarded they would collide on unique_ids, which Phase 6 fixes. `single_config_entry` only aborts config flows (`_support_single_config_entry_only` in HA's `config_entries.py`), so both load. Unloading one leaves the shared coordinator running and the other entry's `schedule_manager` not shut down.

### Sub-Phase C: Snapshot retention becomes shared

- [x] `config_store.py`: `DEFAULT_CONFIG` gains `"snapshot_retention_days": DEFAULT_SNAPSHOT_RETENTION_DAYS`. `async_set` and `async_update` raise `ValueError` for values outside 1–365, as they do for unknown keys.
- [x] Retention migration in `async_acquire_shared`, run once on creation: if `"retention"` is not done, copy `entry.options.get(CONF_SNAPSHOT_RETENTION_DAYS)` from the creating entry into the `ConfigStore` when it is a whole number from 1 to 365, then mark done. The options flow's `NumberSelector` stored it as a float (`7.0`), so a whole float counts. Leave `entry.options` as it is (downgrade safety); the options step also carries the key over when it saves, since `async_create_entry(data=...)` replaces the options.
- [x] Move the purge timer into `async_acquire_shared`. Its callback reads `config_store.get_config()["snapshot_retention_days"]` at each run, not at registration, so a change through `config/set` applies at the next run without a reload. Keep the startup run, started with `hass.async_create_background_task` (the runtime outlives any one entry). Store the unsubscribe only in `SharedRuntime.unsub_purge`, not `entry.async_on_unload`.
- [x] `config_flow.py` options step: remove the `snapshot_retention_days` field. Remove its strings from `strings.json` and `translations/en.json`. Keep `CONF_SNAPSHOT_RETENTION_DAYS` in `const.py`; the migration reads it.
- [x] `websocket_config_get` returns `snapshot_retention_days`. `websocket_config_set`'s schema accepts it as `vol.All(int, vol.Range(min=1, max=365))`, optional alongside `debounce_seconds`.

#### Tests
- [x] Creating the shared runtime with an entry whose options hold `snapshot_retention_days: 7` → `ConfigStore` returns 7 and the marker is set. A second creation (simulate restart: tear down, acquire again with options holding 14) keeps 7.
- [x] `config/set` with 0 or 366 returns an error. With 10 it persists, and the next purge run (fire the interval with `async_fire_time_changed`) passes `retention_days=10` to `_purge_old_sync` (patch it and assert the argument).
- [x] `test_config_flow.py`: replace `test_options_flow_includes_snapshot_retention` and `test_options_flow_persists_snapshot_retention` with one test asserting the options form schema has no `snapshot_retention_days` key.
- [x] `test_init.py`: rewrite `test_purge_task_uses_configured_retention` to set 60 through `ConfigStore.async_set("snapshot_retention_days", 60)` instead of `entry.options`. Its assertion (`retention_days == 60`) stays.

### Sub-Phase D: Docs

- [x] `docs/ARCHITECTURE.md`: describe `SharedRuntime`, the reference counting and the lock. Update the teardown paragraphs to say the coordinator and purge timer stop when the **last** entry releases. Replace the sentence that calls `HAClock`, `HAScheduleClock`, `HAModeChanger` "domain-scoped (safe because `manifest.json` declares `single_config_entry: true`)" with their per-entry location. Add the migrations marker store.

### Build Verification (required before marking phase complete)

- [x] `./scripts/check.sh`: zero errors. Read the whole output.
- [x] `uv run pytest -m integration`: no new failures compared with the baseline.
- [x] `cd frontend && npm test` passes.
- [x] Scan pytest output for `never awaited` and `Task was destroyed but it is pending` warnings. Either points at a teardown bug. (The six `never awaited` warnings from `tests/test_entity_lifecycle.py`'s mocks are on the base commit too.)
- [x] `grep -rnE 'hass\.data(\[DOMAIN\]|\.get\(DOMAIN|\.get\("abode_security"|\.setdefault\(DOMAIN)' custom_components/` returns nothing.
- [x] Mark `status: done` only after all of the above pass.

### Manual Verification with MCP Tools

Not run (Docker was unavailable); tracked in [`features/pending.md`](../pending.md#scheduling).

- [ ] Dev instance: with an existing schedule created on `main` (create one first, before switching branches), run `shasum config/.storage/abode_security_schedules`, start this branch, and confirm the schedule still appears in the panel (browser MCP) and the checksum is unchanged. `config/.storage/abode_security_schedules.<entry_id>` exists.
- [ ] Reload the integration twice. Schedules still listed, and the actions trigger still fires (use the panel's Test button on an action).

## Constraints

- Don't change `ScheduleManager`'s internals: this phase only changes who constructs it and where it is kept.
- Never write, rename or delete a legacy storage file.
- One PR into `feature/multi-account`. Commit prefix `refactor:` (the retention move can be its own `feat:` commit in the same PR).
