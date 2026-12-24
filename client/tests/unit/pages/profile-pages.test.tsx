import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import type { Profile } from '@/entities/user';
import { ProfilePage } from '@/pages/profile';
import { ProfileEditPage } from '@/pages/profile-edit';

const PROFILE: Profile = {
  username: 'listener',
  bio: 'digging',
  avatars: ['/a/1', '/a/2', '/a/3'],
  tracks: [
    {
      id: 't1',
      title: 'Gone',
      artist: 'Traumprinz',
      album: 'Mothercave',
      year: '2014',
      label: '',
      channelId: 1,
      savedAt: '2026-01-01T00:00:00Z',
    },
    {
      id: 't2',
      title: 'Heaven',
      artist: 'DJ Healer',
      album: 'Nothing 2 Loose',
      year: '2018',
      label: '',
      channelId: 1,
      savedAt: '2026-01-01T00:00:00Z',
    },
  ],
};

const avatarFile = new File(['x'], 'a.png', { type: 'image/png' });

describe('ProfilePage', () => {
  it('shows the bio, the avatar, and the saved tracks of another listener', () => {
    render(<ProfilePage username="listener" session={{ username: 'other' }} profile={PROFILE} />);

    expect(screen.getByRole('heading', { name: '@listener' })).toBeVisible();
    expect(screen.getByRole('img', { name: 'Avatar of listener' })).toHaveAttribute('src', '/a/1');
    expect(screen.getAllByRole('listitem')).toHaveLength(2);
    expect(screen.getByRole('link', { name: 'profile' })).toHaveAttribute('href', '/user/other');
  });

  it('offers the form on the own profile', () => {
    render(<ProfilePage username="listener" session={{ username: 'listener' }} profile={null} />);

    expect(screen.getByRole('link', { name: '__edit' })).toBeVisible();
    expect(screen.queryByRole('listitem')).not.toBeInTheDocument();
  });
});

describe('ProfileEditPage', () => {
  it('submits the whole form at once', async () => {
    const onSubmit = vi.fn<(form: FormData) => void>();
    render(<ProfileEditPage profile={PROFILE} onSubmit={onSubmit} />);

    await userEvent.clear(screen.getByRole('textbox', { name: '@listener bio:' }));
    await userEvent.type(screen.getByRole('textbox'), 'new bio');
    await userEvent.click(screen.getByRole('checkbox', { name: /Heaven/ }));
    await userEvent.click(screen.getByRole('button', { name: 'apply' }));

    const form = onSubmit.mock.calls[0]![0];
    expect(form.get('bio')).toBe('new bio');
    expect(form.getAll('delete_track_ids')).toEqual(['t2']);
  });

  it('keeps only the avatar source chosen last', async () => {
    render(<ProfileEditPage profile={PROFILE} />);
    const number = screen.getByRole('spinbutton', { name: 'avatar number' });
    const fileButton = screen.getByRole('button', { name: 'file' });

    await userEvent.upload(screen.getByLabelText('avatar file'), avatarFile);
    expect(fileButton).toHaveAttribute('data-active', 'true');

    await userEvent.clear(number);
    await userEvent.type(number, '1234');
    expect(number).toHaveValue(123);
    expect(number).toHaveAttribute('data-active', 'true');
    expect(fileButton).toHaveAttribute('data-active', 'false');

    await userEvent.upload(screen.getByLabelText('avatar file'), avatarFile);
    expect(number).toHaveValue(0);
  });

  it('opens the file dialog from the file button', async () => {
    render(<ProfileEditPage profile={PROFILE} />);
    const open = vi.spyOn(screen.getByLabelText<HTMLInputElement>('avatar file'), 'click');

    await userEvent.click(screen.getByRole('button', { name: 'file' }));
    await userEvent.upload(screen.getByLabelText('avatar file'), []);

    expect(open).toHaveBeenCalled();
    expect(screen.getByRole('button', { name: 'file' })).toHaveAttribute('data-active', 'false');
  });

  it('submits without a handler and shows nothing until the profile arrives', async () => {
    const { rerender } = render(<ProfileEditPage profile={PROFILE} />);
    await userEvent.click(screen.getByRole('button', { name: 'apply' }));

    rerender(<ProfileEditPage profile={null} />);

    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });
});
