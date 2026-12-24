import { createRequiredContext } from '@/shared/lib/react';

import type { ChannelRepository } from './repository';

const { Provider, useValue } = createRequiredContext<ChannelRepository>('ChannelRepositoryContext');

/** Provides the channel repository; the application wires the adapter here. */
export const ChannelRepositoryProvider = Provider;

/** Returns the channel repository from the nearest provider. */
export const useChannelRepository = useValue;
