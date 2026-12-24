import { useRouter, useRouterState } from '@tanstack/react-router';
import { useEffect, useState } from 'react';

/**
 * Takes `login_error` out of the address and keeps it until dismissed. It never starts a login, so
 * a failing one cannot loop.
 */
export function useLoginError(): {
  readonly loginError: string | undefined;
  readonly dismiss: () => void;
} {
  const router = useRouter();
  const href = useRouterState({ select: (state) => state.location.href });
  const url = new URL(href, window.location.origin);
  const found = url.searchParams.get('login_error');
  const [loginError, setLoginError] = useState<string>();
  if (found !== null && found !== loginError) {
    setLoginError(found);
  }

  useEffect(() => {
    if (found === null) {
      return;
    }
    const clean = new URL(href, window.location.origin);
    clean.searchParams.delete('login_error');
    router.history.replace(`${clean.pathname}${clean.search}${clean.hash}`);
  }, [router, href, found]);

  return {
    loginError,
    dismiss: () => {
      setLoginError(undefined);
    },
  };
}
