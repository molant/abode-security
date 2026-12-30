---
status: done
---

# Phase 5: Services and events

Let every account-scoped service address one account through an optional `config_entry_id`, and add `config_entry_id` to the schedule events. Today `services._get_abode_system` returns whichever entry it finds first, so with two accounts a service call could act on the wrong one.

## Context

Read [./README.md](./README.md): **Requirements → Services** and **→ Schedules**.

Earlier phases produced:

| What | Where | Take from it |
|---|---|---|
| `resolve_entry(hass, entry_id)`, `loaded_abode_entries(hass)` | `helpers.py` | Given an id: that loaded entry or `None`. Given `None`: the sole loaded entry or `None`, for zero **and** for several. Use `len(loaded_abode_entries(hass))` to pick between `config_entry_required` and `config_entry_not_loaded`. |
| `ScheduleManager(..., entry_id=...)` | `scheduling/manager.py` | The manager knows its account |
| `SharedRuntime.trigger` | `shared_runtime.py` | `fire_test_notification` already reads it (Phase 2) |

If any of these is missing or has a different shape, the earlier phases are not done. Stop.

Current state:
- `services.py`: service names and schemas near the top (`change_setting`, `capture_image`, `trigger_automation`, `trigger_alarm`, `acknowledge_alarm`, `dismiss_alarm`, `enable_test_mode`, `disable_test_mode`, `fire_test_notification`). `_get_abode_system(hass)` takes the first entry with `runtime_data`. `_create_service_handler` builds the acknowledge, dismiss and test-mode handlers. `_change_setting`, `_trigger_alarm_handler`, `_capture_image` and `_trigger_automation` call `_get_abode_system` themselves. `_capture_image` and `_trigger_automation` then filter the call's `entity_id`s against that one system's `entity_ids`, so today they only reach the first account's entities. Registration happens in `setup_services`.
- `test_services_null_safety.py` patches `_get_abode_system` with a `return_value` and calls `_trigger_alarm_handler` with a plain-dict `call.data`, so a new parameter does not break it.
- `services.yaml` describes the fields. `strings.json` and `translations/en.json` hold service and exception strings.
- `ScheduleManager._fire_event` builds the `abode_security.schedule_*` payload. `ScheduleManager._raise_fire_failed_issue` passes the placeholders `schedule_name`, `action`, `error`.

## Structure

```
custom_components/abode_security/
  services.py                    # update (ALREADY EXISTS): ATTR_CONFIG_ENTRY_ID on the account-scoped schemas, resolution + errors; entity-routed capture/automation
  services.yaml                  # update (ALREADY EXISTS): config_entry_id field with config_entry selector
  strings.json                   # update (ALREADY EXISTS): field strings, config_entry_required / config_entry_not_loaded, `account` placeholder
  translations/en.json           # update (ALREADY EXISTS): same
  helpers.py                     # update (ALREADY EXISTS): EntryLogAdapter
  scheduling/manager.py          # update (ALREADY EXISTS): config_entry_id in _fire_event payload, account placeholder, log prefix
tests/
  test_services_multi_account.py # new
  test_schedule_runtime.py       # update (ALREADY EXISTS): payload, placeholder and log-prefix assertions
docs/configuration.md            # update (ALREADY EXISTS): config_entry_id on the account-scoped services
docs/ARCHITECTURE.md             # update (ALREADY EXISTS): services section, schedule event fields
docs/notifications.md            # update (ALREADY EXISTS): config_entry_id in the schedule event table
```

## Implementation Checklist

> **Remember**: update these checkboxes as you complete each task.

### Baseline Test Verification (before starting implementation)

- [x] `./scripts/check.sh` passes. Read the whole output.
- [x] `uv run pytest -m integration` with the mock server running. Note the baseline.
- [x] `cd frontend && npm test` passes.

### Sub-Phase A: Service routing

> Don't keep a "first entry" fallback anywhere. With two loaded accounts and no `config_entry_id`, the call fails. Picking one silently is the bug.

- [x] `ATTR_CONFIG_ENTRY_ID = "config_entry_id"`. Add `vol.Optional(ATTR_CONFIG_ENTRY_ID): cv.string` to the schema of every account-scoped service listed in the README's **Requirements → Services**.
- [x] Replace `_get_abode_system(hass)` with `_get_abode_system(hass, entry_id: str | None) -> AbodeSystem`. It raises `ServiceValidationError(translation_domain=DOMAIN, translation_key=...)`:
  - `config_entry_not_loaded` when an id is given and `resolve_entry` returns `None`
  - `config_entry_required` when no id is given and more than one `abode_security` entry is loaded
  - `config_entry_not_loaded` when no id is given and none is loaded (replacing today's log-and-return)
- [x] `_change_setting`, `_trigger_alarm_handler` and the `_create_service_handler` handler pass `call.data.get(ATTR_CONFIG_ENTRY_ID)`. Their "not configured" log-and-return (and `_trigger_alarm_handler`'s "Abode integration is not configured" error) are replaced by the errors above: a service call that does nothing should say so.
- [x] `_capture_image` and `_trigger_automation` stop calling `_get_abode_system`. They loop over every loaded `abode_security` entry and dispatch the signal for each requested `entity_id` found in that entry's `runtime_data.entity_ids`. No new field.
- [x] `services.yaml`: each account-scoped service gets `config_entry_id` with `selector: config_entry: integration: abode_security`, `required: false`. Add the field's name and description strings, and the two exception messages, to `strings.json` and `translations/en.json`.

#### Tests (`tests/test_services_multi_account.py`)

Don't build these entries with the `mock_abode` fixture. It patches the one `Client` class, so every entry would share one mock and "A's client not called" could never fail. Instead, for each entry: `MockConfigEntry(domain=DOMAIN, state=ConfigEntryState.LOADED, title=...)`, `add_to_hass`, and `entry.runtime_data = Mock(abode=<its own Mock with AsyncMock methods>, entity_ids=set(...))`. Register the services with `setup_services(hass)` and call them through `hass.services.async_call(..., blocking=True)`.

- [x] Two loaded entries, `trigger_alarm` with `config_entry_id=B` → B's client `trigger_alarm` is called and A's is not (separate `AsyncMock` per entry).
- [x] Two loaded entries, `trigger_alarm` without the field → `ServiceValidationError` with `translation_key == "config_entry_required"`, and neither client called.
- [x] One loaded entry, without the field → that entry's client called (backward compatible).
- [x] Unknown id → `config_entry_not_loaded`.
- [x] No loaded entry, field omitted → `config_entry_not_loaded` (today the call logs and returns).
- [x] Parametrize the "two entries, field omitted" case over every account-scoped service, so a service left on the old lookup fails the test.
- [x] Two loaded entries, `capture_image` with an entity_id that belongs to B → the `abode_camera_capture_<entity_id>` signal is sent (patch `async_dispatcher_send`) and no error is raised. On the first-entry lookup the entity is filtered out and nothing is sent.

### Sub-Phase B: Schedule event fields

- [x] `ScheduleManager._fire_event` adds `config_entry_id` (its `entry_id`) to every `abode_security.schedule_fired`, `.schedule_skipped` and `.schedule_failed` payload. Existing fields don't change.
- [x] `docs/notifications.md`: the schedule event table lists `config_entry_id` on all three events.
- [x] Repair issue ids `schedule_fire_failed_<pair_id>` don't change (pair ids are UUIDs). `_raise_fire_failed_issue` adds the placeholder `account`, the entry title from `self._entry_title()` (Sub-Phase C), and the issue strings use it, so the message says which account.

#### Tests
- [x] `test_schedule_runtime.py`: a fired arm's event carries `config_entry_id` equal to the manager's entry_id.
- [x] `test_schedule_runtime.py`: a failed arm raises `schedule_fire_failed_<pair_id>` whose `translation_placeholders["account"]` equals the entry title.

### Sub-Phase C: Per-account log prefix

Implements README **Requirements → Logging**.

- [x] `helpers.EntryLogAdapter(logging.LoggerAdapter)`: built with `EntryLogAdapter(logger, title)`, its `process` returns `(f"[{title}] {msg}", kwargs)`.
- [x] `ScheduleManager` builds `self._log = EntryLogAdapter(_LOGGER, title)` in `__init__`, with the title of the entry for its `entry_id`, and uses `self._log` for every log call. (`HAModeChanger` does not log.) Look the title up with `hass.config_entries.async_get_entry(entry_id)`. When that returns `None` (unit tests that pass a bare id string), use the `entry_id` itself as the title rather than raising. The `account` placeholder in Sub-Phase B uses the same rule. Put the lookup in one private method, `_entry_title()`, and call it from both places.

#### Tests
- [x] `test_schedule_runtime.py`: with `caplog`, a skipped arm logs a line that starts with `[<entry title>]`. Without the adapter the prefix is missing and the test fails.

### Sub-Phase D: Docs

- [x] `docs/configuration.md`: one "Choosing the account" section, ahead of the service sections, documents the optional `config_entry_id` on `change_setting`, `trigger_alarm`, acknowledge/dismiss and `enable_test_mode` / `disable_test_mode`, and when it is required. (`change_setting` has no section of its own there to carry it.)
- [x] `docs/ARCHITECTURE.md`: services section (entry resolution and its two errors, entity-routed `capture_image` / `trigger_automation`) and the `config_entry_id` field on schedule events.

### Build Verification (required before marking phase complete)

- [x] `./scripts/check.sh`: zero errors. Read the whole output.
- [x] `uv run pytest -m integration`: no new failures compared with the baseline.
- [x] `cd frontend && npm test` passes.
- [x] The parametrized "two entries, field omitted" test passes for every account-scoped service. (A grep for `async_entries(DOMAIN)` is no check here: `_debug_logging_enabled` and the entity-routed handlers legitimately loop over all entries.)
- [x] Mark `status: done` only after all of the above pass.

### Manual Verification with MCP Tools

Skipped: no Docker in this environment. Tracked in `features/pending.md`.

- [ ] Dev instance → Developer tools → Actions. `abode_security.enable_test_mode` shows an optional account picker, and calling it without one still works with the single mock account.

## Constraints

- Service names, and existing field names and types, are unchanged.
- One PR into `feature/multi-account`. Commit prefix `feat:`.
