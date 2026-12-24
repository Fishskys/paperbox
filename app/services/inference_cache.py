"""Bounded process-local inference results with one producer per key."""

from collections import OrderedDict
from collections.abc import Callable, Hashable
from concurrent.futures import Future
from threading import Lock


class InferenceCache[T]:
    def __init__(self) -> None:
        self._lock = Lock()
        self._values: OrderedDict[Hashable, T] = OrderedDict()
        self._pending: dict[Hashable, Future[T]] = {}

    def get(self, key: Hashable, capacity: int, compute: Callable[[], T]) -> T:
        with self._lock:
            if key in self._values:
                self._values.move_to_end(key)
                return self._values[key]
            future = self._pending.get(key)
            leader = future is None
            if future is None:
                future = self._pending[key] = Future()
        if not leader:
            return future.result()

        # Inference and waiting must not block unrelated keys. A degraded
        # response is shared with current waiters only, never retained.
        try:
            value = compute()
            if capacity > 0 and value is not None:
                with self._lock:
                    self._values[key] = value
                    while len(self._values) > capacity:
                        self._values.popitem(last=False)
        except BaseException as exc:
            future.set_exception(exc)
            raise
        else:
            future.set_result(value)
            return value
        finally:
            with self._lock:
                del self._pending[key]
