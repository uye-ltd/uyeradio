import * as z from 'zod';

// Zod compiles schemas with `new Function`, which the CSP forbids. Runs before any schema is created.
z.config({ jitless: true });
