from typing import final


@final
class Backoff:
    """Delays that double from `first` to `most` until reset."""

    def __init__(self, first: float = 0.5, most: float = 30.0) -> None:
        self._first = first
        self._most = most
        self._delay = first

    def next(self) -> float:
        """Return the delay to wait now."""
        delay, self._delay = self._delay, min(self._delay * 2, self._most)
        return delay

    def reset(self) -> None:
        """Start over after a success."""
        self._delay = self._first
