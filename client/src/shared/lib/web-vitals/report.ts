import { onCLS, onFCP, onINP, onLCP, onTTFB } from 'web-vitals';
import type { Metric } from 'web-vitals';

import type { Logger } from '@/shared/lib/logger';

type Subscribe = (callback: (metric: Metric) => void) => void;

const defaultSubscribers: readonly Subscribe[] = [onCLS, onFCP, onINP, onLCP, onTTFB];

/** Sends Core Web Vitals to the logger at `debug` level as they become available. */
export function reportWebVitals(
  logger: Logger,
  subscribers: readonly Subscribe[] = defaultSubscribers,
): void {
  for (const subscribe of subscribers) {
    subscribe((metric) => {
      logger.debug('web-vital', {
        name: metric.name,
        value: metric.value,
        rating: metric.rating,
        id: metric.id,
      });
    });
  }
}
