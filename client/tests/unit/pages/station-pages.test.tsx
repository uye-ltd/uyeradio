import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { HomePage } from '@/pages/home';
import { NotFoundPage } from '@/pages/not-found';
import { WelcomePage } from '@/pages/welcome';

describe('station pages', () => {
  it('lists the given channels on the title screen', () => {
    render(<WelcomePage channels={[{ id: 1 }, { id: 2 }]} session={null} />);

    expect(screen.getByRole('link', { name: 'CHANNEL 2' })).toHaveAttribute('href', '/channel/2');
    expect(screen.getAllByRole('listitem')).toHaveLength(2);
  });

  it('presents the station on the home page', () => {
    render(<HomePage session={null} />);

    expect(screen.getByRole('img', { name: 'Uyebar Radio' })).toBeVisible();
    expect(screen.getByText('Beauty.')).toBeVisible();
  });

  it('sends a lost visitor to the given page', () => {
    render(<NotFoundPage elsewhere="/channel/2" />);

    expect(screen.getByRole('link', { name: 'somewhere else' })).toHaveAttribute(
      'href',
      '/channel/2',
    );
  });
});
