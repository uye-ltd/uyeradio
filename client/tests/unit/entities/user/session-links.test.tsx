import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';

import { LogOutContext, SessionLinks } from '@/entities/user';

const links = (): (string | null)[] =>
  screen.getAllByRole('link').map((link) => link.getAttribute('href'));

describe('SessionLinks', () => {
  it('offers a visitor the gateway sign-up and sign-in', () => {
    render(<SessionLinks session={null} />);

    expect(screen.getByRole('link', { name: 'sign_up' })).toBeVisible();
    expect(links()).toEqual(['/auth/register?next=%2F', '/auth/login?next=%2F']);
  });

  it('offers a listener the profile and log out', async () => {
    const logOut = vi.fn();
    render(
      <LogOutContext value={logOut}>
        <SessionLinks session={{ username: 'a b' }} />
      </LogOutContext>,
    );

    expect(links()).toEqual(['/user/a%20b']);
    await userEvent.click(screen.getByRole('button', { name: 'log_out' }));
    expect(logOut).toHaveBeenCalledOnce();
  });

  it('offers only log out without an accepted name, and nothing while unknown', () => {
    const { rerender } = render(<SessionLinks session={{ username: null }} />);
    expect(screen.getByRole('button', { name: 'log_out' })).toBeVisible();
    expect(screen.queryByRole('link')).not.toBeInTheDocument();

    rerender(<SessionLinks session={undefined} />);

    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('leads to the form on the own profile', () => {
    render(<SessionLinks session={{ username: 'listener' }} ownProfile />);

    expect(screen.getByRole('link', { name: '__edit' })).toHaveAttribute('href', '/profile_edit');
  });
});
