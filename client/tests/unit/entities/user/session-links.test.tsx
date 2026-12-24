import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { SessionLinks } from '@/entities/user';

const links = (): (string | null)[] =>
  screen.getAllByRole('link').map((link) => link.getAttribute('href'));

describe('SessionLinks', () => {
  it('offers a visitor the gateway sign-up and sign-in', () => {
    render(<SessionLinks session={null} />);

    expect(screen.getByRole('link', { name: 'sign_up' })).toBeVisible();
    expect(links()).toEqual(['/auth/register', '/auth/login']);
  });

  it('offers a listener the profile and log out', () => {
    render(<SessionLinks session={{ username: 'a b' }} />);

    expect(screen.getByRole('link', { name: 'profile' })).toBeVisible();
    expect(links()).toEqual(['/user/a%20b', '/auth/logout']);
  });

  it('leads to the form on the own profile', () => {
    render(<SessionLinks session={{ username: 'listener' }} ownProfile />);

    expect(screen.getByRole('link', { name: '__edit' })).toHaveAttribute('href', '/profile_edit');
  });
});
