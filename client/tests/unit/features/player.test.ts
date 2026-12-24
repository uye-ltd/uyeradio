import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { createPlayer } from '@/features/play-channel';
import { FakeAudio } from '@tests/support/audio';

const BLUE = { id: 1, streamUrl: '/stream/blue' };
const RED = { id: 2, streamUrl: '/stream/red' };

function start() {
  const audio = new FakeAudio();
  const player = createPlayer(() => audio);
  return { audio, player };
}

describe('player', () => {
  beforeEach(() => {
    vi.useFakeTimers();
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  it('connects only on play, without preload, and drops the connection on stop', () => {
    const createAudio = vi.fn(() => new FakeAudio());
    const player = createPlayer(createAudio);
    expect(createAudio).not.toHaveBeenCalled();

    player.play(BLUE);
    const audio = createAudio.mock.results[0]!.value as FakeAudio;
    audio.emit('playing');
    expect(audio.preload).toBe('none');
    expect(player.getState()).toMatchObject({ channelId: 1, status: 'playing' });

    player.stop();
    expect(audio.src).toBe('');
    expect(player.getState().status).toBe('stopped');
  });

  it('switches to another channel on the same element', () => {
    const { audio, player } = start();
    player.play(BLUE);
    player.play(RED);

    expect(audio.played).toEqual(['/stream/blue', '/stream/red']);
    expect(player.getState().channelId).toBe(2);
  });

  it('resumes the channel chosen last and ignores play before one', () => {
    const { audio, player } = start();
    player.play();
    expect(audio.played).toEqual([]);

    player.play(BLUE);
    player.stop();
    player.play();

    expect(audio.played).toEqual(['/stream/blue', '/stream/blue']);
  });

  it.each(['error', 'ended'])('reconnects with backoff after %s until stopped', (failure) => {
    const { audio, player } = start();
    player.play(BLUE);

    audio.emit(failure);
    expect(player.getState().status).toBe('connecting');
    vi.advanceTimersByTime(1000);
    expect(audio.played).toHaveLength(2);
    audio.emit(failure);
    vi.advanceTimersByTime(1999);
    expect(audio.played).toHaveLength(2);
    vi.advanceTimersByTime(1);
    expect(audio.played).toHaveLength(3);

    audio.emit(failure);
    player.stop();
    vi.advanceTimersByTime(60_000);
    expect(audio.played).toHaveLength(3);
  });

  it('starts the backoff over after a working connection', () => {
    const { audio, player } = start();
    player.play(BLUE);
    audio.emit('error');
    vi.advanceTimersByTime(1000);
    audio.emit('playing');

    audio.emit('error');
    vi.advanceTimersByTime(1000);

    expect(audio.played).toHaveLength(3);
  });

  it('reconnects a stalled stream, but not one that keeps coming', () => {
    const { audio, player } = start();
    player.play(BLUE);
    audio.emit('playing');
    for (let second = 0; second < 30; second += 5) {
      vi.advanceTimersByTime(5000);
      audio.emit('timeupdate');
    }
    expect(audio.played).toHaveLength(1);

    vi.advanceTimersByTime(11_000);

    expect(audio.played).toHaveLength(2);
  });

  it('stops when something else pauses it, but not at the end of a stream', () => {
    const { audio, player } = start();
    player.play(BLUE);
    audio.ended = true;
    audio.emit('pause');
    expect(player.getState().status).toBe('connecting');

    audio.ended = false;
    audio.emit('pause');

    expect(player.getState().status).toBe('stopped');
  });

  it('waits for the listener when autoplay is refused', async () => {
    const { audio, player } = start();
    audio.refusal = new DOMException('no', 'NotAllowedError');

    player.play(BLUE);
    await vi.advanceTimersByTimeAsync(60_000);

    expect(player.getState().status).toBe('stopped');
    expect(audio.played).toHaveLength(1);
  });

  it('retries when the source cannot be played', async () => {
    const { audio, player } = start();
    audio.refusal = new DOMException('404', 'NotSupportedError');

    player.play(BLUE);
    await vi.advanceTimersByTimeAsync(1000);

    expect(audio.played).toHaveLength(2);
    player.stop();
  });

  it('keeps the volume across visits within its range', () => {
    const { audio, player } = start();
    player.play(BLUE);

    player.setVolume(0.4);
    expect(audio.volume).toBe(0.4);
    expect(createPlayer().getState().volume).toBe(0.4);

    player.setVolume(7);
    expect(player.getState().volume).toBe(1);
  });

  it('works without storage', () => {
    const denied = (): never => {
      throw new DOMException('denied', 'SecurityError');
    };
    vi.stubGlobal('localStorage', { getItem: denied, setItem: denied });
    const { player } = start();

    player.setVolume(0.3);

    expect(player.getState().volume).toBe(0.3);
  });

  it('stops telling a listener that left', () => {
    const { player } = start();
    const listener = vi.fn();
    const leave = player.subscribe(listener);
    player.setVolume(0.5);
    leave();
    player.setVolume(0.6);

    expect(listener).toHaveBeenCalledOnce();
  });
});
