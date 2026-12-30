---
status: done
---

# Phase 1: Shared registration

Register the sidebar panel and its static route once per HA process instead of once per `async_setup_entry` call. Today a second entry, and every reload of the first, re-runs both registrations inside a `try` that swallows the resulting error. With several accounts, that error path would be hit on every setup.

Nothing visible changes. This phase is a prerequisite for every other one.

## Context

Read [./README.md](./README.md), sections **Shared runtime vs per-account runtime** and **How the work ships**.

Current state, in `custom_components/abode_security/__init__.py`:
- `async_setup` already registers services (`setup_services`) and WebSocket commands (`async_register_websocket_commands`) once. Leave those calls as they are.
- `async_setup_entry` registers the static path `/abode_security_panel` (`hass.http.async_register_static_paths`) and the sidebar panel (`async_register_built_in_panel`, `frontend_url_path="abode_security"`) inside a `try: … except Exception` block, near the end of the function, after `async_forward_entry_setups`.
- Nothing ever removes the panel.

## Structure

```
custom_components/abode_security/
  __init__.py                    # update (ALREADY EXISTS): move panel + static path into _async_register_frontend, guarded by a hass.data flag
  const.py                       # update (ALREADY EXISTS): DATA_FRONTEND_REGISTERED key
tests/
  test_init.py                   # update (ALREADY EXISTS): registration-once tests
```

## Implementation Checklist

> **Remember**: update these checkboxes as you complete each task.

### Baseline Test Verification (before starting implementation)

- [x] `./scripts/check.sh` passes (lint, mypy, pyright, unit tests). Read the whole output: ruff prints "All checks passed!" partway through, and a later gate can still fail.
- [x] `uv run pytest -m integration` against the mock server (`python tests/mock_server/main.py` in another shell, or `./scripts/dev.sh`). It takes over 5 minutes on `main` too, so compare against `main` before blaming this branch.
- [x] `cd frontend && npm test` passes.
- [x] If anything fails, fix it in a separate commit first.

### Sub-Phase A: Register once

Keep the registration in the setup path, not in `async_setup`. `async_setup` can run before `http` is ready, and the manifest declares no `dependencies`. Moving it there would mean adding `"dependencies": ["http", "frontend"]` and retesting startup ordering, which this phase does not need.

- [x] Add `DATA_FRONTEND_REGISTERED = f"{DOMAIN}_frontend_registered"` to `const.py`. It is a separate top-level `hass.data` key, deliberately not inside `hass.data[DOMAIN]`, so the Phase 2 teardown that clears `hass.data[DOMAIN]` cannot reset it.
- [x] In `__init__.py`, extract the static-path and panel block into `async def _async_register_frontend(hass: HomeAssistant) -> None`. `hass.data[DATA_FRONTEND_REGISTERED]` is a set of the steps that succeeded (`"static"`, `"panel"`). Each step runs only if it is missing from the set, and joins the set when it succeeds. A failed panel registration is retried by the next setup without re-adding the static route, which HA would add a second time. The steps run under an `asyncio.Lock` at `hass.data[DATA_FRONTEND_LOCK]`, because HA sets up a domain's entries concurrently and the static step awaits. Keep the existing `try/except` and its log line inside it.
- [x] Replace the inline block in `async_setup_entry` with `await _async_register_frontend(hass)` at the same position.
- [x] Do not add panel removal on unload. The panel stays registered for the life of the process, as on `main`.

#### Tests (`tests/test_init.py`)

Test setup notes: no existing test touches `hass.http`, and in the test harness it is `None`, so the `try` swallows an `AttributeError` and nothing registers. Set `hass.http = Mock(async_register_static_paths=AsyncMock())` before setup. Keep `from homeassistant.components.frontend import async_register_built_in_panel` as a local import inside `_async_register_frontend`. The patch target below only works while the import is local. Set entries up with `setup_platform(hass, ALARM_DOMAIN)` from `tests/common.py` plus the `mock_abode` fixture, the way `test_unload_entry` does.

- [x] Set up one entry, unload it, set it up again. Assert `async_register_built_in_panel` (patch it where `__init__.py` imports it, `homeassistant.components.frontend.async_register_built_in_panel`) was called exactly once and `hass.http.async_register_static_paths` exactly once. On `main` the count is 2, so this test fails without the change.
- [x] Make the first registration attempt raise, then set up again. Assert the second setup calls the panel registration again and does not call `async_register_static_paths` a second time.
- [x] Two `_async_register_frontend` calls racing (`asyncio.gather`, with the static step held on an event) register the static route and the panel once each. Without the lock both pass the static check.

### Build Verification (required before marking phase complete)

- [x] `./scripts/check.sh`: zero errors. Read the whole output, not the first "All checks passed!".
- [x] `uv run pytest -m integration`: no new failures compared with the baseline.
- [x] `cd frontend && npm test` still passes (no frontend change expected).
- [x] Scan pytest output for new warnings (`never awaited`, `Overwriting panel`).
- [x] Mark `status: done` only after all of the above pass.

### Manual Verification with MCP Tools

- [ ] `./scripts/dev.sh`, then with `mcp__browsermcp__browser` open http://localhost:8123/abode_security. The panel loads.
- [ ] Reload the integration from Settings → Devices & services. The panel still loads and the HA log shows no panel registration warning.

## Constraints

- No behaviour change with one account.
- `async_setup`'s existing calls (`setup_services`, `async_register_websocket_commands`) stay where they are.
- One PR into `feature/multi-account`. Commit prefix `refactor:`.
