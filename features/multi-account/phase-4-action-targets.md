---
status: done
---

# Phase 4: Action targets

Replace each action's `modes` + `alarm_entity_ids` with a list of [targets](./README.md#action-targets), each gated by its own panel's mode. Move storage to `abode_security_actions_v2` with a one-time import from the legacy file, which stays untouched. Add `targets` to the `abode_security.action_triggered` payload. Make the existing single-alarm editor write targets, so the frontend keeps working until Phase 8 replaces it.

With one account, every existing action keeps firing exactly as before.

## Context

Read [./README.md](./README.md): **Action targets**, **Migrations**, **Requirements → Actions** and **→ Accounts** (removal).

Phases 2–3 produced:

| What | Where | Take from it |
|---|---|---|
| `SharedRuntime` (`action_manager`, `trigger`, `config_store`, `migrations`) | `shared_runtime.py` | The action stack is shared. `migrations.is_done/async_mark_done` guards the import. |
| `find_abode_alarm_panel(hass, entry_id)` | `helpers.py` | Per-account panel. Use it with an `entry_id`, never without. |
| `resolve_entry(hass, entry_id)`, `loaded_abode_entries(hass)` | `helpers.py` | Entry lookup for WS commands. `resolve_entry(hass, None)` is `None` for zero and for several entries; count with `loaded_abode_entries` to tell them apart. |
| `register_abode_panel(hass, entry, entity_id)` | `tests/common.py` | Tests register each account's panel with it; the per-entry lookup has no entity_id fallback |
| `accounts/list` WS command | `websocket_api.py` | The editor uses it to find the sole account's id |

If any of these is missing or has a different shape, the earlier phases are not done. Stop.

Current state (anchor on symbols):
- `action_manager.py`: `AbodeAction` (fields `id, name, modes, sensor_entity_ids, alarm_entity_ids, enabled, delay_seconds, last_triggered, trigger_count, last_outcome`), `to_dict` / `from_dict` (per-field validation, bad records dropped), `ActionStore` (`Store(hass, 1, "abode_security_actions")`, `{"actions": {...}}`, `corrupt_action_records` repair issue), `VALID_MODES` (an unordered `set`), `ActionManager.async_setup()`, `_validate_action`, `_alarm_target_failure_reason(entity_id)`, `async_audit_alarm_targets` (offenders keyed by `f"{action.name} ({action.id[:8]})"`, values are entity_id lists), `async_create`, `async_update` (`supplies_alarms` logic), `async_get_by_mode`, `async_record_trigger`.
- `action_trigger.py`: `_get_current_mode` (global panel), `_process_sensor_activation` (gates through `async_get_by_mode`), `_delayed_execute` (re-checks `current_action.modes` after the delay), `_execute_action(action, context, current_mode)` (loops `alarm_entity_ids` → `async_arm_alarm`), `_alarm_outcome(triggered, failed)`, `_severity(triggered, failed, mode)`, `_capture_and_fire` (event payload; `alarms_triggered` / `alarms_failed` are entity_id lists, `alarm_failures` is a dict entity_id → reason), `async_fire_test_notification`.
- `test_action_trigger.py` and `test_actions_integration.py` create the panel with `hass.states.async_set` only.
- `helpers.manual_alarm_type_for_entity(hass, entity_id)` parses the alarm type from the unique_id marker `-manual-alarm-`.
- `action_repair.py`: `alarm_failed`, `untriggerable_alarm` issues.
- WS `actions/create|update|test|list`, `entities/alarms`, `modes/list` (`action_count` and `disabled_action_count`) in `websocket_api.py`. `entities/alarms` sets `type` to the **lower-case** unique_id suffix (`"panic"`, `"silent_panic"`, `"medical"`).
- Frontend: `types.ts` `AbodeAction` (`modes`, `alarm_entity_ids`), `AlarmEntity {entity_id, name, type: string}`. There is no `AlarmType` type yet. `action-editor.ts` builds `modes` checkboxes and a single-select alarm radio group with a notification-only choice, and its `_populateForm` takes `alarm_entity_ids.slice(0, 1)`. `modes-tab.ts` lists actions per mode. `actions-tab.ts` shows action rows.
- Blueprint `blueprints/abode_security_notification.yaml` reads `trigger.event.data.mode`, `action_id`, `action_name`, `sensor_*`, `snapshot_*`, `camera_entity_id`.

## Structure

```
custom_components/abode_security/
  action_manager.py              # update (ALREADY EXISTS): ActionTarget, AbodeAction.targets, v2 store key, validation, drop-entry
  const.py                       # update (ALREADY EXISTS): MAX_TARGETS
  action_migration.py            # new: v1 record parsing + conversion to targets
  shared_runtime.py              # update (ALREADY EXISTS): pass migrations + entry id to ActionManager.async_setup
  action_trigger.py              # update (ALREADY EXISTS): per-target gating, execution, payload
  action_repair.py               # update (ALREADY EXISTS): action_no_targets + migration issues
  helpers.py                     # update (ALREADY EXISTS): alarm_switch_entity_id(hass, entry_id, alarm_type); find_abode_alarm_panel entry_id required, prefix fallback deleted
  websocket_api.py               # update (ALREADY EXISTS): targets schema; entities/alarms + modes/list per account
  __init__.py                    # update (ALREADY EXISTS): async_remove_entry drops targets
  strings.json                   # update (ALREADY EXISTS): new repair issue strings
  translations/en.json           # update (ALREADY EXISTS): same
frontend/src/
  types.ts                       # update (ALREADY EXISTS): AlarmType, ActionTarget, Account, AbodeAction.targets, AlarmEntity fields
  api.ts                         # update (ALREADY EXISTS): fetchAccounts
  action-editor.ts               # update (ALREADY EXISTS): same UI, saves targets
  modes-tab.ts                   # update (ALREADY EXISTS): per-mode action list from targets
  actions-tab.ts                 # update (ALREADY EXISTS): mode chips from targets
  __tests__/test-helpers.ts      # update (ALREADY EXISTS): action fixture uses targets; accounts/list default; alarm fixtures carry config_entry_id
  __tests__/action-editor.test.ts  # update (ALREADY EXISTS): targets payload
  __tests__/modes-tab.test.ts    # update (ALREADY EXISTS): fixtures use targets
custom_components/abode_security/www/abode-security-panel.js  # update (ALREADY EXISTS): rebuilt bundle (CI fails on a stale one)
tests/
  test_action_migration.py       # new
  test_action_manager.py         # update (ALREADY EXISTS)
  test_action_trigger.py         # update (ALREADY EXISTS)
  test_actions_integration.py    # update (ALREADY EXISTS): ported to targets
  test_socketio_push.py          # update (ALREADY EXISTS): its async_create call uses targets
  test_websocket_api.py          # update (ALREADY EXISTS)
  test_services_fire_test_notification.py  # update (ALREADY EXISTS)
  test_init.py                   # update (ALREADY EXISTS): removal drops targets
docs/notifications.md            # update (ALREADY EXISTS): targets field, mode/severity rules
docs/ARCHITECTURE.md             # update (ALREADY EXISTS): action model section
```

## Implementation Checklist

> **Remember**: update these checkboxes as you complete each task.

### Baseline Test Verification (before starting implementation)

- [x] `./scripts/check.sh` passes. Read the whole output.
- [x] `uv run pytest -m integration` with the mock server running. Note the baseline.
- [x] `cd frontend && npm test` passes.

### Sub-Phase A: Model and v2 store

> Don't keep `modes` or `alarm_entity_ids` on `AbodeAction` "for compatibility". Two sources of truth for gating is the bug this phase removes. The only code that knows the v1 shape is `action_migration.py`.

> Removing the fields breaks every caller, and each commit must pass `check.sh`. So this sub-phase also switches the `actions/create|update` schemas to `targets` (Sub-Phase E's first item), makes `actions/test` fire alarm targets (Sub-Phase C), and ports every existing test to targets. The trigger keeps the global mode gate here, applied to "any target has the mode"; Sub-Phase C replaces it with per-target gating.

- [x] `ActionTarget` dataclass as in the README, with `to_dict` / `from_dict`. `from_dict` rejects: a non-string or empty `config_entry_id`; an `alarm_type` that is neither `None` nor in `TRIGGERABLE_ALARM_TYPES`; `modes` empty or outside `VALID_MODES`. Store `modes` deduplicated, in the order of a new `MODE_ORDER = ("standby", "home", "away")` in `action_manager.py` (`VALID_MODES` is a set and has no order).
- [x] `AbodeAction`: remove `modes` and `alarm_entity_ids`, add `targets: list[ActionTarget]`. `from_dict` requires 1–`MAX_TARGETS` targets (add `MAX_TARGETS` to `const.py` with the README's value), each valid, with no duplicate `(config_entry_id, alarm_type)`. An invalid record is dropped and reported through the existing `corrupt_action_records` path.
- [x] `ActionStore` key becomes `"abode_security_actions_v2"` (constant `STORAGE_KEY_V2`). Keep `STORAGE_KEY = "abode_security_actions"` as the legacy name.
- [x] `ActionManager._validate_action` validates targets the same way. `_alarm_target_failure_reason(target: ActionTarget)` checks that `target.config_entry_id` is an `abode_security` config entry (loaded or not; otherwise the target can never match) and, for a target with an `alarm_type`, that `alarm_switch_entity_id(hass, target.config_entry_id, target.alarm_type)` resolves to a registered, enabled switch. As today (#193), create and update reject a supplied target that fails this check, and the audit (`async_audit_alarm_targets`) raises `untriggerable_alarm` for stored targets that don't resolve, keyed by `f"{action.name} ({action.id[:8]})"` as today. Each offender value is the target label `f"{config_entry_id}:{alarm_type}"`, since an unresolved target has no entity_id.
- [x] `helpers.alarm_switch_entity_id(hass, entry_id, alarm_type) -> str | None`: the registry entry with domain `switch`, platform `DOMAIN`, `config_entry_id == entry_id`, whose unique_id contains `MANUAL_ALARM_UNIQUE_ID_MARKER` followed by `alarm_type.lower()`. It must keep working after Phase 6 changes the prefix in front of the marker; match on the marker, never on `area_1`.
- [x] Replace `async_get_by_mode` with `async_get_for_sensor(entity_id) -> list[AbodeAction]` (enabled actions whose `sensor_entity_ids` contain it). Gating moves to the trigger (Sub-Phase C).
- [x] `async_create` / `async_update` take `targets: list[dict]` instead of `modes` and `alarm_entity_ids`. Remove the `supplies_alarms` special case; `async_update` still validates targets only when the caller supplies them, so a stored action with an unresolvable target stays disableable. (Clearing `action_no_targets_<id>` on save is done in Sub-Phase D, which creates that issue.)

#### Tests (`test_action_manager.py`)
- [x] Round-trip: an action with two targets on different entries survives save → reload with targets in order.
- [x] Rejections, one test each: zero targets, `MAX_TARGETS + 1` targets, duplicate `(entry, alarm_type)`, empty `modes`, `alarm_type="SMOKE"`. Each asserts the record is dropped on load and rejected by `async_create`.
- [x] Two targets on the **same** entry with different alarm types are accepted.
- [x] `alarm_switch_entity_id` finds the switch whose unique_id is `area_1-manual-alarm-panic` **and** one whose unique_id is `aabbccddeeff-manual-alarm-panic` (the Phase 6 format), each under its own entry.

### Sub-Phase B: Legacy import

```python
# action_migration.py
class V1Conversion(NamedTuple):
    actions: list[AbodeAction]
    unresolved: list[str]   # names of actions with an alarm that could not be resolved
    truncated: list[str]    # names of actions cut down to MAX_TARGETS
    dropped: str | None     # records failing v1 validation; "all" for an unreadable file

def convert_v1_records(
    hass: HomeAssistant, raw: dict[str, Any], default_entry_id: str
) -> V1Conversion: ...
```

- [x] Parse each v1 record with the v1 rules: move today's `modes` / `alarm_entity_ids` validation from `AbodeAction.from_dict` into this module unchanged. Records that fail v1 validation are skipped and counted, as the v1 loader does today, and reported by a one-shot `action_migration_records_dropped` issue (error, not fixable, placeholder `count`) rather than `corrupt_action_records`, which the next clean v2 load would clear. A legacy file without the `{"actions": {...}}` shape imports nothing and raises that issue with `count: "all"`. `convert_v1_records` returns that count so `async_setup` raises the migration issues itself, after the v2 save and the marker. A converted action over `MAX_TARGETS` keeps the first `MAX_TARGETS` targets and its name goes in `truncated`, reported by its own `action_migration_targets_truncated` issue (warning, not fixable, placeholders `actions`, `max`; added in Sub-Phase C) since the unresolved issue's reason would be wrong for it. The migration issues are one-shot (the import never re-runs), and their text says to ignore them once fixed.
- [x] For each v1 action: every `alarm_entity_id` is looked up in the entity registry. `config_entry_id` = the registry entry's `config_entry_id`, `alarm_type` = `manual_alarm_type_for_entity` (Sub-Phase A removed that helper as unused; this sub-phase brings it back to `helpers.py`), `modes` = the v1 `modes`. Deduplicate on `(config_entry_id, alarm_type)`.
- [x] An `alarm_entity_id` that does not resolve (missing, not ours, untriggerable type) is left out and the action's name goes in the second return value.
- [x] A v1 action whose converted target list is empty becomes one target `{config_entry_id: default_entry_id, alarm_type: None, modes: v1 modes}`. That is exactly what a notification-only v1 action was, and the fallback for one whose alarms were all unresolvable.
- [x] Keep `id`, `name`, `sensor_entity_ids`, `enabled`, `delay_seconds`, `last_triggered`, `trigger_count`, `last_outcome` unchanged.
- [x] Wire it into `ActionManager.async_setup(migrations: MigrationsStore | None = None, entry_id: str | None = None)` (optional, so tests and callers that only need the v2 store can skip the import); `async_acquire_shared` passes `shared.migrations` and the creating entry's id. When the v2 file does not exist, `"actions"` is not done, and the legacy file exists, read the legacy file with a read-only `Store(hass, 1, STORAGE_KEY)`, convert, save v2, mark done. If any names came back unresolved, raise the repair issue `action_migration_alarm_unresolved` (not fixable, warning) listing them; its strings land here rather than in Sub-Phase D, with the code that raises it. Never write or remove the legacy file.

#### Tests (`tests/test_action_migration.py`)
- [x] A v1 action with `alarm_entity_ids=["switch.abode_alarm_panic_alarm"]` (registered, unique_id `area_1-manual-alarm-panic`, entry A) and `modes=["away"]` → one target `{A, "PANIC", ["away"]}`.
- [x] A v1 notification-only action (`alarm_entity_ids=[]`, `modes=["home","away"]`) → `{default, None, ["home","away"]}`.
- [x] A v1 action whose only alarm entity is not in the registry → the event-only fallback target, its name in the unresolved list, and the repair issue raised.
- [x] After `async_setup`, the legacy file's bytes are unchanged and the marker is set. A second `async_setup` (marker set, v2 present) does not re-read the legacy file (patch the read-only Store's `async_load` and assert not called).

### Sub-Phase C: Per-target gating and execution

```python
# action_trigger.py
@dataclass
class TargetResult:
    target: ActionTarget
    panel_entity_id: str | None
    mode: str | None            # the panel's mode at evaluation time, None if no panel
    outcome: str                # "armed" | "failed" | "event_only" | "skipped"
    # The switch and failure reason are reported through alarms_triggered /
    # alarms_failed / alarm_failures, so a TargetResult does not repeat them.

def matching_targets(hass: HomeAssistant, action: AbodeAction) -> list[tuple[ActionTarget, str]]:
    """Targets whose panel is currently in one of their modes, paired with that mode, in stored order."""
```

- [x] `matching_targets` reads each target's panel with `find_abode_alarm_panel(hass, target.config_entry_id)` and maps it through `STATE_TO_MODE`. A target whose panel is missing or in an unmapped state never matches.
- [x] `_process_sensor_activation`: replace the global `_get_current_mode` gate with `async_get_for_sensor` + `matching_targets`. An action with no matching target is skipped with a debug log (as "no alarm panel found" is today). Delete `_get_current_mode`.
- [x] With `_get_current_mode` gone, `find_abode_alarm_panel` has no caller without an id. Make `entry_id: str` required and delete the `entry_id=None` branch together with its `alarm_control_panel.abode*` prefix fallback and the docstring text about it. `grep -rn "find_abode_alarm_panel(hass)\|find_abode_alarm_panel(self._hass)" custom_components/` returns nothing. (`test_helpers.py::test_without_entry_keeps_prefix_fallback` tested the removed branch and goes with it.)
- [x] `_delayed_execute`: after the delay, re-read the action (as today) and recompute `matching_targets`. Execute only the targets that still match; if none do, skip as today's mode re-check does.
- [x] `_execute_action(action, context, matched)`: for each matched target with an `alarm_type`, resolve `alarm_switch_entity_id` and call the existing `async_arm_alarm`. An unresolvable switch is a failure with reason `"switch_not_found"`, recorded in `alarms_failed` and `alarm_failures` under the target label `f"{config_entry_id}:{alarm_type}"` (there is no entity_id). Targets with `alarm_type=None` get outcome `event_only`. Every target that did not match gets outcome `skipped`, with its panel's current mode.
- [x] Overall `alarm_outcome` = `_alarm_outcome(triggered, failed)` over the alarm-bearing matched targets, unchanged in meaning. `alarms_triggered` / `alarms_failed` stay lists and `alarm_failures` stays a dict keyed like `alarms_failed`.
- [x] Payload: add `targets: [{config_entry_id, panel_entity_id, mode, alarm_type, outcome}]` for **every** target, skipped ones included, in stored order. Top-level `mode` = the mode of the first matched target. `severity = _severity(triggered, failed, sev_mode)`, where `sev_mode` is `"away"` if any matched target's mode is `"away"`, else the top-level `mode`. A camera snapshot is taken when any matched target's mode is `home` or `away` (it used to follow the single global mode).
- [x] `actions/test` fires every target that has an `alarm_type`, regardless of mode, as it fires every alarm today. Its result keeps the current shape. (Done in Sub-Phase A.)
- [x] `async_fire_test_notification(action_id, sensor_entity_id, mode)` arms nothing (as today). The payload's `targets` lists every target with `outcome: "event_only"` and `mode` set to the service's `mode`.
- [x] One `helpers.alarm_type_from_unique_id(unique_id)` parses the alarm type after the marker; `manual_alarm_type_for_entity` and `entities/alarms` both use it.

#### Tests (`test_action_trigger.py`)
- [x] Two targets: A in `away`, B in `home`, with panels A=`armed_away`, B=`disarmed`. A sensor fires → only A's switch is turned on. Payload `targets` is `[{A, …, "armed"}, {B, …, mode: "standby", "skipped"}]`. Top-level `mode == "away"`.
- [x] Both panels match → both switches turned on, `alarm_outcome == "armed"`, `severity == "critical"`.
- [x] Event-only target in `away` with panel A=`armed_away` → no switch call, event fired, `severity == "high"`, `alarm_outcome == "none"`.
- [x] No target matches → no event at all (assert with `async_capture_events` that zero events fired).
- [x] Delay: target matches at trigger, panel moves to `disarmed` during the delay → nothing fires after the delay.
- [x] A's switch is not registered → outcome `failed` with `switch_not_found`, B still armed, `alarm_outcome == "partial"`.
- [x] The fired event's `targets` lists every target of the action with `outcome: "event_only"` and `mode` equal to the service's `mode`. In `test_action_trigger.py`, not `test_services_fire_test_notification.py`: that file tests only the service shim against a mocked coordinator.
- [x] Every existing test that built actions with `modes` / `alarm_entity_ids` (in `test_action_trigger.py`, `test_actions_integration.py`, `test_socketio_push.py`, `test_action_manager.py`, `test_websocket_api.py`) is ported to targets and keeps its original assertion. Tests that set the panel only through `hass.states.async_set` register it with `register_abode_panel` under the target's entry. Don't delete one to make the suite pass. (Ported in Sub-Phase A; here the `test_coordinator_get_mode_*` tests move to `matching_targets`, and the integration payload-key set gains `targets`.)
- [x] Migration: actions cut at `MAX_TARGETS` raise `action_migration_targets_truncated`, not the unresolved issue. `alarm_type_from_unique_id` parses both unique_id formats.

### Sub-Phase D: Account removal drops targets

- [x] `ActionStore.async_drop_entry_targets(entry_id) -> list[AbodeAction]` removes that entry's targets from every action, sets `enabled=False` on each action left with zero targets, saves once, and returns the actions left with zero targets. It saves only when something changed, so removing an account with no actions does not create the v2 file.
- [x] A disabled action may hold zero targets: `AbodeAction.from_dict` accepts an empty list when `enabled` is false (`parse_targets(..., allow_empty=True)`), else the next load would drop the emptied action as corrupt along with its issue. `async_update` rejects enabling an action with no targets, and `actions/toggle` returns that as `validation_error`. Create and update still require 1–`MAX_TARGETS` supplied targets.
- [x] `action_repair.async_raise_no_targets_issue(hass, action_id, action_name)` raises `action_no_targets_<action_id>` (not fixable, warning, persistent since only removal raises it, placeholder `action_name`); `async_clear_no_targets_issue(hass, action_id)` deletes it.
- [x] `ActionManager.async_drop_entry_targets(entry_id)` calls the store method and raises the issue for each returned action.
- [x] `async_remove_entry` (`__init__.py`) calls `ActionManager.async_drop_entry_targets` when `hass.data.get(DATA_SHARED)` exists. When it doesn't (this was the last entry, so `async_release_shared` already ran), it builds a temporary `ActionStore(hass)`, calls `async_load`, then `async_drop_entry_targets`, and raises the issue for each returned action. The drop must happen in both cases.
- [x] The issue is cleared when the action is deleted or saved with at least one target.
- [x] `strings.json` and `translations/en.json`: issue strings for `action_no_targets` (placeholder `action_name`). The migration issues' strings landed in Sub-Phase B.

#### Tests
- [x] Remove entry B with two entries loaded: an action targeting A and B keeps only A. An action targeting only B is disabled, and the issue `action_no_targets_<id>` exists.
- [x] Remove the last entry: the v2 file on disk no longer contains that entry's targets (read the store data after removal).
- [x] `test_action_manager.py`: the emptied action survives a reload, cannot be enabled, and its issue clears on save with a target and on delete; dropping nothing writes nothing.

### Sub-Phase E: WebSocket and frontend adapter

- [x] `actions/create` / `actions/update` schemas: replace `modes` and `alarm_entity_ids` with `vol.Required("targets")` (optional on update), a list of 1–`MAX_TARGETS` `{config_entry_id: str, alarm_type: vol.Any(None, vol.In(TRIGGERABLE_ALARM_TYPES)), modes: [vol.In(VALID_MODES)] (1–3)}`. `actions/list` / `get` return `targets`. (Done in Sub-Phase A.)
- [x] `entities/alarms` items gain `config_entry_id` and `account_title`. Keep `entity_id`, `name`, `type`. A switch with no `abode_security` config entry is left out, since a target has to name its account.
- [x] `modes/list` counts for the resolved entry (both `action_count` and `disabled_action_count`): actions with a target on that entry whose `modes` contain the mode.
- [x] `types.ts`: `type AlarmType = 'PANIC' | 'SILENT_PANIC' | 'MEDICAL'`, `ActionTarget {config_entry_id: string; alarm_type: AlarmType | null; modes: Mode[]}`, `Account {config_entry_id: string; title: string; username: string | null; panel_entity_id: string | null; loaded: boolean}` (the `accounts/list` item), `AbodeAction.targets: ActionTarget[]`, `AlarmEntity.config_entry_id: string`, `AlarmEntity.account_title: string`. Add `fetchAccounts(hass): Promise<Account[]>` to `api.ts` (`abode_security/accounts/list`, returns `response.accounts`).
- [x] `action-editor.ts`: **keep the current UI** (Phase 8 replaces it). As built: the alarm is preselected once `entities/alarms` has loaded, since `_populateForm` runs before it; with no alarm selected the target keeps `targets[0].config_entry_id` when editing and only falls back to `soleAccountId` (fetched at save time) for a new action, so an event-only target on a second account is not moved; with no account at all, save shows "No Abode account is loaded". A stored alarm whose switch `entities/alarms` doesn't list (disabled, account not loaded) is shown checked as "<Type> (switch not available)" and kept on save unless the user picks another alarm or "None", so an edit never quietly turns an alarm action notification-only. `_populateForm` reads `modes` from `targets[0]` and preselects the alarm whose `config_entry_id` matches `targets[0].config_entry_id` and whose `type.toUpperCase()` matches `targets[0].alarm_type`. Save builds `targets: [{config_entry_id: selectedAlarm?.config_entry_id ?? soleAccountId, alarm_type: (selectedAlarm?.type.toUpperCase() as AlarmType) ?? null, modes}]`; `entities/alarms` sends the type lower-case and the backend schema accepts only upper-case. `soleAccountId` is the `config_entry_id` of the first `loaded` account from `fetchAccounts`. If the action being edited has more than one target, save sends `[editedTarget, ...targets.slice(1)]`, so extra targets survive an edit. Any later target with the same `(config_entry_id, alarm_type)` as `editedTarget` is dropped from that list before sending: the backend rejects duplicate pairs, and the edited choice wins. Frontend test: an action with Panic + Medical on one account, first target switched to Medical, sends exactly one Medical target.
- [x] `__tests__/test-helpers.ts`: `createMockHass`'s default `callWS` has no branch for `abode_security/accounts/list`, so it falls through to `{ success: true }`, `response.accounts` is `undefined`, and every editor test saves `config_entry_id: undefined`. Add a default branch returning `{ accounts: [{ config_entry_id: 'entry-1', title: 'Home', username: 'test@example.com', panel_entity_id: 'alarm_control_panel.abode_alarm', loaded: true }] }`. Give each `createMockAlarms()` item `config_entry_id: 'entry-1', account_title: 'Home'`, and make `createMockAction()` default to `targets: [{ config_entry_id: 'entry-1', alarm_type: 'PANIC', modes: ['away'] }]`.
- [x] `modes-tab.ts`: the per-mode filter (`action.modes.includes(modeId)`) becomes "any target has the mode". `actions-tab.ts`: the mode chips (`action.modes.map`) show the union of target modes in `MODES` order. Both use one `actionModes(action)` helper in `types.ts`.
- [x] `cd frontend && npm run build` and commit `custom_components/abode_security/www/abode-security-panel.js`. The `frontend-build` job in `tests.yaml` fails when the committed bundle differs from a fresh build.

#### Tests
- [x] `test_websocket_api.py`: create with targets → list returns them. Create with the old `modes` field → schema error. `entities/alarms` items carry `config_entry_id`. Also: `modes/list` ignores another account's targets, and `entities/alarms` skips a switch with no account.
- [x] Frontend (`action-editor.test.ts`): with `entities/alarms` returning `type: "panic"`, saving an action with that alarm selected sends `{targets: [{config_entry_id, alarm_type: "PANIC", modes}]}`. Sending `"panic"` fails the assertion. Editing an action with two targets and saving keeps the second target in the payload. Also: the duplicate-pair drop, notification-only on the first loaded account, and no loaded account.

### Sub-Phase F: Docs

- [x] `docs/notifications.md`: document `targets`, the outcome values, and the `mode` / `severity` rules from the README. State that an action fires no event when no target matches.
- [x] `docs/ARCHITECTURE.md`: action model section (targets, per-target gating, v2 store, migration).

### Build Verification (required before marking phase complete)

- [x] `./scripts/check.sh`: zero errors. Read the whole output.
- [x] `uv run pytest -m integration`: no new failures compared with the baseline. `test_actions_integration.py` must be ported, not skipped. (110 passed; the 8 `test_socketio_push.py` failures are the local-only baseline ones. `test_actions_integration.py`'s account is now LOADED, since `modes/list` counts only the resolved account's targets.)
- [x] `cd frontend && npm test`, plus lint, format check, typecheck and build as CI runs them (`.github/workflows/tests.yaml`). `git diff --exit-code custom_components/abode_security/www/` is clean after the build.
- [x] `grep -rn "alarm_entity_ids\|\.modes\b" custom_components/ frontend/src/` matches only `action_migration.py`, target-level `.modes`, and schedule code. (Also the `modes/list` response field, CSS class names and test assertions that the old fields are absent.)
- [x] Mark `status: done` only after all of the above pass.

### Manual Verification with MCP Tools

Skipped: no Docker in this environment. Tracked in `features/pending.md`.

- [ ] Dev instance on `main`: create two actions, one with Panic in Away, one notification-only in Home, and run `shasum config/.storage/abode_security_actions`. Switch to this branch and run `docker compose restart homeassistant`. Both actions appear unchanged in the panel (browser MCP), the checksum is unchanged, and `config/.storage/abode_security_actions_v2` exists.
- [ ] Use each action's Test button. The Panic one turns on the panic switch, and the notification-only one fires the event (watch Developer tools → Events for `abode_security.action_triggered` and check the `targets` field).

## Constraints

- The legacy actions file is read-only.
- Every field of today's event payload keeps its name, type and meaning. `targets` is additive.
- One PR into `feature/multi-account`. Commit prefix `feat:`. Sub-phases are separate commits.
