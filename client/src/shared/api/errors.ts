import type { Problem } from './generated';

/** HTTP error response; carries RFC 9457 problem details when the backend sends them. */
export class ApiError extends Error {
  override readonly name = 'ApiError';
  readonly status: number;
  readonly problem: Problem | undefined;
  readonly requestId: string | undefined;

  constructor(status: number, problem: Problem | undefined, requestId: string | undefined) {
    super(problem?.title ?? `Request failed with status ${String(status)}`);
    this.status = status;
    this.problem = problem;
    this.requestId = requestId;
  }
}

/** Narrows `error` to an `ApiError`, optionally with a specific status. */
export function isApiError(error: unknown, status?: number): error is ApiError {
  return error instanceof ApiError && (status === undefined || error.status === status);
}

/** Request that got no response: offline, DNS, CORS, or an aborted connection. */
export class NetworkError extends Error {
  override readonly name = 'NetworkError';

  constructor(cause: unknown) {
    super('Network request failed', { cause });
  }
}

const TRANSIENT_STATUSES = new Set([408, 429]);

/** Whether repeating the request may succeed: no response, a timeout, rate limiting, or a server error. */
export function isTransientError(error: unknown): boolean {
  if (error instanceof NetworkError) {
    return true;
  }
  return error instanceof ApiError && (error.status >= 500 || TRANSIENT_STATUSES.has(error.status));
}

/** Describes a failure in words that can be shown to the user. */
export function getErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const detail = error.problem?.detail;
    return typeof detail === 'string' && detail !== '' ? detail : error.message;
  }
  if (error instanceof NetworkError) {
    return 'Could not reach the server. Check your connection and try again.';
  }
  return 'Something unexpected happened. Try again later.';
}
