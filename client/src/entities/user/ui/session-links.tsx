import type { ReactNode } from 'react';

import { AUTH_PATHS } from '@/shared/config';
import { ButtonLink } from '@/shared/ui';

import type { Session } from '../model/user';

export interface SessionLinksProps {
  readonly session: Session | null;
  /** On the listener's own profile the profile link leads to the form instead. */
  readonly ownProfile?: boolean | undefined;
}

/** `sign_up` and `sign_in` for a visitor; the profile and `log_out` for a listener. */
export function SessionLinks({ session, ownProfile }: SessionLinksProps): ReactNode {
  if (session === null) {
    return (
      <>
        <ButtonLink href={AUTH_PATHS.signUp} reload part="button-sign_up">
          sign_up
        </ButtonLink>
        <ButtonLink href={AUTH_PATHS.signIn} reload part="button-sign_in">
          sign_in
        </ButtonLink>
      </>
    );
  }
  return (
    <>
      {ownProfile === true ? (
        <ButtonLink href="/profile_edit" part="button-__edit">
          __edit
        </ButtonLink>
      ) : (
        <ButtonLink href={`/user/${encodeURIComponent(session.username)}`} part="button-profile">
          profile
        </ButtonLink>
      )}
      <ButtonLink href={AUTH_PATHS.logOut} reload part="button-log_out">
        log_out
      </ButtonLink>
    </>
  );
}
