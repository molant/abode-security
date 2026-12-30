/**
 * WebSocket API helpers for Abode Security frontend.
 */

import type {
  HomeAssistant,
  Account,
  AbodeAction,
  AbodeCamera,
  AbodeMode,
  Mode,
  SensorsByCategory,
  AlarmEntity,
  AbodeSchedule,
  ScheduleCreateInput,
  ScheduleUpdateInput,
} from './types';

/**
 * Message to show for a failed `hass.callWS`.
 *
 * `callWS` rejects with the raw `{ code, message }` frame from
 * home-assistant-js-websocket — a plain object, not an `Error`. An
 * `err instanceof Error ? err.message : fallback` check therefore throws away
 * everything the backend said and shows the generic fallback instead, which
 * matters for `validation_error`s whose whole job is to explain what to fix
 * (e.g. an action targeting an alarm Abode refuses to raise).
 */
export function wsErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof Error) return err.message || fallback;
  if (typeof err === 'object' && err !== null && 'message' in err) {
    const { message } = err as { message?: unknown };
    if (typeof message === 'string' && message) return message;
  }
  return fallback;
}

/**
 * Fetch all actions.
 */
export async function fetchActions(hass: HomeAssistant): Promise<AbodeAction[]> {
  const response = await hass.callWS<{ actions: AbodeAction[] }>({
    type: 'abode_security/actions/list',
  });
  return response.actions;
}

/**
 * Fetch all modes with their action counts, plus the alarm panel entity_id
 * the frontend should watch for live state reactivity (#124).
 *
 * `panel_entity_id` is null when no abode alarm_control_panel is registered
 * (e.g. accounts without an alarm device). It is also optional in the type
 * so older backends (and test fixtures) that omit the field round-trip
 * cleanly — consumers must fall back to the cached `active` flag in that
 * case.
 */
export interface ModesListResponse {
  modes: AbodeMode[];
  panel_entity_id?: string | null;
}

export async function fetchModes(hass: HomeAssistant, entryId: string): Promise<ModesListResponse> {
  return hass.callWS<ModesListResponse>({
    type: 'abode_security/modes/list',
    entry_id: entryId,
  });
}

/**
 * Switch the active Abode mode. Backend delegates to the corresponding
 * alarm_control_panel service (alarm_disarm / alarm_arm_home / alarm_arm_away).
 */
export async function setMode(hass: HomeAssistant, entryId: string, modeId: Mode): Promise<void> {
  await hass.callWS({
    type: 'abode_security/modes/set',
    entry_id: entryId,
    mode_id: modeId,
  });
}

/**
 * Fetch sensors grouped by category.
 */
export async function fetchSensors(hass: HomeAssistant): Promise<SensorsByCategory> {
  const response = await hass.callWS<{ sensors: SensorsByCategory }>({
    type: 'abode_security/entities/sensors',
  });
  return response.sensors;
}

/**
 * Fetch alarm entities.
 */
export async function fetchAlarms(hass: HomeAssistant): Promise<AlarmEntity[]> {
  const response = await hass.callWS<{ alarms: AlarmEntity[] }>({
    type: 'abode_security/entities/alarms',
  });
  return response.alarms;
}

/**
 * Fetch every Abode account, loaded or not.
 */
export async function fetchAccounts(hass: HomeAssistant): Promise<Account[]> {
  const response = await hass.callWS<{ accounts: Account[] }>({
    type: 'abode_security/accounts/list',
  });
  return response.accounts;
}

/**
 * Fetch every camera entity in Home Assistant (the integration is
 * camera-source-agnostic — any HA camera is a valid notification
 * deep-link target).
 */
export async function fetchCameras(hass: HomeAssistant): Promise<AbodeCamera[]> {
  const response = await hass.callWS<{ cameras: AbodeCamera[] }>({
    type: 'abode_security/entities/cameras',
  });
  return response.cameras;
}

/**
 * Create a new action.
 */
export async function createAction(
  hass: HomeAssistant,
  data: Partial<AbodeAction>,
): Promise<AbodeAction> {
  return hass.callWS<AbodeAction>({
    type: 'abode_security/actions/create',
    ...data,
  });
}

/**
 * Update an existing action.
 */
export async function updateAction(
  hass: HomeAssistant,
  id: string,
  data: Partial<AbodeAction>,
): Promise<AbodeAction> {
  return hass.callWS<AbodeAction>({
    type: 'abode_security/actions/update',
    action_id: id,
    ...data,
  });
}

/**
 * Delete an action.
 */
export async function deleteAction(hass: HomeAssistant, id: string): Promise<void> {
  await hass.callWS({
    type: 'abode_security/actions/delete',
    action_id: id,
  });
}

/**
 * Test an action (triggers alarms immediately).
 */
export async function testAction(hass: HomeAssistant, id: string): Promise<void> {
  await hass.callWS({
    type: 'abode_security/actions/test',
    action_id: id,
  });
}

/**
 * Fetch the integration's runtime config. Includes `debug_logging` (read-only,
 * mirrored from the config entry options) so the UI can gate power-user
 * affordances like the per-action "copy ID" button.
 */
export interface AbodeIntegrationConfig {
  debounce_seconds: number;
  snapshot_retention_days: number;
  debug_logging: boolean;
}

export type IntegrationConfigPatch = Partial<
  Pick<AbodeIntegrationConfig, 'debounce_seconds' | 'snapshot_retention_days'>
>;

export async function fetchIntegrationConfig(hass: HomeAssistant): Promise<AbodeIntegrationConfig> {
  return hass.callWS<AbodeIntegrationConfig>({
    type: 'abode_security/config/get',
  });
}

/**
 * Change shared settings. The reply carries no `debug_logging`.
 */
export async function setIntegrationConfig(
  hass: HomeAssistant,
  patch: IntegrationConfigPatch,
): Promise<Omit<AbodeIntegrationConfig, 'debug_logging'>> {
  return hass.callWS<Omit<AbodeIntegrationConfig, 'debug_logging'>>({
    type: 'abode_security/config/set',
    ...patch,
  });
}

/**
 * Fetch one account's Home schedules.
 */
export async function fetchSchedules(
  hass: HomeAssistant,
  entryId: string,
): Promise<AbodeSchedule[]> {
  const response = await hass.callWS<{ schedules: AbodeSchedule[] }>({
    type: 'abode_security/schedules/list',
    entry_id: entryId,
  });
  return response.schedules;
}

/**
 * Fetch a single schedule by ID.
 */
export async function getSchedule(
  hass: HomeAssistant,
  entryId: string,
  id: string,
): Promise<AbodeSchedule> {
  return hass.callWS<AbodeSchedule>({
    type: 'abode_security/schedules/get',
    entry_id: entryId,
    schedule_id: id,
  });
}

/**
 * Create a new schedule.
 */
export async function createSchedule(
  hass: HomeAssistant,
  entryId: string,
  data: ScheduleCreateInput,
): Promise<AbodeSchedule> {
  return hass.callWS<AbodeSchedule>({
    type: 'abode_security/schedules/create',
    entry_id: entryId,
    ...data,
  });
}

/**
 * Update an existing schedule. Remaps the local `id` field to the backend's
 * `schedule_id` parameter; the mutable payload fields are spread separately.
 */
export async function updateSchedule(
  hass: HomeAssistant,
  entryId: string,
  data: ScheduleUpdateInput,
): Promise<AbodeSchedule> {
  const { id, ...rest } = data;
  return hass.callWS<AbodeSchedule>({
    type: 'abode_security/schedules/update',
    entry_id: entryId,
    schedule_id: id,
    ...rest,
  });
}

/**
 * Delete a schedule.
 */
export async function deleteSchedule(
  hass: HomeAssistant,
  entryId: string,
  id: string,
): Promise<void> {
  await hass.callWS({
    type: 'abode_security/schedules/delete',
    entry_id: entryId,
    schedule_id: id,
  });
}
