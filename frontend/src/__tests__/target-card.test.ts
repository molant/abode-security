import { expect, fixture, html, oneEvent } from '@open-wc/testing';
import { sendKeys } from '@web/test-runner-commands';

import '../target-card.js';
import type { TargetCard, TargetCardValue } from '../target-card.js';
import type { ActionTarget } from '../types.js';
import { createMockAccounts, elementUpdated } from './test-helpers.js';

const account = createMockAccounts()[0];

async function renderCard(value: TargetCardValue, extras: ActionTarget[] = []) {
  const el = await fixture<TargetCard>(html`
    <abode-target-card .account=${account} .value=${value} .extras=${extras}></abode-target-card>
  `);
  // Act like the editor: feed every change back in.
  el.addEventListener('change', (e) => {
    el.value = (e as CustomEvent<TargetCardValue>).detail;
  });
  await elementUpdated(el);
  return el;
}

const root = (el: TargetCard) => el.shadowRoot!;
const modeButton = (el: TargetCard, label: string) =>
  Array.from(root(el).querySelectorAll<HTMLButtonElement>('.mode-toggle')).find(
    (b) => b.textContent?.trim() === label,
  )!;

describe('TargetCard', () => {
  it('labels the checkbox with the account and offers four alarm choices', async () => {
    const el = await renderCard({ checked: true, alarm: 'PANIC', modes: ['away'] });

    expect(root(el).querySelector('label.title')?.textContent).to.contain('Home');
    expect(root(el).querySelector('label.title')?.textContent).to.contain('test@example.com');
    const options = Array.from(root(el).querySelectorAll('.alarm-option')).map((o) =>
      o.textContent?.trim(),
    );
    expect(options).to.deep.equal(['Panic', 'Silent panic', 'Medical', 'Event only']);
    expect(root(el).querySelectorAll('legend')[1]?.textContent).to.equal('Only when Home is in');
    expect(modeButton(el, 'Away').getAttribute('aria-pressed')).to.equal('true');
    expect(modeButton(el, 'Home').getAttribute('aria-pressed')).to.equal('false');
  });

  it('disables its controls while unchecked', async () => {
    const el = await renderCard({ checked: false, alarm: null, modes: [] });
    const controls = root(el).querySelector<HTMLFieldSetElement>('fieldset.controls')!;
    expect(controls.disabled).to.be.true;
    expect(modeButton(el, 'Home').matches(':disabled')).to.be.true;
    expect(root(el).querySelector<HTMLInputElement>('input[type="radio"]')!.matches(':disabled')).to
      .be.true;

    root(el).querySelector<HTMLInputElement>('label.title input')!.click();
    await elementUpdated(el);
    expect(controls.disabled).to.be.false;
  });

  it('fires change with the whole value when the alarm or a mode changes', async () => {
    const el = await renderCard({ checked: true, alarm: 'PANIC', modes: ['away'] });

    const radios = root(el).querySelectorAll<HTMLInputElement>('input[type="radio"]');
    setTimeout(() => radios[1].click());
    const alarmEvent = await oneEvent(el, 'change');
    expect(alarmEvent.detail).to.deep.equal({
      checked: true,
      alarm: 'SILENT_PANIC',
      modes: ['away'],
    });

    await elementUpdated(el);
    setTimeout(() => modeButton(el, 'Standby').click());
    const modeEvent = await oneEvent(el, 'change');
    // Modes keep MODES order whatever the click order.
    expect(modeEvent.detail.modes).to.deep.equal(['standby', 'away']);
  });

  it('lists further targets on the same account read-only', async () => {
    const el = await renderCard({ checked: true, alarm: 'PANIC', modes: ['away'] }, [
      { config_entry_id: 'entry-1', alarm_type: 'MEDICAL', modes: ['away'] },
    ]);
    expect(root(el).querySelector('.extras')?.textContent?.replace(/\s+/g, ' ').trim()).to.equal(
      'Also triggers: Medical · Away',
    );
  });

  it('shows its error as an alert', async () => {
    const el = await renderCard({ checked: true, alarm: 'PANIC', modes: [] });
    el.error = 'Pick at least one mode for Home';
    await elementUpdated(el);
    expect(root(el).querySelector('[role="alert"]')?.textContent).to.equal(
      'Pick at least one mode for Home',
    );
  });

  it('is usable from the keyboard: Tab reaches every control, Space flips a mode', async () => {
    const el = await renderCard({ checked: false, alarm: null, modes: [] });

    root(el).querySelector<HTMLInputElement>('label.title input')!.focus();
    await sendKeys({ press: 'Space' });
    await elementUpdated(el);
    expect(el.value.checked).to.be.true;

    // The radio group is one tab stop; then the three mode toggles.
    await sendKeys({ press: 'Tab' });
    expect(root(el).activeElement?.getAttribute('type')).to.equal('radio');
    for (const label of ['Standby', 'Home', 'Away']) {
      await sendKeys({ press: 'Tab' });
      expect(root(el).activeElement?.textContent?.trim()).to.equal(label);
    }

    await sendKeys({ press: 'Space' });
    await elementUpdated(el);
    expect(el.value.modes).to.deep.equal(['away']);
    expect(modeButton(el, 'Away').getAttribute('aria-pressed')).to.equal('true');

    // Arrow keys move within the radio group.
    root(el).querySelector<HTMLInputElement>('input[type="radio"]')!.focus();
    await sendKeys({ press: 'ArrowRight' });
    await elementUpdated(el);
    expect(el.value.alarm).to.equal('SILENT_PANIC');
  });

  it('draws unchecked radios from the card background under a dark color-scheme', async () => {
    document.documentElement.style.colorScheme = 'dark';
    try {
      const el = await renderCard({ checked: true, alarm: 'PANIC', modes: ['away'] });
      const unchecked = Array.from(
        root(el).querySelectorAll<HTMLInputElement>('input[type="radio"]'),
      ).filter((r) => !r.checked);
      expect(unchecked).to.have.length(3);
      for (const radio of unchecked) {
        expect(getComputedStyle(radio).appearance).to.equal('none');
        expect(getComputedStyle(radio).backgroundColor).to.equal('rgb(255, 255, 255)');
      }
    } finally {
      document.documentElement.style.colorScheme = '';
    }
  });
});
