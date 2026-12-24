import { use } from 'react';
import type { ReactNode } from 'react';

import { AUTH_PATHS, authUrl } from '@/shared/config';
import { useCurrentPath } from '@/shared/lib/link';
import { Button, ButtonLink } from '@/shared/ui';

import { LogOutContext } from '../model/log-out-context';
import type { Session } from '../model/user';

export interface SessionLinksProps {
  /** Null for a visitor; undefined, which draws nothing, while unknown. */
  readonly session: Session | null | undefined;
  /** On the listener's own profile the profile link leads to the form instead. */
  readonly ownProfile?: boolean | undefined;
}

function ProfileLink({
  username,
  ownProfile,
}: {
  readonly username: string;
  readonly ownProfile: boolean;
}): ReactNode {
  return ownProfile ? (
    <ButtonLink href="/profile_edit" part="button-__edit">
      __edit
    </ButtonLink>
  ) : (
    <ButtonLink href={`/user/${encodeURIComponent(username)}`} part="button-profile">
      profile
    </ButtonLink>
  );
}

/** `sign_up` and `sign_in` for a visitor; the profile and `log_out` for a listener. */
export function SessionLinks({ session, ownProfile }: SessionLinksProps): ReactNode {
  const path = useCurrentPath();
  const logOut = use(LogOutContext);
  if (session === undefined) {
    return null;
  }
  if (session === null) {
    return (
      <>
        <ButtonLink href={authUrl(AUTH_PATHS.signUp, path)} reload part="button-sign_up">
          sign_up
        </ButtonLink>
        <ButtonLink href={authUrl(AUTH_PATHS.signIn, path)} reload part="button-sign_in">
          sign_in
        </ButtonLink>
      </>
    );
  }
  return (
    <>
      {session.username !== null && (
        <ProfileLink username={session.username} ownProfile={ownProfile === true} />
      )}
      <Button part="button-log_out" onClick={logOut}>
        log_out
      </Button>
    </>
  );
}
