import { createContext } from 'react';

/** What `log_out` does; the application provides it. */
export const LogOutContext = createContext<() => void>(() => undefined);
