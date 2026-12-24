import type { AudioLike } from '@/features/play-channel';

/** Audio element that plays when the test says so. */
export class FakeAudio extends EventTarget implements AudioLike {
  src = '';
  volume = 1;
  ended = false;
  preload: HTMLMediaElement['preload'] = 'auto';
  /** Sources asked to play, in order. */
  readonly played: string[] = [];
  /** Makes the next `play` calls fail with this. */
  refusal: DOMException | undefined;

  play(): Promise<void> {
    this.played.push(this.src);
    return this.refusal ? Promise.reject(this.refusal) : Promise.resolve();
  }

  pause(): void {
    this.dispatchEvent(new Event('pause'));
  }

  load(): void {
    this.dispatchEvent(new Event('emptied'));
  }

  removeAttribute(name: string): void {
    if (name === 'src') {
      this.src = '';
    }
  }

  emit(type: string): void {
    this.dispatchEvent(new Event(type));
  }
}
