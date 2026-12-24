/** Raised when the request needs a login that is missing or has ended. */
export class SignedOutError extends Error {
  override readonly name = 'SignedOutError';

  constructor() {
    super('Your session has ended. Sign in again.');
  }
}

/** Raised when the server refuses the name of the login. */
export class NameRefusedError extends Error {
  override readonly name = 'NameRefusedError';

  constructor() {
    super('Your listener name is not accepted. Log in again.');
  }
}

/** Raised when no listener has the name. */
export class UserNotFoundError extends Error {
  override readonly name = 'UserNotFoundError';

  constructor() {
    super('No such listener');
  }
}

/** Raised when the play to save is no longer known. */
export class PlayGoneError extends Error {
  override readonly name = 'PlayGoneError';

  constructor() {
    super('This track can no longer be saved.');
  }
}

/** Raised when the profile form is refused; the message says why. */
export class ProfileRejectedError extends Error {
  override readonly name = 'ProfileRejectedError';
}
