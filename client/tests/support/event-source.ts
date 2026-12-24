import type { EventSourceLike } from '@/entities/channel';

/** Event source that a test drives. */
export class FakeEventSource extends EventTarget implements EventSourceLike {
  readyState = 1;
  closed = false;

  readonly url: string;

  constructor(url: string) {
    super();
    this.url = url;
  }

  close(): void {
    this.closed = true;
    this.readyState = 2;
  }

  emit(type: string, data?: string): void {
    this.dispatchEvent(data === undefined ? new Event(type) : new MessageEvent(type, { data }));
  }

  /** A failure that the browser retries, or with `forGood` one that it does not. */
  fail({ forGood }: { readonly forGood: boolean }): void {
    this.readyState = forGood ? 2 : 0;
    this.emit('error');
  }
}
