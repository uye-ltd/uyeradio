import { createMemoryHistory } from '@tanstack/react-router';
import type { RouterHistory } from '@tanstack/react-router';
import { render } from '@testing-library/react';

import { App } from '@/app/app';
import { createDependencies } from '@/app/composition/dependencies';
import type { AppDependencies } from '@/app/composition/dependencies';
import { readAppConfig } from '@/shared/config';
import { createNoopLogger } from '@/shared/lib/logger';
import { createHandlers, createMockBackend } from '@/shared/mocks';
import type { MockBackend } from '@/shared/mocks';

import { FakeAudio } from './audio';
import { FakeEventSource } from './event-source';
import { server } from './msw';
import { createTestQueryClient } from './query-client';

export interface TestApp {
  readonly backend: MockBackend;
  readonly audio: FakeAudio;
  readonly events: readonly FakeEventSource[];
  readonly history: RouterHistory;
  readonly dependencies: AppDependencies;
}

/** Renders the application at `path` against the mock backend, with fake audio and events. */
export function renderApp(path: string, { signedIn = false } = {}): TestApp {
  const backend = createMockBackend({ signedIn });
  server.use(...createHandlers(window.location.origin, backend));

  const audio = new FakeAudio();
  const events: FakeEventSource[] = [];
  const dependencies: AppDependencies = {
    ...createDependencies(
      readAppConfig({ API_BASE_URL: window.location.origin }),
      createNoopLogger(),
      {
        createAudio: () => audio,
        createEventSource: (url) => {
          const source = new FakeEventSource(url);
          events.push(source);
          backend.listen((channel) => {
            source.emit('channel', JSON.stringify(channel));
          });
          return source;
        },
      },
    ),
    queryClient: createTestQueryClient(),
  };
  const history = createMemoryHistory({ initialEntries: [path] });
  render(<App dependencies={dependencies} history={history} />);
  return { backend, audio, events, history, dependencies };
}
