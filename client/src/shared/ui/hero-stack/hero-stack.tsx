import type { ReactNode } from 'react';

import art from './uyebar_radio_2.avif';

import styles from './hero-stack.module.css';

/** The station art in the foreground. */
export function HeroArt(): ReactNode {
  return (
    <div className={styles.front}>
      <img src={art} alt="Uyebar Radio" className={styles.image} data-part="hero-front" />
    </div>
  );
}

/** The dimmed copies of the station art behind the home page. */
export function HeroBackdrop(): ReactNode {
  return (
    <>
      <div className={styles.midLayer}>
        <div className={styles.midColumn}>
          <div className={styles.midSlot}>
            <div className={styles.midShade}>
              <img src={art} alt="" className={styles.midImage} data-part="hero-mid" />
            </div>
          </div>
          <div className={styles.midRest} />
        </div>
      </div>
      <div className={styles.backLayer}>
        <div className={styles.backColumn}>
          <div className={styles.backSlot}>
            <div className={styles.backShade}>
              <img src={art} alt="" className={styles.backImage} data-part="hero-back" />
            </div>
          </div>
          <div className={styles.backRest} />
        </div>
      </div>
    </>
  );
}
