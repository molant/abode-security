---
status: done
---

# Phase 6: Unique ids

Make every entity unique_id and device identifier this integration creates distinct across accounts, and rename existing registry entries in place, so current users keep their entity_ids, history, areas and customisations.

Several ids today are the same on every account:
- `alarm.id` is the literal `"area_1"` (`abode/devices/alarm.py`, `id(area)`). Confirmed in the production registry: `switch.abode_alarm_panic_alarm` has unique_id `area_1-manual-alarm-panic`.
- The panel device is keyed `(DOMAIN, "area_1")`.
- The connection-status device is keyed `(DOMAIN, "abode_system")`.
- Abode device ids such as `SR:PIR` (the panel's built-in sensor) or Z-Wave ids repeat across accounts. They are used as device identifiers `(DOMAIN, device.id)`.

## Context

Read [./README.md](./README.md): **Requirements → Entities** and **Migrations**.

This phase runs after Phases 2–5 so every earlier phase is tested on the old ids first.

Earlier phases produced:

| What | Where | Take from it |
|---|---|---|
| `helpers.alarm_switch_entity_id(hass, entry_id, alarm_type)` | `helpers.py` (Phase 4) | Matches on the `-manual-alarm-` marker, so it survives the prefix change. Its tests include a MAC-prefixed unique_id. |
| `AbodeSystem` with the schedule fields | `models.py` (Phase 2) | This phase adds `panel_mac` to the same dataclass |
| `async_setup_entry` order: login, `entry.runtime_data`, `async_acquire_shared`, schedule stack, `async_forward_entry_setups` | `__init__.py` (Phase 2) | The registry migration slots in before `async_forward_entry_setups` |

If any of these is missing or has a different shape, the earlier phases are not done. Stop.

Current id formats (anchor on symbols; verify each before changing it):

| Entity / device | Code | Current format |
|---|---|---|
| Alarm panel entity | `AbodeAlarm` via `AbodeDevice.__init__` (`entity.py`) | unique_id `alarm.uuid` (MAC, already unique). **Keep.** |
| Device entities | `AbodeDevice.__init__` | unique_id `device.uuid` (32-hex, unique). **Keep.** Device identifier `(DOMAIN, device.id)`: **change** |
| Alarm-attached entities (manual alarm, CMS, test-mode switches) | `AbodeAlarmAttachedEntity` (`entity.py`), `switch.py` | device identifier `(DOMAIN, alarm.id)`. Unique_ids `f"{alarm.id}-manual-alarm-{type.lower()}"`, `f"{alarm.id}-{suffix}"`: **change** |
| Automation switches | `AbodeAutomation*` (`entity.py`) | unique_id `automation.id`: **change** |
| Device sensors | `sensor.py` | unique_id `f"{device.uuid}-{key}"`. **Keep.** |
| Connection-status sensor | `sensor.py` | unique_id `f"{abode.uuid or username}-connection-status"` (login uuid, per user). **Keep.** Device identifier `(DOMAIN, "abode_system")`: **change** |

`sensor.py` already holds a legacy unique_id migration for the connection sensor. Read it as a pattern for registry migration, and leave it working.

Tests that pin today's formats: `tests/test_constants.py` (`TEST_MODE_UID`, the CMS `*_UID` constants, `AUTOMATION_UID`; `ALARM_DEVICE_ID = "area_1"` is the Abode device id, which keeps its value), used by `test_switch_unique_ids.py`, `test_cms_settings_switches.py` and `test_switch.py` (`AUTOMATION_UID` only). `test_socketio_push.py` uses `AUTOMATION_UID` as the automation's Abode id in a pushed event, not as a unique_id: give that value its own constant (`AUTOMATION_ABODE_ID`) before changing `AUTOMATION_UID`. `test_alarm_attached_entity.py` (`identifiers == {(DOMAIN, "area_1")}`). The mock and fixture panel MAC is `00:11:22:33:44:55` (`tests/fixtures/login.json`), so `panel_mac` is `001122334455` in tests that load the JSON fixtures (aioresponses or the mock server). Tests that use the `mock_abode` fixture (`tests/conftest.py`) get `mock_alarm.uuid = "test_alarm_uuid"`, so their `panel_mac` is `test_alarm_uuid`. Assert on that value there, and don't change the fixture to make the two agree.

## Structure

```
custom_components/abode_security/
  models.py                      # update (ALREADY EXISTS): AbodeSystem.panel_mac property
  entity.py                      # update (ALREADY EXISTS): device identifiers; automation unique_id
  switch.py                      # update (ALREADY EXISTS): manual alarm + CMS unique_ids
  sensor.py                      # update (ALREADY EXISTS): system device identifier
  registry_migration.py          # new: async_migrate_registry(hass, entry, panel_mac, automation_ids)
  __init__.py                    # update (ALREADY EXISTS): run migration before async_forward_entry_setups
tests/
  test_registry_migration.py     # new
  test_constants.py              # update (ALREADY EXISTS): pinned switch unique_ids in MAC format
  test_switch_unique_ids.py      # update (ALREADY EXISTS): _build_data provides panel_mac; manual-alarm format test
  test_alarm_attached_entity.py  # update (ALREADY EXISTS): identifiers in MAC format
docs/ARCHITECTURE.md             # update (ALREADY EXISTS): id formats table
```

## Implementation Checklist

> **Remember**: update these checkboxes as you complete each task.

### Baseline Test Verification (before starting implementation)

- [x] `./scripts/check.sh` passes. Read the whole output.
- [x] `uv run pytest -m integration` with the mock server running. Note the baseline.
- [x] `cd frontend && npm test` passes.
- [x] Read-only check against production with `mcp__home-assistant__ha_get_entity`: confirm the current unique_ids of `switch.abode_alarm_panic_alarm` and `switch.abode_alarm_test_mode`, and of one Abode automation switch if any exists. If a format differs from the table above, stop and update this spec first.

### Sub-Phase A: New formats

> Don't delete and recreate registry entries, and don't let HA create new ones next to the old. Either loses entity_id customisations, areas and history links. Migration only ever *renames* `unique_id` / `identifiers` on the existing entry.

- [x] `AbodeSystem.panel_mac -> str`: `self.abode.get_alarm().uuid` (`Alarm.uuid` in `abode/devices/alarm.py` is `self.mac.replace(':', '').lower()`). It raises `RuntimeError` if `get_alarm()` returns `None`, since every caller runs after login. Don't fall back to `"area_1"` or the username: a fallback would bring back the collision this phase removes.
- [x] Manual-alarm switch unique_id → `f"{panel_mac}-manual-alarm-{type.lower()}"`. CMS and test-mode switches → `f"{panel_mac}-{suffix}"`. Keep each suffix exactly as it is today: the comment on the CMS switch about issue #7 pins them.
- [x] Automation switch unique_id → `f"{panel_mac}-automation-{automation.id}"`.
- [x] Device identifiers: alarm device and alarm-attached entities → `(DOMAIN, panel_mac)`. Other Abode devices → `(DOMAIN, f"{panel_mac}-{device.id}")`. Connection-status device → `(DOMAIN, f"{panel_mac}-system")`. Grep `identifiers=` and `via_device` across `custom_components/abode_security/` and update every one, so no `via_device` points at an old identifier.

### Sub-Phase B: Registry migration

```python
# registry_migration.py
async def async_migrate_registry(
    hass: HomeAssistant, entry: ConfigEntry, panel_mac: str, automation_ids: set[str]
) -> None:
    """Rename this entry's old-format unique_ids and device identifiers. Idempotent."""
```

- [x] Entities: `er.async_migrate_entries(hass, entry.entry_id, callback)`. The callback returns `{"new_unique_id": ...}` for:
  - a `switch` whose unique_id starts with `"area_"` followed by digits and `-` → replace that prefix with `f"{panel_mac}-"`
  - a `switch` whose unique_id is in `automation_ids` → `f"{panel_mac}-automation-{old}"`. Match against the account's automation ids, not by shape alone.
  - anything else → `None`
- [x] Before each rename, check `er.async_get(hass).async_get_entity_id(domain, DOMAIN, new_unique_id)` (a registry method, not a module function). If the new id already exists (a half-finished earlier run), log a warning naming both entity_ids and skip that entry. Never raise.
- [x] Devices: for each device of this entry (`dr.async_entries_for_config_entry`), compute the new identifier set. Only rewrite identifiers whose first element is `DOMAIN`, and copy other tuples as they are. The rules, in this order:
  - `"area_<n>"` → `panel_mac`
  - `"abode_system"` → `f"{panel_mac}-system"`
  - an id equal to `panel_mac`, or already starting with `f"{panel_mac}-"`, is left unchanged
  - any other id → `f"{panel_mac}-{id}"`

  The third rule is what makes this idempotent. Without it, the second run turns the migrated panel device `panel_mac` into `f"{panel_mac}-{panel_mac}"`. Call `dr.async_update_device(device.id, new_identifiers=...)` only when the set differs. Catch `dr.DeviceIdentifierCollisionError`, log a warning naming the device, and continue, the same way the entity collision rule works.
- [x] Call it in `async_setup_entry` after login (so `panel_mac` is known) and **before** `async_forward_entry_setups`, with `automation_ids = {a.id for a in await abode_client.get_automations()}`. Otherwise platforms register the new ids first and HA creates duplicates. If `get_alarm()` is `None` there, raise `ConfigEntryNotReady` first, so the entry retries instead of failing on `panel_mac`'s `RuntimeError`.

#### Tests (`tests/test_registry_migration.py`)
- [x] Seed the entity registry with `switch.abode_alarm_panic_alarm` (unique_id `area_1-manual-alarm-panic`, `name="Custom"`, `area_id="garage"`) under entry A. Run the migration → the same `entity_id` now has unique_id `aabbccddeeff-manual-alarm-panic`, with `name` and `area_id` unchanged.
- [x] Run it twice → the second run changes nothing. Assert no `async_update_entity` and no `async_update_device` calls on the second run, and the panel device's identifiers are still exactly `{(DOMAIN, "aabbccddeeff")}`.
- [x] Two entries A and B, each with `area_1-test-mode`, migrated with their own MACs → two distinct unique_ids, both entity_ids kept. The registry holds one `(switch, abode_security, area_1-test-mode)` at a time, so seed B's entity after A is migrated.
- [x] Device `(DOMAIN, "area_1")` becomes `(DOMAIN, "aabbccddeeff")` with the same `device.id` (HA's device id), so entities stay attached.
- [x] Collision: the new unique_id already exists → warning logged, old entry untouched, no exception.
- [x] An automation switch with unique_id `"7"` and `automation_ids={"7"}` becomes `aabbccddeeff-automation-7`. With `automation_ids=set()` it is left alone.
- [x] An action target's manual-alarm switch, registered with the `area_1-` prefix, still resolves through `helpers.alarm_switch_entity_id` after the migration.
- [x] Entry setup with an old-format switch in the registry renames it rather than registering a second entity.
- [x] `tests/test_constants.py`: change `TEST_MODE_UID`, the CMS `*_UID` constants and `AUTOMATION_UID` to the MAC formats (`001122334455-…`). `test_switch_unique_ids.py`: `_build_data()` sets `panel_mac = "001122334455"`; add a test that `AbodeManualAlarmSwitch` gets `001122334455-manual-alarm-panic`. Without the code change these assertions see `area_1-…` and fail.
- [x] `test_alarm_attached_entity.py`: the expected identifiers become `{(DOMAIN, "001122334455")}`.

### Sub-Phase C: Docs

- [x] `docs/ARCHITECTURE.md`: a table of unique_id and device identifier formats (the "Current id formats" table above, with the new formats), and the registry migration and its ordering before `async_forward_entry_setups`.

### Build Verification (required before marking phase complete)

- [x] `./scripts/check.sh`: zero errors. Read the whole output.
- [x] `uv run pytest -m integration`: no new failures compared with the baseline.
- [x] `cd frontend && npm test` passes.
- [x] Mark `status: done` only after all of the above pass.

### Manual Verification with MCP Tools

Skipped: no Docker in this environment. Tracked in `features/pending.md`.

- [ ] Dev instance started on `main` first (so the registry holds the old formats), then on this branch. In Settings → Entities, every Abode entity keeps its entity_id and none shows "This entity is no longer being provided". The HA log has no `already exists` / duplicate unique_id lines.

## Constraints

- Entity unique_ids that are already unique (`alarm.uuid`, `device.uuid`, device sensors, connection sensor) don't change.
- Going back to v1.2.x after this migration recreates the old-format entities as new entries and leaves the migrated ones unavailable. Phase 9 puts this in the beta release notes. Don't try to make the migration reversible.
- One PR into `feature/multi-account`. Commit prefix `fix:` (these are collision fixes).
