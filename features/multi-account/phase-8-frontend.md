---
status: pending
---

# Phase 8: Frontend

Build the Option B layout from the [mockup](https://claude.ai/artifact/WvuG1BzvV4cZpgaCps7wqh): a Modes tab grouped by account, one Actions list with a Triggers column and a panel filter, an action editor that targets several panels, and the snapshot retention field on the Cameras tab.

With one account, the Modes tab looks as it does today (no account header), the Actions filter is hidden, and the editor shows a single account card.

## Context

Read [./README.md](./README.md): **Action targets**, **Requirements → Frontend (Option B)**. Open the mockup's three "Option B" boards before writing any markup (a `claude.ai/artifact` link: open it with the browser MCP, not a web fetch). Option A on the same canvas was rejected; don't build its header dropdown. If the mockup can't be opened, the README's **Requirements → Frontend (Option B)** text and this file are the full specification. Don't invent a layout beyond them, and say in the PR that the mockup was not checked.

Earlier phases produced:

| What | Where | Take from it |
|---|---|---|
| `abode_security/accounts/list` → `{accounts: [{config_entry_id, title, username, panel_entity_id, loaded}]}` | `websocket_api.py` (Phase 3) | The source of account cards and filter chips |
| `entry_id` on `modes/list`, `modes/set`, `schedules/*` | `websocket_api.py`, `websocket_schedules.py` (Phase 3) | Every per-account call sends it from now on |
| `targets` on actions; `entities/alarms` items carry `config_entry_id`, `account_title` | Phase 4 | The editor's data model |
| `fetchAccounts`, `Account`, `AlarmType`, `ActionTarget`, `AbodeAction.targets` | `frontend/src/api.ts`, `types.ts` (Phase 4) | Reuse. Don't redefine. |
| `config/get` + `config/set` handle `snapshot_retention_days` (1–365) | Phase 2 | Retention field |
| `createMockHass` default `accounts/list` (one loaded account, `entry-1`), alarm and action fixtures with `config_entry_id` | `frontend/src/__tests__/test-helpers.ts` (Phase 4) | Two-account tests pass a `callWS` override that returns two accounts. The default stays at one, so the existing one-account tests keep asserting today's layout. |
| Mock server with two accounts | Phase 7 | Develop and verify against two accounts |

If any of these is missing or has a different shape, the earlier phases are not done. Stop.

`entities/sensors` items today are `{entity_id, name, state, area}`: nothing tells the frontend which account or integration a sensor comes from, and the frontend `HomeAssistant` type has no entity registry.

Current frontend (Lit, `frontend/src`): `abode-panel.ts` (tabs Modes / Actions / Cameras), `modes-tab.ts` (mode cards, `_panelEntityId` from `fetchModes`, renders `<abode-schedules-section .hass>`), `schedules-section.ts` / `schedule-row.ts`, `actions-tab.ts` (action rows, recent triggers), `action-editor.ts` (sensor search list, modes checkboxes, single-select alarm radio group with a notification-only choice), `cameras-tab.ts`, `form-controls.ts`, `day-chip-picker.ts`, `abode-modal.ts`. Tests: `frontend/src/__tests__/*.test.ts` (`@open-wc/testing`, web-test-runner). **Prettier is pinned to `~3.8.3`**: don't bump it. Node comes from `frontend/.nvmrc`.

## Structure

```
custom_components/abode_security/
  websocket_api.py               # update (ALREADY EXISTS): entities/sensors items gain source
tests/
  test_websocket_api.py          # update (ALREADY EXISTS): source field test
frontend/src/
  api.ts                         # update (ALREADY EXISTS): entry_id params on fetchModes/setMode/schedule calls; setIntegrationConfig; AbodeIntegrationConfig.snapshot_retention_days
  types.ts                       # update (ALREADY EXISTS): SensorEntity.source
  abode-panel.ts                 # update (ALREADY EXISTS): fetch accounts once, pass to tabs
  modes-tab.ts                   # update (ALREADY EXISTS): one account section per account
  account-modes.ts               # new: one account's header + mode cards + schedules section
  schedules-section.ts           # update (ALREADY EXISTS): entryId property, passed to every schedules call
  actions-tab.ts                 # update (ALREADY EXISTS): Triggers column, panel filter
  action-editor.ts               # update (ALREADY EXISTS): sensors step + per-account target cards
  target-card.ts                 # new: one account's checkbox, alarm choice, mode chips
  cameras-tab.ts                 # update (ALREADY EXISTS): retention field
  __tests__/account-modes.test.ts     # new
  __tests__/target-card.test.ts       # new
  __tests__/modes-tab.test.ts         # update (ALREADY EXISTS)
  __tests__/actions-tab.test.ts       # update (ALREADY EXISTS)
  __tests__/action-editor.test.ts     # update (ALREADY EXISTS)
  __tests__/cameras-tab.test.ts       # update (ALREADY EXISTS)
  __tests__/schedules-section.test.ts # update (ALREADY EXISTS): entryId on every call
  __tests__/abode-panel.test.ts       # update (ALREADY EXISTS): accounts fetched once
custom_components/abode_security/www/abode-security-panel.js  # update (ALREADY EXISTS): rebuilt bundle (CI fails on a stale one)
```

## Implementation Checklist

> **Remember**: update these checkboxes as you complete each task.

### Baseline Test Verification (before starting implementation)

- [x] `./scripts/check.sh` passes. Read the whole output.
- [x] `uv run pytest -m integration` with the mock server running. Note the baseline (133 passed).
- [x] `cd frontend && npm test`, then lint, format check, typecheck and build as `.github/workflows/tests.yaml` runs them. Note the baseline.

### Sub-Phase A: Data layer

- [x] `websocket_entities_sensors`: each item gains `source: str`, the title of the config entry when the registry entry's `platform == DOMAIN` (via `config_entry_id`), else the registry `platform`, else `"other"` for sensors with no registry entry. `types.ts`: `SensorEntity.source?: string`.
- [x] `api.ts`: `fetchModes(hass, entryId)`, `setMode(hass, entryId, modeId)`, and every schedule function take `entryId` and send it as `entry_id`. `AbodeIntegrationConfig` gains `snapshot_retention_days: number`. Add `setIntegrationConfig(hass, patch: Partial<Pick<AbodeIntegrationConfig, 'debounce_seconds' | 'snapshot_retention_days'>>): Promise<AbodeIntegrationConfig>` for `config/set`. Change the existing signatures in place (no optional `entryId`), so the compiler finds every call site.
- [x] `abode-panel.ts` fetches `fetchAccounts` once on connect and passes the `loaded` accounts (`Account[]`) to the tabs as an `accounts` property. Not-loaded accounts are left out of every tab.

#### Tests
- [x] `test_websocket_api.py`: `entities/sensors` returns `source` = the entry title for an `abode_security` binary sensor and `"zha"` for one registered with platform `zha`.
- [x] `abode-panel.test.ts`: `accounts/list` is called once on connect, and a `loaded: false` account is not passed to the tabs.

### Sub-Phase B: Modes tab grouped by account

- [x] `account-modes.ts`: header (title, username when not `null`; non-admins get `null`, so the username line is omitted for them, `panel_entity_id`, live mode pill read from `hass.states[panel_entity_id]`, as `modes-tab.ts` does today since #124), the three mode cards with switch buttons and action counts (from `fetchModes(entryId)`), and `<abode-schedules-section .entryId>`. Carry over the existing switch-confirmation modal and error handling from `modes-tab.ts` unchanged.
- [x] `modes-tab.ts` renders one `account-modes` per account, in `accounts/list` order. With exactly one account, the header row is not rendered, so the tab matches today's layout.
- [x] `schedules-section.ts` takes `entryId` and passes it to every call. New schedules are created on that account.

#### Tests
- [x] Two accounts → two sections, each calling `modes/list` with its own `entry_id` (assert the WS messages). The second section's Switch button sends `modes/set` with the second id.
- [x] One account → no element with the account header's role or class, and the existing modes-tab assertions still pass.
- [x] A schedule created from the second section is sent with the second `entry_id`.

### Sub-Phase C: Actions list

- [x] `actions-tab.ts`: add a Triggers column. One chip per target: `${accountTitle} · ${alarmLabel ?? "Event only"} · ${modes joined with ", "}`, with alarm labels Panic / Silent panic / Medical. A target whose `config_entry_id` is not among loaded accounts shows `Unknown account · …` in a warning colour. Keep the existing enable toggle, Test, Edit, Delete and copy-id controls and their aria-labels.
- [x] Panel filter above the list: All + one chip per account, as real `<button aria-pressed>`, hidden with one account. Filtering keeps actions with at least one target on the chosen account.
- [ ] Recent triggers: when the event's `targets` field is present, show per-target outcomes (e.g. "Garage · Panic, House skipped: in Home"). Deferred to #359: actions don't store per-target outcomes, so `actions/list` has nothing to show.

#### Tests
- [x] An action with targets on two accounts renders two chips with the right text.
- [x] The filter for account B hides an action targeting only A. One account → no filter buttons rendered.

### Sub-Phase D: Action editor

> The editor must not drop targets it can't display. Two kinds exist:
> - A second target on one account (migrated legacy actions). The **first** target for that account, in stored order, fills the card. Every later one is listed read-only under that card ("Also triggers: Medical · Away").
> - A target whose `config_entry_id` is not among the loaded accounts (an account in setup retry or disabled). It has no card. List it read-only above the cards as "Unavailable account · <alarm label> · <modes>".
>
> Both kinds go back unchanged on save, in their stored positions relative to each other. Building the payload only from checked cards loses them.

- [ ] Step 1, Sensors: the existing search list, with a source tag per sensor showing its `source` (Sub-Phase A). The selection rules don't change.
- [ ] Step 2, Panels to trigger: one `target-card` per loaded account, containing a checkbox (with a `<label>`), an alarm radio group (Panic, Silent panic, Medical, Event only), and "Only when <title> is in" mode toggles (Standby / Home / Away as `<button aria-pressed>`). A card's controls are disabled while its checkbox is off.
- [ ] Validation, shown inline with `role="alert"`: at least one card checked; every checked card has at least one mode. The save payload is one target per checked card plus the preserved extra targets.
- [ ] With one account the step shows one card, checked by default for new actions.
- [ ] Remove the old modes checkboxes and the single alarm radio group. They are replaced, not kept beside the cards.
- [ ] Reuse `form-controls.ts` where it already has the control, instead of new styles.

#### Tests (`target-card.test.ts`, editor tests)
- [ ] Checking B's card, choosing Silent panic and Away, then saving sends `targets` containing `{B, "SILENT_PANIC", ["away"]}`.
- [ ] A checked card with no mode blocks save and shows the alert.
- [ ] Editing an action with two targets on A (Panic, Medical) keeps both in the payload after changing the name only.
- [ ] Editing an action with a target on an entry id that `accounts/list` doesn't return (or returns with `loaded: false`) keeps that target in the payload after changing the name only.
- [ ] Keyboard: every control in a card is reachable with Tab, and mode toggles flip with Space (`sendKeys`).

### Sub-Phase E: Cameras tab retention field

- [ ] A "Keep snapshots for N days" number field (1–365) at the top of `cameras-tab.ts`. Its value comes from `config/get` and it saves on change through `setIntegrationConfig`. An out-of-range value shows an inline error and isn't sent. A server error is shown with `role="alert"`.

#### Tests
- [ ] Entering 10 sends `config/set` with `snapshot_retention_days: 10`. Entering 0 sends nothing and shows the error.

### Build Verification (required before marking phase complete)

- [ ] `cd frontend && npm test`, then lint, format check (Prettier 3.8.x), typecheck and build, all clean.
- [ ] `npm run build` and commit `custom_components/abode_security/www/abode-security-panel.js`; `git diff --exit-code custom_components/abode_security/www/` is clean afterwards.
- [ ] `./scripts/check.sh`: zero errors. Read the whole output.
- [ ] `uv run pytest -m integration`: no new failures compared with the baseline.
- [ ] Mark `status: done` only after all of the above pass.

### Manual Verification with MCP Tools

Phase 9 has not removed `single_config_entry` yet. To see two accounts in the dev instance, temporarily delete that line from `manifest.json` locally (don't commit it), run `docker compose restart homeassistant` (HA reads the manifest only at startup), and add the second mock account (`test2@example.com` / `testpassword2`) through Settings → Devices & services with the browser MCP.

- [ ] With `mcp__browsermcp__browser` on http://localhost:8123/abode_security:
  - Modes shows two account sections, and switching the second account's mode changes only its pill.
  - Actions shows the Triggers chips, and the filter works.
  - Create an action with sensors from both accounts and targets on both. It saves, and reopening the editor shows the same selection.
- [ ] Take screenshots of the Modes tab, Actions tab and editor with two accounts, and attach them to the PR as `pr-body.md` describes for images.
- [ ] Restore `manifest.json` and confirm one-account mode still looks like today's layout.

## Constraints

- No account selector anywhere (Option A was rejected).
- Mutating calls keep their admin requirement. The UI sends what the backend validates; client-side checks are for messages only.
- Touch targets ≥ 44 px, labels on every input, `role="alert"` on errors, real `<button>` elements for chips that act.
- One PR into `feature/multi-account`. Commit prefix `feat:`. Sub-phases are separate commits.
