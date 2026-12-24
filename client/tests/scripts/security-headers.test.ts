import { describe, expect, it } from 'vitest';

import { parseSecurityHeaders, readSecurityHeaders } from '../../scripts/security-headers';

describe('parseSecurityHeaders', () => {
  it('reads add_header directives and substitutes variables', () => {
    const snippet = [
      '# comment',
      'add_header Content-Security-Policy "connect-src ${SRC}" always;',
      'add_header X-Content-Type-Options "nosniff" always;',
    ].join('\n');

    expect(parseSecurityHeaders(snippet, { SRC: "'self'" })).toEqual({
      'Content-Security-Policy': "connect-src 'self'",
      'X-Content-Type-Options': 'nosniff',
    });
  });

  it('rejects an unknown variable', () => {
    expect(() => parseSecurityHeaders('add_header X "${MISSING}";', {})).toThrow(/MISSING/);
  });
});

describe('readSecurityHeaders', () => {
  it('returns the production CSP with the page origin as the API origin', () => {
    expect(readSecurityHeaders()['Content-Security-Policy']).toContain("connect-src 'self';");
  });
});
