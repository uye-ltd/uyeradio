import type { ReactNode } from 'react';

import { useReportMissing } from '../layouts/missing-context';

/** Rendered by a route whose channel or listener does not exist. */
export function Missing(): ReactNode {
  useReportMissing();
  return null;
}
