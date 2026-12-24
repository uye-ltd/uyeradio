import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';

import { Footer } from '@/widgets/footer';
import { Sidebar } from '@/widgets/sidebar';

describe('frame', () => {
  it('lists the channels with their tags', () => {
    render(
      <Sidebar
        random={() => 0}
        channels={[
          {
            id: 2,
            slug: 'b',
            streamUrl: '/stream/b',
            color: 'red',
            tags: ['a', 'b'],
            current: null,
            covers: [],
          },
        ]}
      />,
    );

    const link = screen.getByRole('link', { name: /CHANNEL 2/ });
    expect(link).toHaveAttribute('href', '/channel/2');
    expect(link).toHaveTextContent('(a, b)');
  });

  it('signs the footer', () => {
    render(<Footer />);

    expect(screen.getByRole('contentinfo')).toHaveTextContent('Uyebar Technologies');
  });
});
