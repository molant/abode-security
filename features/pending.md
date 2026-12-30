# Pending Features & Improvements

Deferred items, future enhancements, and "nice to have" improvements not implemented immediately.

## Open code-review findings

A parallel code review in April 2026 produced 9 GitHub issues spanning correctness, a11y, and refactors. Triage them before picking items below:

- [github.com/molant/abode-security/issues](https://github.com/molant/abode-security/issues)

The review also landed four direct fixes for production bugs (frontend WS contract, action-trigger restart false-fire + delay race, embedded library retry/shutdown races); those are done.

- [ ] `abode_security.trigger_automation` cannot report per-entity failure.
      `services.py:_trigger_automation` fans out over `async_dispatcher_send`
      and `switch.py:_trigger_wrapper` schedules the coroutine with
      `hass.add_job`, so the service call returns successfully even when every
      automation failed. `handle_abode_errors` re-raises specifically so
      failures stay visible to callers, and this is the one path where that
      contract isn't met — the entity now logs the failure against its own
      entity_id, which is the most a fire-and-forget path can do. Making the
      service await the entities (or collect results) would close the gap.

- [ ] `Connectivity` is overloaded in the vendored fork, so `water_sensor`,
      `smoke_detector` and `fix_panic` all resolve to `generic_type`
      `connectivity` and render with the `connectivity` device class — a
      moisture sensor shows "Connected"/"Disconnected" rather than
      "Wet"/"Dry". Splitting them into their own device classes is an upstream
      shape change beyond #210, which only stopped their offline blips from
      faking an activation. `smoke_detector` and `fix_panic` also have no
      upstream mock, so whether they report `Online`/`Offline` or a real
      payload is unverified against hardware.

- [ ] `switch.py`'s alarm-attached switches assign `_attr_available` directly
      (7 sites), bypassing `AbodeEntity._resolve_available()`. A CMS switch
      that marks itself unavailable after repeated poll errors is reset by the
      next connection-status callback. Migrating them to a `_resolve_available`
      override with their own poll-health half would close it.

## Frontend Panel Enhancements

**Source**: Phase 5 & 6 of better-development

The frontend panel (`frontend/src/abode-panel.ts`) currently implements Actions (CRUD + test) and Modes tabs. Possible further additions:

- [ ] Display alarm panel status (armed/disarmed/home)
- [ ] Show device list with current states
- [ ] Arm/disarm controls
- [ ] Sensor state display with real-time updates
- [ ] CMS settings configuration UI
- [ ] Event timeline viewer
- [ ] Automation management

**E2E tests to add when panel is expanded:**

- [ ] Dashboard loads with sensor data
- [ ] Alarm mode display is correct
- [ ] Arm/disarm interactions work
- [ ] Sensor state changes reflect in UI

## Frontend Build Improvements

**Source**: Phase 5 of better-development

- [ ] Cache busting with timestamped filenames (deferred for simplicity)
  - Currently using fixed filename `abode-security-panel.js`
  - Would require updating panel registration to use dynamic filename
  - Could use a manifest file or HA's resource versioning

- [ ] **Enable `@typescript-eslint/no-floating-promises`** (deferred from PR #30)
  - Would catch unhandled promise rejections in async event handlers and
    fire-and-forget calls. The codebase has ~10 intentional patterns
    (`@click=${this._handleSave}`, `connectedCallback() { this._loadData(); }`)
    that would each need a `void` prefix or other annotation.
  - Requires `tseslint.configs.recommendedTypeChecked` (or scoped a la carte)
    plus `parserOptions.project: true` — slows lint runs.
  - PR11 deferred this to keep the baseline stack lean.

## Test Coverage

**Source**: Phase 4.5 of better-development

~120 tests are gated behind the `enabled_tests` allowlist in `tests/conftest.py`. Categories:

- [ ] **Advanced features tests** (~29 tests) - SmartPolling, EventFilter, BatchOperations — require full HA environment or more complex mocking
- [ ] **Async verification tests** (~27 tests) - Static analysis of async patterns — could be converted to simple unit tests
- [ ] **Entity lifecycle tests** (~9 tests) - Event subscription, error handling — need real entity instances
- [ ] **Exception tests** (~12 tests) - Exception class behavior — should be simple to enable
- [ ] **E2E scenario tests** (~10 tests) - Full workflow testing — could use mock server approach
- [ ] **Integration advanced features tests** (~18 tests) — require options flow and complex setup

## Abode API

**Source**: review of #194

- [ ] **Bound `_find_timeline_alarm_event`'s backward recency window against elapsed
  lookup time.** It accepts the newest `is_alarm == '1'` event whose age is in
  `[0, 90]` seconds relative to the lookup's start. The forward bound is what keeps a
  *newer* alarm from being matched; the backward bound is a flat 90 s, so a second
  alarm raised while the first is still surfacing on the timeline can be handed the
  first one's event ID. Passing the trigger timestamp down and narrowing the window to
  roughly the elapsed poll time would close it. Only affects which event a *dismissal*
  targets, never whether an alarm is raised.

- [ ] **Resolve which dismissal semantics Abode actually has.** Two comments in
  `switch.py` are in tension: `_alarm_end_callback` says "triggering one alarm dismisses
  all in Abode" (pre-existing, and why it turns off every manual alarm switch), while
  `_async_send_dismissal` and `async_turn_off` reason from the HTTP layer, where
  `dismiss_timeline_event` is `POST timeline_ignore_alarm/<id>` — one specific event. If
  the first is true, the deferred path's `superseded` conservatism is unnecessary; if the
  second is, the `_alarm_end_callback` fan-off is over-broad. Needs a check against a live
  panel; neither comment should be treated as established until then.

## CI/CD Improvements

**Source**: Phase 7 of better-development

- [ ] Enable E2E tests in CI (currently disabled with `if: false`)
  - Remove `if: false` from `.github/workflows/e2e-tests.yaml`
  - Consider running on PR to main only (resource intensive)
- [ ] Add bundle size tracking/alerting
- [ ] Add test coverage reporting to PR comments

## Scheduling

- [ ] Pin or drop the two remaining unexercised `_shutdown` guards in
      `scheduling/manager.py` — `_on_panel_added`'s and `_panel_never_arrived`'s.
      Same family as the two the #217 follow-up pinned directly and the retry
      guard it dropped as untestable; deciding each one deliberately beats
      letting them accumulate. (`_start_panel_listener`'s is *not* in this set:
      `test_deferred_listener_retry_does_not_resurrect_after_shutdown` already
      pins it, and the retry comment depends on that.)

- [ ] Run the multi-account Phase 2 manual verification on the dev instance
      before `feature/multi-account` merges into `main`: the steps are in
      `multi-account/phase-2-runtime-split.md` under "Manual Verification
      with MCP Tools". They are the only end-to-end check that existing
      schedules survive the move to per-account storage and that the legacy
      file is never written.

- [ ] Run the multi-account Phase 3 manual verification on the dev instance
      before `feature/multi-account` merges into `main`: the steps are in
      `multi-account/phase-3-panel-per-account.md` under "Manual Verification
      with MCP Tools". They check that the Modes tab still finds the real
      panel now that the lookup is per account with no entity_id fallback.

- [ ] Run the multi-account Phase 4 manual verification on the dev instance
      before `feature/multi-account` merges into `main`: the steps are in
      `multi-account/phase-4-action-targets.md` under "Manual Verification
      with MCP Tools". They are the only end-to-end check that existing
      actions survive the import into targets with the legacy file untouched,
      and that the Test button still arms the panic switch and fires the
      event with `targets`.

- [ ] Run the multi-account Phase 5 manual verification on the dev instance
      before `feature/multi-account` merges into `main`: the step is in
      `multi-account/phase-5-services-and-events.md` under "Manual
      Verification with MCP Tools". It is the only check that the optional
      account picker renders from `services.yaml`.

- [ ] Run the multi-account Phase 6 manual verification on the dev instance
      before `feature/multi-account` merges into `main`: the step is in
      `multi-account/phase-6-unique-ids.md` under "Manual Verification with
      MCP Tools". It is the only check that a registry written by `main`
      keeps every entity_id through the unique_id and device identifier
      rename, with no duplicate unique_id lines in the HA log.

- [ ] Run the multi-account Phase 8 manual verification on the dev instance
      before `feature/multi-account` merges into `main`: the steps are in
      `multi-account/phase-8-frontend.md` under "Manual Verification with
      MCP Tools". They are the only browser check of the panel with two
      accounts and with one, and they produce the screenshots the Phase 8 PR
      still lacks.

- [ ] Run the multi-account Phase 9 manual verification on the dev instance
      before `feature/multi-account` merges into `main`: the steps are in
      `multi-account/phase-9-enable.md` under "Manual Verification with MCP
      Tools". They are the only check that a second account can be added
      from the Add Integration dialog, and that removing it leaves the first
      account running.

- [ ] Delete the legacy `abode_security_actions` and `abode_security_schedules`
      storage files once multi-account has shipped stable. They are kept so a
      downgrade finds the pre-upgrade data; see "Migrations" in
      `multi-account/README.md`.

## Documentation

- [ ] Add API documentation for frontend components
- [ ] Document mock server endpoints more thoroughly

---

## How to Use This Document

1. **Adding items**: When deferring work, add it here with source reference
2. **Picking up items**: Check this list when looking for improvements to make
3. **Completing items**: Mark checkbox and add completion date, or remove if done as part of another feature
4. **Organizing**: Group related items under headings
5. **Correctness findings / bugs**: file on GitHub issues, not here

## Priority Guide

When picking up deferred items, consider:

- **Highest value**: Open GitHub issues (correctness, a11y)
- **High value**: Frontend panel enhancements (most user-visible)
- **Medium value**: Test coverage improvements (code quality)
- **Lower priority**: Build improvements, CI enhancements
