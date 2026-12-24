import { useQuery } from '@tanstack/react-query';
import { useParams } from '@tanstack/react-router';
import { useEffect } from 'react';
import type { ReactNode } from 'react';

import {
  SignedOutError,
  useMe,
  UserNotFoundError,
  userQueries,
  useSession,
  useUserRepository,
} from '@/entities/user';
import { useEditProfile } from '@/features/edit-profile';
import { ProfilePage } from '@/pages/profile';
import { ProfileEditPage } from '@/pages/profile-edit';
import { SignInRequiredPage } from '@/pages/sign-in-required';
import { getErrorMessage } from '@/shared/api';
import { Button, Notice, NoticeArea } from '@/shared/ui';

import { Missing } from './missing';

function LoadFailure({
  error,
  onRetry,
}: {
  readonly error: Error;
  readonly onRetry: () => void;
}): ReactNode {
  return (
    <NoticeArea>
      <Notice message={getErrorMessage(error)}>
        <Button onClick={onRetry}>retry</Button>
      </Notice>
    </NoticeArea>
  );
}

function ListenerProfile({ username }: { readonly username: string }): ReactNode {
  const session = useSession();
  const { refetch: refetchMe } = useMe();
  const query = useQuery(userQueries.profile(useUserRepository(), username));
  const signedOut = query.error instanceof SignedOutError;

  useEffect(() => {
    if (signedOut) {
      void refetchMe();
    }
  }, [signedOut, refetchMe]);

  if (query.error instanceof UserNotFoundError) {
    return <Missing />;
  }
  return (
    <>
      <ProfilePage
        username={query.data?.username ?? username}
        session={session}
        profile={query.data ?? null}
      />
      {query.isError && !signedOut && (
        <LoadFailure error={query.error} onRetry={() => void query.refetch()} />
      )}
    </>
  );
}

export function ProfileRoute(): ReactNode {
  const { username } = useParams({ from: '/frame/user/$username' });
  const session = useSession();
  if (session === null) {
    return <SignInRequiredPage />;
  }
  // A profile is asked for only once the visitor turns out to be a listener.
  if (session === undefined) {
    return <ProfilePage username={username} session={session} profile={null} />;
  }
  return <ListenerProfile username={username} />;
}

function EditNotices({ form }: { readonly form: ReturnType<typeof useEditProfile> }): ReactNode {
  const { data: me, error, refetch } = useMe();
  return (
    <>
      {error !== null && me === undefined && (
        <LoadFailure error={error} onRetry={() => void refetch()} />
      )}
      {form.error !== undefined && (
        <NoticeArea>
          <Notice message={form.error} onDismiss={form.dismissError} />
        </NoticeArea>
      )}
    </>
  );
}

export function ProfileEditRoute(): ReactNode {
  const { data: me } = useMe();
  const profile = me?.status === 'listener' ? me.profile : undefined;
  const form = useEditProfile(profile);
  if (me?.status === 'anonymous') {
    return <SignInRequiredPage />;
  }
  return (
    <>
      <ProfileEditPage key={form.revision} profile={profile ?? null} onSubmit={form.submit} />
      <EditNotices form={form} />
    </>
  );
}
