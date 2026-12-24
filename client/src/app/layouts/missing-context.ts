import { useRouterState } from '@tanstack/react-router';
import { createContext, use, useEffect } from 'react';

/** Told the path of a framed page whose subject does not exist. */
export const MissingContext = createContext<(path: string) => void>(() => undefined);

/** Replaces the frame with the 404 page for the current path. */
export function useReportMissing(): void {
  const report = use(MissingContext);
  const path = useRouterState({ select: (state) => state.location.pathname });
  useEffect(() => {
    report(path);
  }, [report, path]);
}
