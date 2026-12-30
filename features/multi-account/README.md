---
status: in-progress
issue: 325
feature: multi-account
title: Multiple Abode accounts
phases: 9
---

# Multiple Abode accounts

> **Progress tracking**: update the checkboxes in the phase files as you go. Start with `/spec-implement features/multi-account/phase-1-shared-registration.md`.

## Goal

Let one Home Assistant instance run several Abode accounts (one base unit each) with every feature of this integration, and let a single action trigger alarms on more than one panel.

## How the work ships

- Every phase is one PR into `feature/multi-account`, never into `main`.
- With one account configured, phases 1–8 must leave the integration behaving exactly as on `main`, apart from the items under [User-visible changes before phase 9](#user-visible-changes-before-phase-9). Phase 9 removes `"single_config_entry": true` and is the first point where a second account can be added.
- Betas are cut from `feature/multi-account` with `scripts/create-prerelease.sh`, after phase 9 only.
- Before each phase starts: `git fetch origin`, rebase `feature/multi-account` onto `origin/main`, run the baseline, and push with `--force-with-lease`. Then branch the phase from it. Fixes landing on `main` while this runs, such as #326, come in this way.
- After that rebase, re-read the phase's **Context** section against the code. If `main` changed something it describes (a symbol, a field, a test name), update the phase file in the phase PR before writing code. Don't code against a stale description.

## Concepts

### Account
A config entry of domain `abode_security`: one Abode login, one base unit, one `alarm_control_panel` entity. "Account", "entry" and "panel" mean the same scope throughout this spec. Code identifies an account by `entry.entry_id`. It is called `config_entry_id` in stored data, WebSocket **results** and service fields, and `entry_id` as a WebSocket **request** parameter (`modes/*`, `schedules/*`).

### Shared runtime vs per-account runtime

| Shared (one per HA instance) | Per account (`entry.runtime_data`) |
|---|---|
| `ActionManager` and its store | `AbodeSystem` (Abode client, polling, events) |
| `ActionTriggerCoordinator` | `ScheduleManager` + `SchedulesStore` |
| `ConfigStore` (`debounce_seconds`, `snapshot_retention_days`) | `HAModeChanger`, `HAClock`, `HAScheduleClock` bound to that panel |
| Snapshot folder and its daily purge timer | |
| Sidebar panel, static route, WebSocket commands, services | |

The shared runtime lives at `hass.data[DOMAIN]` as one `SharedRuntime` object (defined in Phase 2). The first entry to set up creates it and the last entry to unload or be removed tears it down. WebSocket commands and services register once per HA process in `async_setup`, as on `main`. The sidebar panel and static route register once per process from the first `async_setup_entry`, guarded by a flag (Phase 1).

### Action targets
An action fires when one of its sensors goes `off` → `on`, which is unchanged. What changes is what happens next. The action-level `modes` and `alarm_entity_ids` fields are replaced by a list of **targets**:

```python
@dataclass
class ActionTarget:
    config_entry_id: str            # the account whose panel this target belongs to
    alarm_type: str | None          # "PANIC" | "SILENT_PANIC" | "MEDICAL", or None = event only
    modes: list[str]                # non-empty subset of {"standby", "home", "away"}
```

- Sensors can be any HA `binary_sensor`, from any account or integration, as today.
- Each target is gated by **its own panel's** current mode. When a sensor fires, the targets whose panel is in one of their `modes` "match". Targets that don't match are skipped, and the others still fire.
- An action with no matching target does nothing: no event, no snapshot.
- A matching target with an `alarm_type` turns on that account's manual-alarm switch for that type. The switch is found through the entity registry by `config_entry_id` and the `-manual-alarm-<type>` unique_id marker, never by a stored entity_id. A matching target with `alarm_type: None` fires the event only.
- An action has 1 to `MAX_TARGETS` targets (`MAX_TARGETS = 8`), and no two targets share the same `(config_entry_id, alarm_type)` pair. The model allows two alarm types on one panel, because legacy actions can hold several alarm switches. The Phase 8 editor offers one alarm choice per account card, and an action that already holds more targets is shown and saved without losing any (see Phase 8).
- Storage moves to the new key `abode_security_actions_v2`. The legacy `abode_security_actions` file is read once, converted, and **left untouched** (see [Migrations](#migrations)).

### Migrations
Every migration writes a new key and leaves the legacy file exactly as it was, so a beta tester who goes back to v1.2.x finds their pre-upgrade data. A shared marker store `abode_security_migrations` (`Store` version 1, data `{"done": ["schedules", "actions", "retention"]}`) records which migrations ran, so a legacy file is never imported twice. Without it, a removed-then-re-added account would bring back stale schedules.

| Migration | Phase | Source → destination | Runs when |
|---|---|---|---|
| `schedules` | 2 | `abode_security_schedules` → `abode_security_schedules.<entry_id>` | first setup of an entry while `"schedules"` is not in `done` and the legacy file exists |
| `retention` | 2 | `entry.options["snapshot_retention_days"]` → `ConfigStore["snapshot_retention_days"]` | shared runtime creation while `"retention"` is not in `done` |
| `actions` | 4 | `abode_security_actions` (v1 shape) → `abode_security_actions_v2` | shared runtime creation while `"actions"` is not in `done` and the legacy file exists |
| unique_ids / device identifiers | 6 | entity and device registry, in place | every entry setup. It's idempotent: only rewrites entries still on the old format |

The registry migration in Phase 6 is the one migration that **cannot** leave the old state untouched, because HA keeps one registry. Its consequence for a downgrade goes in the beta release notes ([Phase 9](./phase-9-enable.md)).

### User-visible changes before phase 9
- Phase 2: snapshot retention leaves the options flow and becomes a shared setting, changed through `abode_security/config/set` (UI in Phase 8).
- Phase 4: the action editor writes targets. With one account it looks the same as before.
- Phase 5: services accept an optional `config_entry_id`, an account-scoped service called while no account is loaded raises `config_entry_not_loaded` instead of logging and returning, and events gain entry fields.
- Phase 8: the sidebar panel takes the Option B layout ([mockup](https://claude.ai/artifact/WvuG1BzvV4cZpgaCps7wqh)).

## Requirements

### Accounts
- Any number of accounts can be configured. Every test that needs "more than one" uses two.
- The config flow's unique_id is the username, lower-cased and stripped, so `A@x.com` and `a@x.com ` are the same account (Phase 9).
- Removing an account deletes its schedules store, drops its targets from every action (an action left with zero targets is disabled and raises the `action_no_targets_{action_id}` repair issue), and leaves other accounts running untouched.
- Unloading one account (reload, options change) must not stop the shared action trigger while another account is loaded.

### Schedules
- Each account has its own schedules, stored under `abode_security_schedules.<entry_id>` and run by its own `ScheduleManager`, which only arms and disarms its own panel.
- Schedule events (`abode_security.schedule_fired`, `.schedule_skipped`, `.schedule_failed`) gain `config_entry_id`.

### Actions
- [Action targets](#action-targets) as above.
- The `abode_security.action_triggered` event keeps every field it has today, with the same meaning where one target fired, and gains `targets`: a list of `{config_entry_id, panel_entity_id, mode, alarm_type, outcome}`, one per target, where `outcome` is `"armed" | "failed" | "event_only" | "skipped"`. The top-level `mode` is the mode of the first matching target in stored order. `severity` is the highest severity across matching targets. `docs/notifications.md` documents both rules.

### Services
- Every service that acts on an account (`change_setting`, `trigger_alarm`, `acknowledge_alarm`, `dismiss_alarm`, `enable_test_mode`, `disable_test_mode`) accepts an optional `config_entry_id`. With exactly one loaded account it may be omitted. With more than one, omitting it raises `ServiceValidationError` with translation key `config_entry_required`. An unknown or unloaded id raises `ServiceValidationError` with key `config_entry_not_loaded`.
- `capture_image` and `trigger_automation` take an `entity_id` and route to that entity's own account; they get no new field.

### Entities
- Manual-alarm, CMS and test-mode switch unique_ids change from `area_1-<suffix>` to `<panel_mac>-<suffix>`, where `<panel_mac>` is `alarm.uuid` (the MAC with colons removed, lower-case). Automation switches change from `<automation.id>` to `<panel_mac>-automation-<automation.id>`.
- The panel device identifier changes from `(DOMAIN, "area_1")` to `(DOMAIN, <panel_mac>)`. The connection-status device identifier changes from `(DOMAIN, "abode_system")` to `(DOMAIN, "<panel_mac>-system")`.
- Existing users keep their entity_ids, history, areas and customisations. The registry entries are renamed in place, never deleted and recreated.

### Frontend (Option B)
- No account selector. The Modes tab shows one card per account: account title, username, panel entity, live mode, the three mode cards with switch buttons, and that account's Home schedules.
- The Actions tab is one list across all accounts with a **Triggers** column (one chip per target: `<account title> · <alarm label or "Event only"> · <modes>`) and a panel filter (All + one chip per account, hidden with one account).
- The action editor picks sensors first (any `binary_sensor`, tagged with its source account or integration), then one card per account with a checkbox, an alarm choice (Panic, Silent panic, Medical, Event only) and "Only when <account> is in" mode chips.
- The Cameras tab gains a "Keep snapshots for N days" field bound to `snapshot_retention_days`.

### Authorization
- Unchanged: every mutating WebSocket command stays `@require_admin`. Read commands keep their current admin or non-admin status. The new `entry_id` parameters accept only `abode_security` entries. Any other id returns the error `not_found`.
- `accounts/list` is a non-admin read, like `modes/list`, but returns `username` only when `connection.user.is_admin`; for non-admins the field is `null`. Non-admin users of the sidebar panel see account titles, not Abode login emails.

### Logging
- Log lines from a per-account component include the entry title (`[%s]` prefix with `entry.title`), so two accounts' logs can be told apart. Never log the password. Usernames are already in entry titles and may appear.

## Phases

| Phase | Title | Delivers |
|-------|-------|----------|
| 1 | [Phase 1: Shared registration](./phase-1-shared-registration.md) | Sidebar panel and static route registered once per process |
| 2 | [Phase 2: Runtime split](./phase-2-runtime-split.md) | Shared runtime, per-account schedules, storage and retention migrations |
| 3 | [Phase 3: Panel per account](./phase-3-panel-per-account.md) | Schedules, mode changes and modes/schedules WS scoped to one account's panel |
| 4 | [Phase 4: Action targets](./phase-4-action-targets.md) | Targets model, actions v2 store + migration, per-target gating, event `targets` |
| 5 | [Phase 5: Services and events](./phase-5-services-and-events.md) | `config_entry_id` on services, entry fields on schedule events, per-account log prefix |
| 6 | [Phase 6: Unique ids](./phase-6-unique-ids.md) | Collision-free unique_ids and device identifiers, registry migration |
| 7 | [Phase 7: Second mock account](./phase-7-second-mock-account.md) | Mock server with two logins, two-account integration tests |
| 8 | [Phase 8: Frontend](./phase-8-frontend.md) | Option B layout: grouped Modes, unified Actions, multi-target editor, retention field |
| 9 | [Phase 9: Enable](./phase-9-enable.md) | `single_config_entry` removed, username normalised, docs, first beta |

## Links

- Issue: [#325](https://github.com/molant/abode-security/issues/325). Earlier single-entry decision: #5.
- Mockup: https://claude.ai/artifact/WvuG1BzvV4cZpgaCps7wqh (Option B is the chosen layout)
- Design and data flow: [`docs/ARCHITECTURE.md`](../../docs/ARCHITECTURE.md). Event payload: [`docs/notifications.md`](../../docs/notifications.md)
- Dev environment and quality gates: [`CLAUDE.md`](../../CLAUDE.md)

## Testing Tools

| MCP Server | Tool Prefix | Use For |
|-----------|-------------|---------|
| Browser MCP | `mcp__browsermcp__browser` | Manual checks of the sidebar panel against the dev instance at http://localhost:8123 (admin/admin), instead of hand-written Playwright scripts |
| Home Assistant (production) | `mcp__home-assistant__*` | **Read-only** checks of the real entity registry (e.g. `ha_get_entity` to confirm unique_id formats). Never call a tool that writes, restarts, reloads, installs or deploys. Never use it to test a change: that is what the dev instance is for. |

## Logging & Diagnostics

| Log Source | Location | Format | What to Check |
|-----------|----------|--------|---------------|
| Dev HA log | `docker compose logs homeassistant` (from `./scripts/dev.sh`) | HA text log | `ERROR`/`WARNING` lines from `custom_components.abode_security`, and any `Platform abode_security does not generate unique IDs` or `already exists` line, which signals a unique_id or device collision |
| pytest | console | text | warnings summary at the end: a new `RuntimeWarning: coroutine ... was never awaited` is a real bug |
| Frontend tests | `cd frontend && npm test` console | text | failures and `console.error` lines |
| Dev HA storage | `config/.storage/` in the repo (mounted as `/config` by `docker-compose.yml`) | JSON | Legacy files (`abode_security_actions`, `abode_security_schedules`) keep the same `shasum` across an upgrade, and new keys (`abode_security_actions_v2`, `abode_security_schedules.<entry_id>`, `abode_security_migrations`) appear. Read these files; never edit them by hand. |
