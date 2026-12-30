---
status: pending
---

# Phase 7: Second mock account

Teach the mock Abode server to serve two independent accounts, and add integration tests that run two real config entries against it. Until now every multi-account test has used unit-level mocks. This phase is the end-to-end proof, and it gives Phase 8 a second account to develop the UI against.

## Context

Read [./README.md](./README.md): **Requirements → Accounts** and **→ Entities**.

This phase changes only the mock server and tests. Earlier phases produced:

| What | Where | Take from it |
|---|---|---|
| `abode_security/accounts/list`, `entry_id` on `modes/*` and `schedules/*` | `websocket_api.py`, `websocket_schedules.py` (Phase 3) | Schedule test addresses account 1 by `entry_id` |
| Action targets, `alarm_switch_entity_id` | `action_manager.py`, `helpers.py` (Phase 4) | Action test targets account 2's Panic |
| `config_entry_id` on services, `config_entry_required` | `services.py` (Phase 5) | Test-mode service test |
| MAC-based unique_ids and device identifiers | `switch.py`, `entity.py`, `registry_migration.py` (Phase 6) | The collision checks below prove them end to end |

If any of these is missing or has a different shape, the earlier phases are not done. Stop.

Current mock server (`tests/mock_server/main.py`, its own `pyproject.toml` and `uv.lock`, no lint config of its own; `./scripts/check.sh` lints it with the root ruff config):
- Login accepts only `test@example.com` / `testpassword`, returns `login.json` (whose `token` the client sends back as the `ABODE-API-KEY` header) and sets a fixed `SESSION` cookie. `/api/auth2/claims` returns one fixed OAuth token. **No endpoint checks a token today.** All state lives in one global `state` dict.
- Fixtures load through `load_fixture(name)` from `tests/fixtures/` (mounted at `tests/mock_server/fixtures/` in Docker). The panel comes from `panel.json`, with `mode.area_1` overwritten from `state["panel_mode"]`. The panel MAC comes from the login response's `panel` object (`login.json`, `"mac": "00:11:22:33:44:55"`). Devices load from `devices.json` at startup.
- `emit_state_change` emits every Socket.IO event to every connected client.
- `POST /api/test/reset` resets state; `GET /api/test/state` reports the single account's state. Root `tests/conftest.py` has the fixtures `mock_server`, `reset_mock_server`, `mock_server_client` and `abode_with_mock_server`.
- Integration tests are marked `@pytest.mark.integration`, set `ABODE_BASE_URL`, and `importlib.reload(urls)` before creating a `MockConfigEntry` (see `tests/test_switch.py` for the pattern). Run the server Docker-free with `python tests/mock_server/main.py`, not `uvicorn main:app`.

## Structure

```
tests/mock_server/
  main.py                        # update (ALREADY EXISTS): per-account state resolved from the request's token
  README.md                      # update (ALREADY EXISTS): document both accounts
tests/fixtures/
  login_account2.json            # new: second account's login response
  panel_account2.json            # new: second account's panel
  devices_account2.json          # new: second account's devices
  oauth_claims_account2.json     # new: second account's OAuth token
tests/
  conftest.py                    # update (ALREADY EXISTS): two-entry fixture
  test_multi_account_integration.py  # new
CLAUDE.md                        # update (ALREADY EXISTS): mock creds line lists both accounts
```

## Implementation Checklist

> **Remember**: update these checkboxes as you complete each task.

### Baseline Test Verification (before starting implementation)

- [x] `./scripts/check.sh` passes. Read the whole output.
- [x] `uv run pytest -m integration` with the mock server running. Note the baseline. (110 passed; the 8 known local `test_socketio_push.py` failures.)
- [x] `cd frontend && npm test` passes.

### Sub-Phase A: Two accounts in the mock server

- [x] Replace the global `state` with `accounts: dict[str, AccountState]`, keyed by username. `AccountState` is a dataclass holding the password, the fixture names (`login`, `panel`, `devices`, plus `claims` for the per-account OAuth token), and every field the global dict holds today (`session_token`, `oauth_token`, `panel_mode`, `devices`, `timeline`, `cms_settings`).
- [x] Each account's login fixture has its own `token`. Login sets a per-account `SESSION` cookie. `/api/auth2/claims` resolves the account from the `SESSION` cookie and returns a per-account OAuth token. Every other Abode API endpoint that reads or writes state resolves the account from the `ABODE-API-KEY` header (the client sends it on every call after login, `abode/client.py` `send_request`). An **unknown** key returns 401 with `{"detail": "Invalid session"}`. A **missing** header resolves to account 1, because two existing callers send none: `_put_device` in `tests/test_socketio_push.py` (`PUT /api/v1/devices/{id}`) and `tests/e2e/fixtures/mock-api.ts` (`PUT /api/v1/panel/mode/area_1/{mode}`). A 401 there breaks the Constraint that existing tests pass without edits. `/api/test/*`, `/health` and `/` need no header.
- [x] Socket.IO: `connect(sid, environ)` maps `sid` to the account whose `SESSION` value appears in `environ["HTTP_COOKIE"]`. `emit_state_change` takes the account and emits only to that account's sids (`sio.emit(event, data, room=sid)` per sid). Otherwise a mode change on account 2 reaches account 1's client. A sid with no recognised `SESSION` cookie belongs to account 1, matching the missing-header rule above. Every existing call site of `emit_state_change` passes the account whose state it just changed.
- [x] `GET /api/test/state` and `POST /api/test/emit` take an optional `username` query parameter, defaulting to `test@example.com`, so existing callers keep working.
- [x] Account 1: `test@example.com` / `testpassword`, existing fixtures, unchanged. Account 2: `test2@example.com` / `testpassword2`, with:
  - panel MAC `66:77:88:99:AA:BB`
  - different device `uuid`s for every device
  - **the same `id`s** as account 1 for at least `SR:PIR` and one `ZB:` device. This reproduces the real-world collision Phase 6 fixed; with distinct ids the test proves nothing.
- [x] `POST /api/test/reset` resets both accounts.
- [x] `tests/mock_server/README.md` and the project `CLAUDE.md` mock credentials line list both accounts.

### Sub-Phase B: Two-entry integration tests

- [x] `conftest.py`: a fixture that adds two `MockConfigEntry`s (one per mock account) with `add_to_hass`, sets each up with `hass.config_entries.async_setup(entry.entry_id)` against the mock server, and yields both. `single_config_entry` only aborts config flows (`_support_single_config_entry_only` in HA's `config_entries.py`), so both entries load before Phase 9 and no xfail marker is needed. Phase 9 tests the config-flow side of the flag.

#### Tests (`tests/test_multi_account_integration.py`)
- [x] Both entries load. Each has its own `alarm_control_panel` with a distinct entity_id, and the entity registry holds no unique_id twice for platform `abode_security`. Iterate the registry and count; don't spot-check one entity.
- [x] The device registry holds two distinct panel devices, and the `SR:PIR` devices of the two accounts are two separate HA devices.
- [x] Setting account 2's panel to Away through `alarm_control_panel.alarm_arm_away` changes account 2's mock mode only: `GET /api/test/state?username=test2@example.com` reports `away`, `?username=test@example.com` still reports `standby`, and account 1's panel entity stays `disarmed`. The mock records the mode but pushes no `com.goabode.gateway.mode`, so the test sends that push to account 2 through `POST /api/test/emit?username=` and waits for the entity to show Away. The mock's `PUT /api/v1/panel/mode/{area}/{mode}` also accepts the area `1` the client sends, which it used to reject with 400.
- [x] An action targeting account 2's Panic fires when account 2's panel is in Away, and turns on account 2's manual-alarm switch, not account 1's.
- [x] A schedule created on account 1 (WS `schedules/create` with `entry_id`) appears in account 1's list only.
- [x] Unloading account 1 leaves account 2's panel available and its actions still firing.
- [x] `abode_security.enable_test_mode` without `config_entry_id` fails with `config_entry_required`. With account 2's id, it changes account 2 only.
- [x] Mock server auth, with plain `aiohttp` against the running mock: `GET /api/v1/panel` with account 2's login `token` as `ABODE-API-KEY` returns MAC `66:77:88:99:AA:BB`. With `ABODE-API-KEY: bogus` it returns 401. With no header it returns account 1's panel.

### Build Verification (required before marking phase complete)

- [x] `./scripts/check.sh`: zero errors. Read the whole output.
- [x] `uv run pytest -m integration`: the new tests pass, and nothing else regresses compared with the baseline. (133 passed with `MOCK_SERVER_URL=http://localhost:<port>`. The baseline's 8 `test_socketio_push.py` failures came from pointing it at `127.0.0.1`: aiohttp's cookie jar drops cookies from IP hosts, so Socket.IO never got a `SESSION`.)
- [ ] `docker compose up -d --build mock-abode` still starts the mock (CI's integration job builds it this way), and `python tests/mock_server/main.py` still starts it Docker-free. (Docker-free start checked locally; the Docker build waits for the PR's CI integration job, as there is no Docker locally.)
- [ ] Mark `status: done` only after all of the above pass.

## Constraints

- Account 1's behaviour and fixtures are unchanged, so every existing integration test passes without edits.
- One PR into `feature/multi-account`. Commit prefix `test:`.
