import type { ReactNode } from 'react';

import { SessionLinks } from '@/entities/user';
import { ButtonRow, Column, InfoBlock, Stage } from '@/shared/ui';

/** Shown to a visitor on a page for listeners. */
export function SignInRequiredPage(): ReactNode {
  return (
    <Stage>
      <Column
        side="left"
        top={
          <InfoBlock>
            <h1>Listeners only</h1>
            <p>sign_in to see this page.</p>
          </InfoBlock>
        }
        bottom={null}
      />
      <Column
        side="right"
        actions={
          <ButtonRow>
            <SessionLinks session={null} />
          </ButtonRow>
        }
        bottom={null}
      />
    </Stage>
  );
}
