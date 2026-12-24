import type { ReactNode } from 'react';

import styles from './volume-slider.module.css';

export interface VolumeSliderProps {
  /** From 0 to 1. */
  readonly value: number;
  readonly onChange?: ((value: number) => void) | undefined;
}

/** Playback volume. */
export function VolumeSlider({ value, onChange }: VolumeSliderProps): ReactNode {
  return (
    <input
      type="range"
      className={styles.slider}
      aria-label="volume"
      min={0}
      max={1}
      step={0.05}
      value={value}
      onChange={(event) => {
        onChange?.(event.target.valueAsNumber);
      }}
    />
  );
}
