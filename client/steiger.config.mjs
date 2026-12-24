import fsd from '@feature-sliced/steiger-plugin';
import { defineConfig } from 'steiger';

export default defineConfig([
  ...fsd.configs.recommended,
  {
    // Generated code is not part of the slice structure.
    ignores: ['**/generated/**', '**/*.d.css.ts'],
  },
  {
    // The example keeps one slice per layer to show the structure, so most slices have one consumer.
    // Re-enable once the application has real features.
    rules: { 'fsd/insignificant-slice': 'off' },
  },
]);
