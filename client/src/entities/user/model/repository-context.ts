import { createRequiredContext } from '@/shared/lib/react';

import type { UserRepository } from './repository';

const { Provider, useValue } = createRequiredContext<UserRepository>('UserRepositoryContext');

/** Provides the user repository; the application wires the adapter here. */
export const UserRepositoryProvider = Provider;

/** Returns the user repository from the nearest provider. */
export const useUserRepository = useValue;
