import { LitElement, html, css } from 'lit';
import { customElement, property, state } from 'lit/decorators.js';
import type { Account, HomeAssistant } from './types';
import { fetchAccounts, wsErrorMessage } from './api';
import './modes-tab';
import './actions-tab';
import './cameras-tab';

/**
 * Top-level Abode panel. Renders a tab bar that switches between the
 * Actions, Modes, and Cameras tabs. Mounted by HA via `panel_custom`;
 * HA injects the `hass` property at construction.
 *
 * Supports deep-link URL params:
 *   ?tab=cameras&camera=<entity_id>  — opens Cameras tab, scrolls to camera
 *   ?tab=actions                     — opens Actions tab
 *
 * @prop {HomeAssistant} hass - Required. Provided by HA at panel mount.
 */
@customElement('abode-configuration-panel')
export class AbodeConfigurationPanel extends LitElement {
  @property({ attribute: false }) hass!: HomeAssistant;

  // Parsed at field-init time (not connectedCallback) so the panel mounts
  // directly on the target tab — avoids a visible Modes→Cameras flash on
  // deep-link arrival.
  @state() private _activeTab: 'modes' | 'actions' | 'cameras' =
    AbodeConfigurationPanel._initialTabFromUrl();

  @state() private _initialCameraSelection: string | null =
    AbodeConfigurationPanel._initialCameraFromUrl();

  // Loaded accounts only, in `accounts/list` order; null until fetched.
  @state() private _accounts: Account[] | null = null;
  @state() private _accountsError: string | null = null;

  private static _initialTabFromUrl(): 'modes' | 'actions' | 'cameras' {
    const tab = new URLSearchParams(window.location.search).get('tab');
    return tab === 'cameras' || tab === 'actions' ? tab : 'modes';
  }

  private static _initialCameraFromUrl(): string | null {
    return new URLSearchParams(window.location.search).get('camera');
  }

  // Home Assistant keeps a panel element alive between visits, so field
  // initializers run once and a *second* notification tapped while the panel
  // is still mounted would land on whatever tab was last open, with no
  // camera selected. Re-read the URL on every (re)connect so each deep link
  // is honoured, not just the first.
  connectedCallback(): void {
    super.connectedCallback();
    this._activeTab = AbodeConfigurationPanel._initialTabFromUrl();
    this._initialCameraSelection = AbodeConfigurationPanel._initialCameraFromUrl();
    void this._loadAccounts();
  }

  private async _loadAccounts() {
    this._accountsError = null;
    try {
      const accounts = await fetchAccounts(this.hass);
      this._accounts = accounts.filter((a) => a.loaded);
    } catch (err) {
      this._accountsError = wsErrorMessage(err, 'Failed to load Abode accounts');
      this._accounts = [];
    }
  }

  static styles = css`
    :host {
      display: block;
      background-color: var(--primary-background-color);
      color: var(--primary-text-color);
      min-height: 100vh;
    }

    .panel-content {
      max-width: 1200px;
      margin: 0 auto;
      padding: 16px;
    }

    .header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      margin-bottom: 16px;
    }

    h1 {
      font-size: 24px;
      font-weight: 400;
      margin: 0;
      color: var(--primary-text-color);
    }

    .tab-bar {
      display: flex;
      gap: 4px;
      border-bottom: 1px solid var(--divider-color, #e0e0e0);
      margin-bottom: 16px;
    }

    .tab-bar button {
      padding: 12px 24px;
      border: none;
      background: transparent;
      color: var(--secondary-text-color, #757575);
      font-size: 14px;
      font-weight: 500;
      cursor: pointer;
      border-bottom: 2px solid transparent;
      margin-bottom: -1px;
      transition:
        color 0.2s,
        border-color 0.2s;
    }

    .tab-bar button:hover {
      color: var(--primary-text-color);
    }

    .tab-bar button.active {
      color: var(--primary-color, #03a9f4);
      border-bottom-color: var(--primary-color, #03a9f4);
    }

    .tab-bar button:focus {
      outline: none;
    }

    .tab-bar button:focus-visible {
      outline: 2px solid var(--primary-color, #03a9f4);
      outline-offset: -2px;
    }

    .tab-content {
      min-height: 400px;
    }

    .error {
      padding: 16px;
      margin-bottom: 16px;
      background-color: var(--error-color, #f44336);
      color: white;
      border-radius: 4px;
    }
  `;

  private _switchTab(tab: 'modes' | 'actions' | 'cameras') {
    // When navigating away from Cameras, clear the deep-link selection so a
    // later return doesn't re-scroll to yesterday's notification target.
    if (this._activeTab === 'cameras' && tab !== 'cameras') {
      this._initialCameraSelection = null;
    }
    this._activeTab = tab;
  }

  render() {
    const activePanelId =
      this._activeTab === 'modes'
        ? 'modes-panel'
        : this._activeTab === 'actions'
          ? 'actions-panel'
          : 'cameras-panel';
    const activeLabelId =
      this._activeTab === 'modes'
        ? 'modes-tab'
        : this._activeTab === 'actions'
          ? 'actions-tab'
          : 'cameras-tab';

    return html`
      <div class="panel-content">
        <div class="header">
          <h1>Abode Configuration</h1>
        </div>

        <div class="tab-bar" role="tablist">
          <button
            role="tab"
            id="modes-tab"
            aria-selected=${this._activeTab === 'modes'}
            aria-controls="modes-panel"
            class=${this._activeTab === 'modes' ? 'active' : ''}
            @click=${() => this._switchTab('modes')}
          >
            Modes
          </button>
          <button
            role="tab"
            id="actions-tab"
            aria-selected=${this._activeTab === 'actions'}
            aria-controls="actions-panel"
            class=${this._activeTab === 'actions' ? 'active' : ''}
            @click=${() => this._switchTab('actions')}
          >
            Actions
          </button>
          <button
            role="tab"
            id="cameras-tab"
            aria-selected=${this._activeTab === 'cameras'}
            aria-controls="cameras-panel"
            class=${this._activeTab === 'cameras' ? 'active' : ''}
            @click=${() => this._switchTab('cameras')}
          >
            Cameras
          </button>
        </div>

        ${this._accountsError
          ? html`<div class="error" role="alert">${this._accountsError}</div>`
          : ''}

        <div
          class="tab-content"
          role="tabpanel"
          id=${activePanelId}
          aria-labelledby=${activeLabelId}
        >
          ${this._activeTab === 'modes'
            ? html`<abode-modes-tab
                .hass=${this.hass}
                .accounts=${this._accounts}
              ></abode-modes-tab>`
            : this._activeTab === 'actions'
              ? html`<abode-actions-tab
                  .hass=${this.hass}
                  .accounts=${this._accounts}
                ></abode-actions-tab>`
              : html`<abode-cameras-tab
                  .hass=${this.hass}
                  .selectedCameraEntityId=${this._initialCameraSelection}
                ></abode-cameras-tab>`}
        </div>
      </div>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'abode-configuration-panel': AbodeConfigurationPanel;
  }
}
