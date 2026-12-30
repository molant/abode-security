# Configuration

[← Back to README](../README.md)

## Initial setup

Add the integration from **Settings → Devices & Services → Add Integration → Abode Security**. You'll be prompted for:

- **Abode Email** — your Abode account email
- **Abode Password** — your Abode account password

> Two-factor authentication is not currently supported.

## Multiple accounts

Every Abode account, one base unit each, is a separate entry of this integration. To add another, repeat **Settings → Devices & Services → Add Integration → Abode Security** with that account's login. The account is identified by its email with case and surrounding spaces ignored, so `Me@Example.com` and `me@example.com` are the same account and the second attempt is refused as already configured.

With more than one account:

- **Options** are per account: each entry has its own **Configure** dialog.
- **Modes** shows one section per account, with that account's panel, modes and Home schedules. Each account's schedules arm and disarm only its own panel.
- **Actions** is one list across all accounts. An action watches any Home Assistant sensors and has one target per panel it acts on: the alarm to raise on that panel (or **Event only**) and the modes of that panel in which it applies. A target fires only while its own panel is in one of its modes; the others still fire. See the [`targets` field](./notifications.md#targets--what-each-account-did) of the event.
- **Snapshot retention** is one setting shared by every account: **Keep snapshots for N days** at the top of the **Cameras** tab.
- **Services** that act on an account take a `config_entry_id`; see [Choosing the account](#choosing-the-account).

Removing an account deletes its schedules and drops its targets from every action. An action left with no target is disabled and raises a repair issue. The other accounts keep running.

## Options

After setup, open the integration's **Configure** dialog to tune:

- **Polling Interval** (15–120 s, default 30) — how often to check for updates. Lower = more real-time but higher API load.
- **Enable Events** (default on) — use event-based updates via SocketIO, reducing polling load. When off, devices refresh at the Polling Interval instead: panel actions watching Abode sensors can run late or miss a brief change, the `abode_*` events stop, and manual alarm switches no longer follow alarms raised elsewhere.
- **Retry Count** (1–5, default 3) — retries for failed API calls.
- **Debug logging** — required to use `fire_test_notification` (see below).

## Modes, actions & schedules

The integration ships a visual panel at `/abode_security` with three tabs:

- **Modes** — Home, Standby, and Away. Switch the active mode and see which actions each mode runs.
- **Actions** — rules that watch one or more **Home Assistant sensors** (any entity, not just Abode), wait an optional delay, and optionally raise an Abode panic, silent panic or medical alarm (see [`trigger_alarm`](#abode_securitytrigger_alarm) for why burglar, smoke and CO are not possible) or fire a notification-only event.
- **Cameras** — every camera entity in Home Assistant, so snapshot notifications can deep-link to the right one regardless of source integration.

**Home schedules** let you enable automatic arming/disarming on a weekly timetable.

## Actions (services)

> Home Assistant renamed "services" to "actions" in the UI; YAML accepts either `service:` or `action:`. Call these from **Developer Tools → Actions**.

### Choosing the account

`trigger_alarm`, `acknowledge_alarm`, `dismiss_alarm`, `change_setting`, `enable_test_mode` and `disable_test_mode` take an optional `config_entry_id`: the Abode account to act on, shown as the **Account** picker in Developer Tools. Leave it out while one Abode account is loaded. With more than one, a call without it fails with an error instead of picking an account. A call naming an account that is not loaded also fails. `capture_image` and `trigger_automation` have no such field: they act on the account the given entity belongs to.

```yaml
action: abode_security.enable_test_mode
data:
  config_entry_id: <the account's config entry id>  # the Account picker fills this in
```

### `abode_security.trigger_alarm`
Trigger a manual alarm. `alarm_type` is one of `PANIC`, `SILENT_PANIC`, `MEDICAL` — the only three Abode accepts on demand. `CO`, `SMOKE`, `SMOKE_CO` and `BURGLAR` are inbound classifications reported by sensors; the API rejects them with `400 errorCode 16013`, and the service refuses them up front. A non-Abode sensor therefore cannot raise a genuine Abode burglar alarm; the closest is `PANIC`, which Abode reports to monitoring as a panic, not an intrusion.

```yaml
action: abode_security.trigger_alarm
data:
  alarm_type: PANIC
```

### `abode_security.acknowledge_alarm`
Acknowledge a security event in the timeline.

```yaml
action: abode_security.acknowledge_alarm
data:
  timeline_id: "12345"
```

### `abode_security.dismiss_alarm`
Dismiss a security event.

```yaml
action: abode_security.dismiss_alarm
data:
  timeline_id: "12345"
```

### `abode_security.trigger_automation`
Trigger an Abode automation by its switch entity.

```yaml
action: abode_security.trigger_automation
data:
  entity_id: switch.my_abode_automation
```

### `abode_security.enable_test_mode` / `disable_test_mode`
Prevent (or re-enable) dispatch notifications during system testing.

```yaml
action: abode_security.enable_test_mode
```

### `abode_security.fire_test_notification` (debug)
Run the snapshot-capture + `abode_security.action_triggered` event path for a chosen action without arming the panel. Requires **Debug logging** enabled in options.

```yaml
action: abode_security.fire_test_notification
data:
  action_id: <your Abode action's UUID>
  sensor_entity_id: binary_sensor.front_door
  mode: home  # optional — standby/home/away, default home
```

See [notifications.md](./notifications.md) for full usage and how to find an action's UUID.
