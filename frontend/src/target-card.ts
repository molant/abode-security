import { LitElement, html, css, nothing } from 'lit';
import { customElement, property } from 'lit/decorators.js';
import type { Account, ActionTarget, AlarmType, Mode } from './types';
import { ALARM_LABELS, MODES, MODE_LABELS, targetSummary } from './types';
import { themedFormControls } from './form-controls';

export interface TargetCardValue {
  checked: boolean;
  alarm: AlarmType | null;
  modes: Mode[];
}

const ALARM_CHOICES: (AlarmType | null)[] = ['PANIC', 'SILENT_PANIC', 'MEDICAL', null];

/**
 * One account in the action editor's "Panels to trigger" step: a checkbox,
 * an alarm choice and the modes of this account's panel the target fires in.
 * Holds no state of its own; every change fires `change` with the full value.
 *
 * @fires change - Detail: `TargetCardValue`.
 *
 * @prop {Account} account - Required.
 * @prop {TargetCardValue} value - Required.
 * @prop {ActionTarget[]} extras - Further stored targets on this account,
 *   listed read-only so the user sees everything the action does.
 * @prop {string | null} error - Shown in the card with `role="alert"`.
 */
@customElement('abode-target-card')
export class TargetCard extends LitElement {
  @property({ attribute: false }) account!: Account;
  @property({ attribute: false }) value!: TargetCardValue;
  @property({ attribute: false }) extras: ActionTarget[] = [];
  @property({ attribute: false }) error: string | null = null;

  static styles = css`
    ${themedFormControls}

    :host {
      display: block;
    }

    .card {
      display: flex;
      flex-direction: column;
      gap: 12px;
      padding: 16px;
      border: 2px solid var(--divider-color, #e0e0e0);
      border-radius: 12px;
    }

    .card.checked {
      border-color: var(--primary-color, #03a9f4);
    }

    .title {
      display: flex;
      align-items: center;
      gap: 10px;
      min-height: 44px;
      font-size: 15px;
      font-weight: 500;
      color: var(--primary-text-color);
      cursor: pointer;
    }

    .title input {
      width: 18px;
      height: 18px;
    }

    .username {
      font-size: 13px;
      font-weight: normal;
      color: var(--secondary-text-color);
      overflow-wrap: anywhere;
    }

    .controls {
      display: flex;
      flex-wrap: wrap;
      gap: 16px 24px;
    }

    fieldset {
      margin: 0;
      padding: 0;
      border: 0;
      min-width: 0;
    }

    .group-label {
      display: block;
      margin-bottom: 6px;
      padding: 0;
      font-size: 12px;
      color: var(--secondary-text-color);
    }

    .options {
      display: flex;
      flex-wrap: wrap;
      gap: 6px;
    }

    .alarm-option {
      display: inline-flex;
      align-items: center;
      gap: 8px;
      min-height: 44px;
      padding: 0 12px;
      border: 1px solid var(--divider-color, #cfd8dc);
      border-radius: 999px;
      font-size: 13px;
      color: var(--primary-text-color);
      cursor: pointer;
    }

    .mode-toggle {
      min-height: 44px;
      padding: 0 14px;
      border: 1px solid var(--divider-color, #cfd8dc);
      border-radius: 999px;
      background: var(--card-background-color, #fff);
      color: var(--primary-text-color);
      font: inherit;
      font-size: 13px;
      cursor: pointer;
    }

    .mode-toggle[aria-pressed='true'] {
      border-color: var(--primary-color, #03a9f4);
      background: rgba(3, 169, 244, 0.12);
    }

    .mode-toggle:focus-visible {
      outline: 2px solid var(--primary-color, #03a9f4);
      outline-offset: 2px;
    }

    fieldset:disabled .alarm-option,
    fieldset:disabled .mode-toggle {
      cursor: default;
      opacity: 0.5;
    }

    .extras {
      margin: 0;
      font-size: 13px;
      color: var(--secondary-text-color);
    }

    .error-text {
      color: var(--error-color, #f44336);
      font-size: 12px;
    }
  `;

  private _emit(patch: Partial<TargetCardValue>) {
    this.dispatchEvent(new CustomEvent('change', { detail: { ...this.value, ...patch } }));
  }

  private _toggleMode(mode: Mode) {
    const modes = this.value.modes.includes(mode)
      ? this.value.modes.filter((m) => m !== mode)
      : MODES.filter((m) => m === mode || this.value.modes.includes(m));
    this._emit({ modes });
  }

  render() {
    const { title, username } = this.account;
    const { checked, alarm, modes } = this.value;
    return html`
      <div class="card ${checked ? 'checked' : ''}">
        <label class="title">
          <input
            type="checkbox"
            .checked=${checked}
            @change=${(e: Event) => this._emit({ checked: (e.target as HTMLInputElement).checked })}
          />
          <span>${title}</span>
          ${username ? html`<span class="username">${username}</span>` : nothing}
        </label>
        <!-- A disabled fieldset disables every control inside it. -->
        <fieldset class="controls" ?disabled=${!checked}>
          <fieldset>
            <legend class="group-label">Alarm</legend>
            <div class="options">
              ${ALARM_CHOICES.map(
                (choice) => html`
                  <label class="alarm-option">
                    <input
                      type="radio"
                      name="alarm"
                      .checked=${alarm === choice}
                      @change=${() => this._emit({ alarm: choice })}
                    />
                    ${choice ? ALARM_LABELS[choice] : 'Event only'}
                  </label>
                `,
              )}
            </div>
          </fieldset>
          <fieldset>
            <legend class="group-label">Only when ${title} is in</legend>
            <div class="options">
              ${MODES.map(
                (mode) => html`
                  <button
                    type="button"
                    class="mode-toggle"
                    aria-pressed=${modes.includes(mode) ? 'true' : 'false'}
                    @click=${() => this._toggleMode(mode)}
                  >
                    ${MODE_LABELS[mode]}
                  </button>
                `,
              )}
            </div>
          </fieldset>
        </fieldset>
        ${this.extras.length > 0
          ? html`<p class="extras">
              Also triggers: ${this.extras.map((t) => targetSummary(t)).join('; ')}
            </p>`
          : nothing}
        ${this.error ? html`<div class="error-text" role="alert">${this.error}</div>` : nothing}
      </div>
    `;
  }
}

declare global {
  interface HTMLElementTagNameMap {
    'abode-target-card': TargetCard;
  }
}
