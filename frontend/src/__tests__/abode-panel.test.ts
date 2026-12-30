/**
 * Tests for the AbodeConfigurationPanel top-level panel.
 *
 * Focus: tab bar wiring — order, default selection, click switching.
 * Child tabs (modes-tab, actions-tab) have their own test files; here we
 * only assert the panel mounts the right one for the active tab.
 */

import { expect, fixture, html } from '@open-wc/testing';

import '../abode-panel.js';
import type { AbodeConfigurationPanel } from '../abode-panel.js';
import type { Account } from '../types.js';
import { createMockAccounts, createMockHass, elementUpdated } from './test-helpers.js';

describe('AbodeConfigurationPanel', () => {
  describe('tab bar (#120)', () => {
    it('renders the Modes tab first, then Actions, then Cameras', async () => {
      const hass = createMockHass();
      const el = await fixture<AbodeConfigurationPanel>(html`
        <abode-configuration-panel .hass=${hass}></abode-configuration-panel>
      `);
      await elementUpdated(el);

      const buttons = Array.from(
        el.shadowRoot?.querySelectorAll<HTMLButtonElement>('.tab-bar button[role="tab"]') ?? [],
      );
      const labels = buttons.map((b) => b.textContent?.trim() ?? '');
      expect(labels).to.deep.equal(['Modes', 'Actions', 'Cameras']);
    });

    it('defaults to the Modes tab being active', async () => {
      const hass = createMockHass();
      const el = await fixture<AbodeConfigurationPanel>(html`
        <abode-configuration-panel .hass=${hass}></abode-configuration-panel>
      `);
      await elementUpdated(el);

      const modesBtn = el.shadowRoot?.querySelector<HTMLButtonElement>('#modes-tab');
      const actionsBtn = el.shadowRoot?.querySelector<HTMLButtonElement>('#actions-tab');
      expect(modesBtn?.getAttribute('aria-selected')).to.equal('true');
      expect(actionsBtn?.getAttribute('aria-selected')).to.equal('false');
      expect(el.shadowRoot?.querySelector('abode-modes-tab')).to.exist;
      expect(el.shadowRoot?.querySelector('abode-actions-tab')).to.not.exist;
    });

    it('switches to the Actions tab on click', async () => {
      const hass = createMockHass();
      const el = await fixture<AbodeConfigurationPanel>(html`
        <abode-configuration-panel .hass=${hass}></abode-configuration-panel>
      `);
      await elementUpdated(el);

      const actionsBtn = el.shadowRoot?.querySelector<HTMLButtonElement>('#actions-tab');
      actionsBtn?.click();
      await elementUpdated(el);

      expect(actionsBtn?.getAttribute('aria-selected')).to.equal('true');
      expect(el.shadowRoot?.querySelector('abode-actions-tab')).to.exist;
      expect(el.shadowRoot?.querySelector('abode-modes-tab')).to.not.exist;
    });

    it('switches to the Cameras tab on click', async () => {
      const hass = createMockHass();
      const el = await fixture<AbodeConfigurationPanel>(html`
        <abode-configuration-panel .hass=${hass}></abode-configuration-panel>
      `);
      await elementUpdated(el);

      const camerasBtn = el.shadowRoot?.querySelector<HTMLButtonElement>('#cameras-tab');
      camerasBtn?.click();
      await elementUpdated(el);

      expect(camerasBtn?.getAttribute('aria-selected')).to.equal('true');
      expect(el.shadowRoot?.querySelector('abode-cameras-tab')).to.exist;
      expect(el.shadowRoot?.querySelector('abode-modes-tab')).to.not.exist;
    });
  });

  describe('accounts', () => {
    const notLoaded: Account = {
      config_entry_id: 'entry-2',
      title: 'Garage',
      username: 'garage@example.com',
      panel_entity_id: null,
      loaded: false,
    };

    function hassWithAccounts(calls: string[]) {
      const base = createMockHass();
      return createMockHass({
        callWS: async <T>(params: { type: string; [key: string]: unknown }): Promise<T> => {
          calls.push(params.type);
          if (params.type === 'abode_security/accounts/list') {
            return { accounts: [...createMockAccounts(), notLoaded] } as T;
          }
          return base.callWS<T>(params);
        },
      });
    }

    it('fetches accounts once on connect and passes only loaded ones to the tabs', async () => {
      const calls: string[] = [];
      const el = await fixture<AbodeConfigurationPanel>(html`
        <abode-configuration-panel .hass=${hassWithAccounts(calls)}></abode-configuration-panel>
      `);
      await elementUpdated(el);

      const modesTab = el.shadowRoot?.querySelector('abode-modes-tab');
      expect(modesTab?.accounts?.map((a) => a.config_entry_id)).to.deep.equal(['entry-1']);

      el.shadowRoot?.querySelector<HTMLButtonElement>('#actions-tab')?.click();
      await elementUpdated(el);
      const actionsTab = el.shadowRoot?.querySelector('abode-actions-tab');
      expect(actionsTab?.accounts?.map((a) => a.config_entry_id)).to.deep.equal(['entry-1']);

      expect(calls.filter((t) => t === 'abode_security/accounts/list')).to.have.length(1);
    });

    it('shows an alert and gives the tabs no accounts when the fetch fails', async () => {
      const base = createMockHass();
      const hass = createMockHass({
        callWS: async <T>(params: { type: string; [key: string]: unknown }): Promise<T> => {
          if (params.type === 'abode_security/accounts/list') {
            throw { code: 'unknown_error', message: 'boom' };
          }
          return base.callWS<T>(params);
        },
      });
      const el = await fixture<AbodeConfigurationPanel>(html`
        <abode-configuration-panel .hass=${hass}></abode-configuration-panel>
      `);
      await elementUpdated(el);

      expect(el.shadowRoot?.querySelector('.error[role="alert"]')?.textContent).to.contain('boom');
      expect(el.shadowRoot?.querySelector('abode-modes-tab')?.accounts).to.deep.equal([]);
    });
  });
});
