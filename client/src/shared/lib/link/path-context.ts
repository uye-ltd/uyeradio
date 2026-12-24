import { createContext, use } from 'react';

/** Path of the current page with its query; the application provides it. */
export const PathContext = createContext('/');

/** Returns the path of the current page. */
export function useCurrentPath(): string {
  return use(PathContext);
}
