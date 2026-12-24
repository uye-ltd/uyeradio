import { fireEvent, render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import type { Channel } from '@/entities/channel';
import { ChannelPage } from '@/pages/channel';

const CHANNEL: Channel = {
  id: 1,
  slug: 'traumprinz',
  streamUrl: '/stream/traumprinz',
  color: 'blue',
  tags: ['lost house', 'planet uterus'],
  current: {
    playId: 'p',
    artist: 'DJ Healer',
    title: 'Great Escape',
    year: '2018',
    album: 'Nothing 2 Loose',
    label: 'All Possible Worlds',
  },
  covers: ['/covers/1.webp', '/covers/2.webp', '/covers/3.webp'],
};

describe('ChannelPage', () => {
  it('shows the channel, the track on air, and its cover', () => {
    render(
      <ChannelPage
        channelId={1}
        channel={CHANNEL}
        random={() => 0}
        session={null}
        player={{ playing: false, volume: 1 }}
        save={{ disabled: false }}
      />,
    );

    expect(screen.getByRole('heading', { name: 'Channel 1' })).toBeVisible();
    expect(screen.getByText('lost house, planet uterus')).toBeVisible();
    expect(screen.getByText(/Great Escape/)).toHaveTextContent('2018 -- Nothing 2 Loose');
    expect(screen.getByRole('img', { name: 'Cover of the track on air' })).toHaveAttribute(
      'src',
      '/covers/1.webp',
    );
    expect(screen.queryByRole('button', { name: 'save' })).not.toBeInTheDocument();
  });

  it('passes the listener controls on', async () => {
    const onToggle = vi.fn();
    const onSave = vi.fn();
    const onVolumeChange = vi.fn();
    render(
      <ChannelPage
        channelId={1}
        channel={CHANNEL}
        session={{ username: 'listener' }}
        player={{ playing: true, volume: 0.5, onToggle, onVolumeChange }}
        save={{ disabled: false, onSave }}
      />,
    );

    await userEvent.click(screen.getByRole('button', { name: 'stop' }));
    await userEvent.click(screen.getByRole('button', { name: 'save' }));
    fireEvent.change(screen.getByRole('slider', { name: 'volume' }), { target: { value: '0.25' } });

    expect(onToggle).toHaveBeenCalledOnce();
    expect(onSave).toHaveBeenCalledOnce();
    expect(onVolumeChange).toHaveBeenCalledWith(0.25);
  });

  it('waits for the channel list with an empty sleeve', () => {
    render(
      <ChannelPage
        channelId={2}
        channel={null}
        session={{ username: 'listener' }}
        player={{ playing: false, volume: 1 }}
        save={{ disabled: true }}
      />,
    );

    expect(screen.getByRole('heading', { name: 'Channel 2' })).toBeVisible();
    expect(screen.getByRole('button', { name: 'save' })).toHaveAttribute('data-disabled');
    expect(
      screen.queryByRole('img', { name: 'Cover of the track on air' }),
    ).not.toBeInTheDocument();
  });
});
