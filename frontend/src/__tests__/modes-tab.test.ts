/**
 * Tests for the Modes tab's grouping: one `abode-account-modes` per account.
 * Each section's own behaviour lives in account-modes.test.ts.
 */

import { aTimeout, expect, fixture, html } from '@open-wc/testing';

import '../modes-tab.js';
import type { ModesTab } from '../modes-tab.js';
import type { AccountModes } from '../account-modes.js';
import type { AbodeAction, Account, HomeAssistant } from '../types.js';
import {
  createMockAccounts,
  createMockAction,
  createMockHass,
  createMockModes,
  elementUpdated,
} from './test-helpers.js';

type Call = { type: string; [key: string]: unknown };

const garage: Account = {
  config_entry_id: 'entry-2',
  title: 'Garage',
  username: 'garage@example.com',
  panel_entity_id: 'alarm_control_panel.abode_alarm_2',
  loaded: true,
};
const twoAccounts = [...createMockAccounts(), garage];

function recordingHass(calls: Call[], actions: AbodeAction[] = []): HomeAssistant {
  return createMockHass({
    callWS: (async (params: Call) => {
      calls.push(params);
      if (params.type === 'abode_security/modes/list') {
        return {
          modes: createMockModes(),
          panel_entity_id:
            params.entry_id === 'entry-2'
              ? garage.panel_entity_id
              : 'alarm_control_panel.abode_alarm',
        };
      }
      if (params.type === 'abode_security/actions/list') return { actions };
      if (params.type === 'abode_security/schedules/list') return { schedules: [] };
      if (params.type === 'abode_security/schedules/create') {
        return {
          id: 'new-id',
          name: '',
          weekdays: ['mon'],
          arm_time: '22:00',
          disarm_time: '06:00',
          enabled: true,
          created_at: '',
          last_armed_at: null,
          last_disarmed_at: null,
          last_skip_reason: null,
          last_error: null,
        };
      }
      return { success: true };
    }) as HomeAssistant['callWS'],
    states: {
      'alarm_control_panel.abode_alarm': {
        entity_id: 'alarm_control_panel.abode_alarm',
        state: 'armed_home',
      },
      'alarm_control_panel.abode_alarm_2': {
        entity_id: 'alarm_control_panel.abode_alarm_2',
        state: 'armed_away',
      },
    },
  });
}

async function renderTab(accounts: Account[], calls: Call[], actions: AbodeAction[] = []) {
  const el = await fixture<ModesTab>(html`
    <abode-modes-tab .hass=${recordingHass(calls, actions)} .accounts=${accounts}></abode-modes-tab>
  `);
  await aTimeout(10);
  const sections = Array.from(
    el.shadowRoot?.querySelectorAll<AccountModes>('abode-account-modes') ?? [],
  );
  for (const section of sections) await elementUpdated(section);
  return { el, sections };
}

describe('ModesTab', () => {
  it('shows a loading message until the accounts arrive', async () => {
    const el = await fixture<ModesTab>(html`
      <abode-modes-tab .hass=${createMockHass()}></abode-modes-tab>
    `);
    expect(el.shadowRoot?.textContent).to.include('Loading modes');
    expect(el.shadowRoot?.querySelector('abode-account-modes')).to.not.exist;
  });

  it('keeps showing the loading message until actions arrive', async () => {
    const hass = createMockHass({
      callWS: (() => new Promise(() => {})) as HomeAssistant['callWS'],
    });
    const el = await fixture<ModesTab>(html`
      <abode-modes-tab .hass=${hass} .accounts=${createMockAccounts()}></abode-modes-tab>
    `);
    expect(el.shadowRoot?.textContent).to.include('Loading modes');
    expect(el.shadowRoot?.querySelector('abode-account-modes')).to.not.exist;
  });

  it('renders one section per account, each loading its own modes', async () => {
    const calls: Call[] = [];
    const { sections } = await renderTab(twoAccounts, calls);

    expect(sections).to.have.length(2);
    const headers = sections.map(
      (s) => s.shadowRoot?.querySelector('.account-header h2')?.textContent,
    );
    expect(headers).to.deep.equal(['Home', 'Garage']);
    expect(sections[1].shadowRoot?.querySelector('.account-meta')?.textContent).to.equal(
      'garage@example.com · alarm_control_panel.abode_alarm_2',
    );
    expect(sections[1].shadowRoot?.querySelector('.mode-pill')?.textContent).to.equal('Away');

    const modeLists = calls.filter((c) => c.type === 'abode_security/modes/list');
    expect(modeLists.map((c) => c.entry_id)).to.have.members(['entry-1', 'entry-2']);
    expect(calls.filter((c) => c.type === 'abode_security/actions/list')).to.have.length(1);
  });

  it("lists in each account's cards only the actions targeting that account", async () => {
    const actions = [
      createMockAction({
        id: 'garage-only',
        name: 'Garage only',
        targets: [{ config_entry_id: 'entry-2', alarm_type: 'PANIC', modes: ['away'] }],
      }),
      createMockAction({
        id: 'both',
        name: 'Both panels',
        targets: [
          { config_entry_id: 'entry-1', alarm_type: 'PANIC', modes: ['away'] },
          { config_entry_id: 'entry-2', alarm_type: null, modes: ['away'] },
        ],
      }),
    ];
    const { sections } = await renderTab(twoAccounts, [], actions);

    const awayList = (section: AccountModes) =>
      Array.from(
        section.shadowRoot?.querySelectorAll('ul[aria-label="Actions for Away mode"] li') ?? [],
      ).map((li) => li.textContent?.trim());
    expect(awayList(sections[0])).to.deep.equal(['Both panels']);
    expect(awayList(sections[1])).to.deep.equal(['Garage only', 'Both panels']);
  });

  it('omits the username line for non-admins', async () => {
    const calls: Call[] = [];
    const { sections } = await renderTab(
      twoAccounts.map((a) => ({ ...a, username: null })),
      calls,
    );
    expect(sections[1].shadowRoot?.querySelector('.account-meta')?.textContent).to.equal(
      'alarm_control_panel.abode_alarm_2',
    );
  });

  it("the second section's switch sends modes/set with the second entry_id", async () => {
    const calls: Call[] = [];
    const { sections } = await renderTab(twoAccounts, calls);
    const second = sections[1];

    const standby = second.shadowRoot?.querySelector<HTMLButtonElement>(
      'button[aria-label="Switch Garage to Standby mode"]',
    );
    standby!.click();
    await elementUpdated(second);
    const confirm = second.shadowRoot?.querySelector<HTMLButtonElement>(
      'button[slot="footer"].primary',
    );
    confirm!.click();
    await aTimeout(0);

    const sets = calls.filter((c) => c.type === 'abode_security/modes/set');
    expect(sets).to.deep.equal([
      { type: 'abode_security/modes/set', entry_id: 'entry-2', mode_id: 'standby' },
    ]);
  });

  it('a schedule created in the second section goes to the second account', async () => {
    const calls: Call[] = [];
    const { sections } = await renderTab(twoAccounts, calls);
    const schedules = sections[1].shadowRoot?.querySelector('abode-schedules-section');
    schedules!.shadowRoot!.querySelector('section')!.dispatchEvent(
      new CustomEvent('save', {
        detail: {
          id: '',
          data: { name: '', weekdays: ['mon'], arm_time: '22:00', disarm_time: '06:00' },
        },
        bubbles: true,
        composed: true,
      }),
    );
    await aTimeout(10);

    const creates = calls.filter((c) => c.type === 'abode_security/schedules/create');
    expect(creates.map((c) => c.entry_id)).to.deep.equal(['entry-2']);
  });

  it('with one account renders no account header, as before', async () => {
    const calls: Call[] = [];
    const { sections } = await renderTab(createMockAccounts(), calls);

    expect(sections).to.have.length(1);
    const root = sections[0].shadowRoot!;
    expect(root.querySelector('.account-header')).to.not.exist;
    expect(root.querySelectorAll('.mode-card')).to.have.length(3);
    expect(root.querySelector('button[aria-label="Switch to Away mode"]')).to.exist;
  });

  it('says so when no account is loaded', async () => {
    const { el } = await renderTab([], []);
    expect(el.shadowRoot?.textContent).to.include('No Abode account is loaded.');
  });
});
