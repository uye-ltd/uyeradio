import { http, HttpResponse } from 'msw';

/** Handlers implementing `openapi/openapi.json`. */
export function createHandlers(baseUrl = '') {
  return [
    http.get(`${baseUrl}/live`, () => HttpResponse.json({ status: 'ok' })),
    http.get(`${baseUrl}/ready`, () =>
      HttpResponse.json({ status: 'ok', dependencies: { database: 'ok' } }),
    ),
  ];
}
