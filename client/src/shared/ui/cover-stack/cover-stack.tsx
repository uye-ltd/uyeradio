import type { ReactNode } from 'react';

import blueMask from './blue_mask.jpg';
import coverBorder from './border_2.png';
import midBorder from './border_3.png';
import redMask from './red_mask.jpg';

import styles from './cover-stack.module.css';

export type SleeveColor = 'red' | 'blue';

const MASKS = { red: redMask, blue: blueMask } as const;

export interface CoverProps {
  /** Image address; without it the sleeve is empty. */
  readonly src?: string | undefined;
  readonly color: SleeveColor;
  readonly alt?: string | undefined;
}

function Picture(props: {
  readonly src: string | undefined;
  readonly alt: string;
  readonly part: string;
  readonly className: string | undefined;
}) {
  return props.src === undefined ? null : (
    <img
      src={props.src}
      alt={props.alt}
      className={props.className}
      data-part={props.part}
      draggable={false}
    />
  );
}

/** Tinted cover in the foreground. */
export function FrontCover({
  src,
  color,
  alt = '',
  dim = 'light',
}: CoverProps & { readonly dim?: 'light' | 'strong' }): ReactNode {
  return (
    <div className={styles.front} data-dim={dim}>
      <img src={coverBorder} alt="" className={styles.frontBorder} data-part="front-border" />
      <img src={MASKS[color]} alt="" className={styles.frontMask} data-part="front-mask" />
      <Picture src={src} alt={alt} part="front-cover" className={styles.frontPicture} />
    </div>
  );
}

/** The two dimmed, blurred covers behind a page. */
export function BackCovers({
  mid,
  back,
  color,
}: {
  readonly mid?: string | undefined;
  readonly back?: string | undefined;
  readonly color: SleeveColor;
}): ReactNode {
  return (
    <>
      <div className={styles.backLayer}>
        <div className={styles.backShade}>
          <div className={styles.backBox}>
            <img src={MASKS[color]} alt="" className={styles.backMask} data-part="back-mask" />
            <Picture src={back} alt="" part="back-cover" className={styles.backPicture} />
          </div>
        </div>
      </div>
      <div className={styles.midLayer}>
        <div className={styles.midShade}>
          <div className={styles.midBox}>
            <img src={midBorder} alt="" className={styles.midBorder} data-part="mid-border" />
            <img src={MASKS[color]} alt="" className={styles.midMask} data-part="mid-mask" />
            <Picture src={mid} alt="" part="mid-cover" className={styles.midPicture} />
          </div>
        </div>
      </div>
    </>
  );
}
