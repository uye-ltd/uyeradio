import { backoffDelay } from '@/shared/lib/backoff';

/** The part of `EventSource` that the feed uses. */
export interface EventSourceLike {
  readonly readyState: number;
  addEventListener(type: string, listener: (event: Event) => void): void;
  close(): void;
}

export type EventSourceFactory = (url: string) => EventSourceLike;

const CLOSED = 2;

/**
 * Passes the data of server-sent events to the listener of their name. `EventSource` reconnects by itself
 * after a broken connection; one that it closed for good, such as after an error status, is
 * replaced with backoff.
 */
export function watchEvents(
  create: EventSourceFactory,
  url: string,
  listeners: Readonly<Record<string, (data: string) => void>>,
): () => void {
  let source: EventSourceLike;
  let timer: ReturnType<typeof setTimeout> | undefined;
  let attempt = 0;
  let stopped = false;

  const connect = (): void => {
    source = create(url);
    source.addEventListener('open', () => {
      attempt = 0;
    });
    for (const [name, onData] of Object.entries(listeners)) {
      source.addEventListener(name, (event) => {
        onData(String((event as MessageEvent).data));
      });
    }
    source.addEventListener('error', () => {
      if (!stopped && source.readyState === CLOSED && timer === undefined) {
        timer = setTimeout(() => {
          timer = undefined;
          connect();
        }, backoffDelay(attempt++));
      }
    });
  };
  connect();

  return () => {
    stopped = true;
    clearTimeout(timer);
    source.close();
  };
}
