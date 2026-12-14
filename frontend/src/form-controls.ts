import { css } from 'lit';

/**
 * Checkboxes and radios drawn from theme variables instead of the browser's
 * native rendering. Native controls follow the inherited `color-scheme`, which
 * HA sets to `dark` in dark mode even when a theme (e.g. Lucarne) keeps cards
 * light, leaving unchecked boxes solid black on a light card.
 * Colors follow HA's own ha-checkbox tokens, whose fill/mark pair keeps 3:1.
 * Size each control with width/height where it is used.
 */
export const themedFormControls = css`
  input[type='checkbox'],
  input[type='radio'] {
    --abode-control-fill: var(--ha-color-fill-primary-loud-resting, #009ac7);
    appearance: none;
    flex: none;
    display: inline-grid;
    place-content: center;
    width: 16px;
    height: 16px;
    margin: 0;
    border: 2px solid var(--ha-color-border-neutral-normal, #989898);
    border-radius: 2px;
    background: var(--card-background-color, #fff);
    cursor: pointer;
  }

  input[type='radio'] {
    border-radius: 50%;
  }

  input[type='checkbox']:checked,
  input[type='checkbox']:indeterminate,
  input[type='radio']:checked {
    border-color: var(--abode-control-fill);
    background: var(--abode-control-fill);
  }

  input[type='radio']:checked {
    box-shadow: inset 0 0 0 3px var(--card-background-color, #fff);
  }

  input[type='checkbox']::before {
    content: '';
    width: 0.65em;
    height: 0.65em;
    background: var(--ha-color-on-primary-loud, #fff);
    transform: scale(0);
  }

  input[type='checkbox']:checked::before {
    clip-path: polygon(14% 44%, 0 65%, 50% 100%, 100% 16%, 80% 0%, 43% 62%);
    transform: scale(1);
  }

  input[type='checkbox']:indeterminate::before {
    clip-path: inset(40% 0);
    transform: scale(1);
  }

  input[type='checkbox']:focus-visible,
  input[type='radio']:focus-visible {
    outline: 2px solid var(--primary-color, #03a9f4);
    outline-offset: 2px;
  }

  input[type='checkbox']:disabled,
  input[type='radio']:disabled {
    cursor: default;
    opacity: 0.5;
  }

  /* Forced colors repaint backgrounds and drop box-shadow, hiding the
     checked state; native controls handle that mode themselves. */
  @media (forced-colors: active) {
    input[type='checkbox'],
    input[type='radio'] {
      appearance: auto;
    }

    input[type='checkbox']::before {
      content: none;
    }
  }
`;
