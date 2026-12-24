import { describe, expect, it, vi } from 'vitest';
import type { Metric } from 'web-vitals';

import { createLogger } from '@/shared/lib/logger';
import { reportWebVitals } from '@/shared/lib/web-vitals/report';

describe('reportWebVitals', () => {
  it('logs every reported metric', () => {
    const sink = { debug: vi.fn(), info: vi.fn(), warn: vi.fn(), error: vi.fn() };
    const metric = { name: 'LCP', value: 1200, rating: 'good', id: 'v1' } as Metric;

    reportWebVitals(createLogger({ level: 'debug', format: 'console', sink }), [
      (callback) => {
        callback(metric);
      },
    ]);

    expect(sink.debug).toHaveBeenCalledWith('[debug] web-vital', {
      name: 'LCP',
      value: 1200,
      rating: 'good',
      id: 'v1',
    });
  });

  it('subscribes to the default metrics', () => {
    expect(() => {
      reportWebVitals(createLogger({ level: 'silent', format: 'console' }));
    }).not.toThrow();
  });
});
