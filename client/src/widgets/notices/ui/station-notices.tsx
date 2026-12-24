import type { ReactNode } from 'react';

import { useChannels } from '@/entities/channel';
import { useMe } from '@/entities/user';
import type { NameRefusal } from '@/entities/user';
import { useLogOut } from '@/features/log-out';
import { AUTH_PATHS, authUrl } from '@/shared/config';
import { useCurrentPath } from '@/shared/lib/link';
import { Button, Notice, NoticeArea } from '@/shared/ui';

import { loginErrorMessage } from '../model/login-error';

const REFUSALS: Readonly<Record<NameRefusal, string>> = {
  username_required: 'Your account has no listener name yet. Log in again to choose one.',
  username_taken: 'Another listener already has your name. Only an administrator can change it.',
};

export interface StationNoticesProps {
  /** The `login_error` that the gateway put in the address. */
  readonly loginError: string | undefined;
  readonly onDismissLoginError: () => void;
  /** Why `log_out` in the account keys failed. */
  readonly logOutError: string | undefined;
}

function RefusedName({ reason }: { readonly reason: NameRefusal }): ReactNode {
  const path = useCurrentPath();
  const { logOut, error } = useLogOut();
  return (
    <>
      <Notice message={REFUSALS[reason]}>
        <Button
          onClick={() => {
            logOut(authUrl(AUTH_PATHS.signIn, path));
          }}
        >
          log_in again
        </Button>
        <Button
          onClick={() => {
            logOut();
          }}
        >
          log_out
        </Button>
      </Notice>
      {error !== undefined && <Notice message={error} />}
    </>
  );
}

/** What concerns every page: a failed login, a refused name, and a silent server. */
export function StationNotices({
  loginError,
  onDismissLoginError,
  logOutError,
}: StationNoticesProps): ReactNode {
  const channels = useChannels();
  const { data: me } = useMe();
  return (
    <NoticeArea>
      {loginError !== undefined && (
        <Notice message={loginErrorMessage(loginError)} onDismiss={onDismissLoginError} />
      )}
      {me?.status === 'refused' && <RefusedName reason={me.reason} />}
      {logOutError !== undefined && <Notice message={logOutError} />}
      {channels.isError && (
        <Notice message="Could not load the channels.">
          <Button onClick={() => void channels.refetch()}>retry</Button>
        </Notice>
      )}
    </NoticeArea>
  );
}
