import { LitElement, html, css } from 'lit';
import { customElement, property, state } from 'lit/decorators.js';
import { repeat } from 'lit/directives/repeat.js';
import type { HomeAssistant, Account, AbodeAction } from './types';
import { fetchActions, wsErrorMessage } from './api';
import './account-modes';

/**
 * Modes tab — one `abode-account-modes` section per loaded account, in
 * `accounts/list` order. With a single account the section renders without
 * a header. Actions are fetched once here and shared by every section.
 *
 * @prop {HomeAssistant} hass - Required.
 * @prop {Account[] | null} accounts - Loaded accounts; null while loading.
 */
@customElement('abode-modes-tab')
export class ModesTab extends LitElement {
  @property({ attribute: false }) hass!: HomeAssistant;
  @property({ attribute: false }) accounts: Account[] | null = null;
  // null until `actions/list` answers, so no card shows counts without its list.
  @state() private _actions: AbodeAction[] | null = null;
  @state() private _error: string | null = null;
  private _abort: AbortController | null = null;

  static styles = css`
    :host {
      display: block;
    }

    .accounts {
      display: flex;
      flex-direction: column;
      gap: 32px;
    }

    .accounts.multi abode-account-modes + abode-account-modes {
      padding-top: 32px;
      border-top: 1px solid var(--divider-color, #e0e0e0);
    }

    .error {
      padding: 16px;
      background-color: var(--error-color, #f44336);
      color: white;
      border-radius: 4px;
    }

    .message {
      display: flex;
      align-items: center;
      justify-content: center;
      padding: 48px;
      color: var(--secondary-text-color);
    }
  `;

  connectedCallback() {
    super.connectedCallback();
    void this._loadActions();
  }

  disconnectedCallback() {
    this._abort?.abort();
    this._abort = null;
    super.disconnectedCallback();
  }

  private async _loadActions() {
    this._abort?.abort();
    const controller = new AbortController();
    this._abort = controller;
    this._error = null;
    try {
      const actions = await fetchActions(this.hass);
      if (!controller.signal.aborted) this._actions = actions;
    } catch (err) {
      if (!controller.signal.aborted) this._error = wsErrorMessage(err, 'Failed to load actions');
    }
  }

  render() {
    if (this._error) {
      return html`<div class="error" role="alert">${this._error}</div>`;
    }
    if (this.accounts === null || this._actions === null) {
      return html`<div class="message">Loading modes...</div>`;
    }
    if (this.accounts.length === 0) {
      return html`<div class="message">No Abode account is loaded.</div>`;
    }
    const multi = this.accounts.length > 1;
    return html`
      <div class="accounts ${multi ? 'multi' : ''}">
        ${repeat(
          this.accounts,
          (account) => account.config_entry_id,
          (account) => html`
            <abode-account-modes
              .hass=${this.hass}
              .account=${account}
              .actions=${this._actions}
              .showHeader=${multi}
            ></abode-account-modes>
          `,
        )}
      </div>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'abode-modes-tab': ModesTab;
  }
}
