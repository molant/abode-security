/**
 * Type definitions for Abode Security frontend.
 */

// Home Assistant types

// Minimal shape of an HA state object. The real HassEntity has many more
// fields (attributes, last_changed, context, …); we only narrow to what the
// panel actually reads. The Lit `@property` reassignment-triggers-update
// mechanic relies on HA replacing `hass` wholesale on state changes, so
// reading `hass.states[id].state` at render time is enough to stay live.
export interface HassEntityState {
  entity_id: string;
  state: string;
  attributes?: Record<string, unknown>;
}

export interface HomeAssistant {
  callWS<T>(params: { type: string; [key: string]: unknown }): Promise<T>;
  states: Record<string, HassEntityState>;
  user?: {
    is_admin: boolean;
    id?: string;
    name?: string;
  };
}

/**
 * Read an entity's current state from `hass.states` with a fallback.
 *
 * Used by the action editor (sensor pills) and actions tab (stale-sensor
 * badge) so they react to live state changes without re-fetching: HA
 * reassigns `hass` on every state change, and Lit re-renders on property
 * reassignment, so reading from `hass.states` at render time is enough.
 *
 * The `fallback` covers the brief window before the panel has the entity
 * in `hass.states` (test harnesses, cold-start, or an entity created
 * after the panel loaded) — without it, picking the right pill state
 * would flicker through "unavailable" on first paint.
 */
export function getEntityState(
  hass: HomeAssistant,
  entityId: string,
  fallback = 'unavailable',
): string {
  return hass.states?.[entityId]?.state ?? fallback;
}

/**
 * Predicate: would this state prevent the action_trigger pipeline from
 * firing? The backend filter requires a clean `off → on` transition
 * (see `custom_components/abode_security/action_trigger.py`); both
 * `unavailable` and `unknown` are dead-ends for that. We treat them
 * identically in the UI — pill colour, partition order, header count,
 * and the saved-action warning chip — so the user sees one consistent
 * story whichever surface they're looking at.
 *
 * Centralising this is load-bearing: a previous iteration of this
 * helper split the predicate across four call sites, and reviewers
 * caught that `unknown` rendered as a red "unavailable" pill while
 * still counting as healthy in the header count and warning chip.
 * Anyone adding a fifth surface should reuse this, not redefine it.
 */
export function isUnavailableState(state: string): boolean {
  return state === 'unavailable' || state === 'unknown';
}

// Single source of truth for the closed set of mode IDs. Iterating MODES
// in render keeps the UI list and the type definition in lockstep — adding a
// fourth mode is a one-line change. `as const` narrows the array to a
// readonly tuple of literals so `Mode` derives a string-literal union.
export const MODES = ['standby', 'home', 'away'] as const;
export type Mode = (typeof MODES)[number];

// The alarm types an action can raise; the backend accepts only upper-case.
export type AlarmType = 'PANIC' | 'SILENT_PANIC' | 'MEDICAL';

// One account an action acts on: its alarm (null = event only) and the
// modes of that account's panel in which it fires.
export interface ActionTarget {
  config_entry_id: string;
  alarm_type: AlarmType | null;
  modes: Mode[];
}

// An `abode_security/accounts/list` item.
export interface Account {
  config_entry_id: string;
  title: string;
  username: string | null;
  panel_entity_id: string | null;
  loaded: boolean;
}

// Action types
export interface AbodeAction {
  id: string;
  name: string;
  sensor_entity_ids: string[];
  // Empty only for a disabled action whose accounts were all removed.
  targets: ActionTarget[];
  enabled: boolean;
  delay_seconds: number;
  last_triggered: string | null;
  trigger_count: number;
  // Alarm outcome of the most recent execution. Optional: older backends
  // don't send it, and an action that has never fired has none.
  last_outcome?: AlarmOutcome | null;
  // What each target did in that execution; optional like last_outcome.
  last_targets?: TargetResult[] | null;
}

// One target's part in an action's last run.
export interface TargetResult {
  config_entry_id: string;
  // The panel's mode at the time, null if it was not known.
  mode: Mode | null;
  alarm_type: AlarmType | null;
  // "skipped": its panel was not in one of the target's modes.
  outcome: 'armed' | 'failed' | 'event_only' | 'skipped';
}

// Mirrors the backend's MAX_TARGETS (const.py).
export const MAX_TARGETS = 8;

export const ALARM_LABELS: Record<AlarmType, string> = {
  PANIC: 'Panic',
  SILENT_PANIC: 'Silent panic',
  MEDICAL: 'Medical',
};

export const MODE_LABELS: Record<Mode, string> = {
  standby: 'Standby',
  home: 'Home',
  away: 'Away',
};

function alarmLabel(alarmType: AlarmType | null): string {
  return alarmType ? ALARM_LABELS[alarmType] : 'Event only';
}

// "<alarm or Event only> · <modes>", the part of a target's label after
// its account.
export function targetSummary(target: ActionTarget): string {
  const modes = MODES.filter((m) => target.modes.includes(m))
    .map((m) => MODE_LABELS[m])
    .join(', ');
  return `${alarmLabel(target.alarm_type)} · ${modes}`;
}

// The same part of a last-run result's label.
export function targetResultSummary(result: TargetResult): string {
  const alarm = alarmLabel(result.alarm_type);
  if (result.outcome === 'failed') return `${alarm} failed`;
  if (result.outcome !== 'skipped') return alarm;
  const reason = result.mode ? `in ${MODE_LABELS[result.mode]}` : 'panel mode unknown';
  return `${alarm} skipped: ${reason}`;
}

// "armed"  — every configured alarm was raised
// "partial"— some raised, some failed
// "failed" — none raised; monitoring was NOT contacted
// "none"   — notification-only action, no alarm configured
export type AlarmOutcome = 'armed' | 'partial' | 'failed' | 'none';

export interface AbodeMode {
  id: Mode;
  name: string;
  icon: string;
  // Enabled actions only — preserves the original semantics so consumers
  // counting "active wiring" don't change behavior.
  action_count: number;
  // Disabled actions for this mode (#123). Optional because older backends
  // predating this field may omit it; render as 0 when missing.
  disabled_action_count?: number;
  active: boolean;
}

export interface SensorEntity {
  entity_id: string;
  name: string;
  state: string;
  // Optional HA area name surfaced next to each sensor in the editor (#120).
  // Falls back to the device's area on the backend; `null` when neither is
  // set. Older backends predating #120 may omit this entirely, hence optional.
  area?: string | null;
  // Entry title for this integration's sensors, else the registry platform
  // (e.g. "zha"), else "other".
  source?: string;
}

// Backend keys sensors by Home Assistant `device_class`, which is open-ended
// (garage_door, gas, heat, vibration, …). Use a string-keyed map so unknown
// categories surface in the editor instead of being silently dropped.
export type SensorsByCategory = Partial<Record<string, SensorEntity[]>>;

// Single source of truth for the well-known sensor categories. Backend can
// still return categories outside this set (see SensorsByCategory); these are
// the ones we recognize for typed iterators and label maps.
//
// The semantic camera-detection categories (person, vehicle, smoke_alarm, …)
// are emitted by the backend (#135) when an entity has no `device_class` but
// a recognizable translation_key — they're not HA `device_class` values.
export const SENSOR_CATEGORIES = [
  'door',
  'window',
  'motion',
  'moisture',
  'smoke',
  'connectivity',
  // Camera smart-detect (#135)
  'person',
  'vehicle',
  'animal',
  'object',
  'package',
  'face',
  'visitor',
  'smoke_alarm',
  'co_alarm',
  'speaking',
  'barking',
  'baby_cry',
  'glass_break',
  'siren',
  'other',
] as const;
export type SensorCategory = (typeof SENSOR_CATEGORIES)[number];

export interface AbodeCamera {
  entity_id: string;
  name: string;
  area: string | null;
}

export type Weekday = 'mon' | 'tue' | 'wed' | 'thu' | 'fri' | 'sat' | 'sun';
export const WEEKDAYS: readonly Weekday[] = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];

export interface AbodeSchedule {
  id: string;
  name: string;
  weekdays: Weekday[];
  arm_time: string;
  disarm_time: string;
  enabled: boolean;
  created_at: string;
  last_armed_at: string | null;
  last_disarmed_at: string | null;
  last_skip_reason: string | null;
  last_error: string | null;
}

export interface ScheduleCreateInput {
  name?: string;
  weekdays: Weekday[];
  arm_time: string;
  disarm_time: string;
  enabled?: boolean;
}

export type ScheduleUpdateInput = Partial<ScheduleCreateInput> & { id: string };
