import numpy as np
from typing import overload, Iterator

class Results:
    def __init__(self, n_samples):
        self.time = np.zeros(n_samples)
        self.target_orbit = np.zeros((6, n_samples))
        self.chaser_orbit = np.zeros((6, n_samples))
        self.chaser_attitude = np.zeros((7, n_samples))
        self.delta_v = np.zeros(n_samples)

        self.gyro_bias = np.zeros((3, n_samples))

        self.star_error = np.zeros((3, n_samples))
        self.star_count = np.zeros(n_samples)

        self.est_attitude_err = np.zeros((3, n_samples))
        self.est_attitude_bounds = np.zeros((3, n_samples))
        self.est_bias = np.zeros((3, n_samples))
        self.est_bias_bounds = np.zeros((3, n_samples))

        self._n = n_samples

    def __len__(self):
        return self._n
    
    @overload
    def __getitem__(self, i: int) -> "ResultView": ...
    @overload
    def __getitem__(self, i: slice) -> "list[ResultView]": ...
    def __getitem__(self, i):
        if isinstance(i, slice):
            return [self[j] for j in range(*i.indices(self._n))]
        if i < 0:
            i += self._n
        if not 0 <= i < self._n:
            raise IndexError(i)
        return ResultView(self, i)

    def __iter__(self)  -> "Iterator[ResultView]":
        return (ResultView(self, i) for i in range(self._n))

class ResultView:
    """Proxy that reads/writes into the parent's column arrays."""
    __slots__ = ("_results", "_i")

    time: float
    target_orbit: np.ndarray
    chaser_orbit: np.ndarray
    chaser_attitude: np.ndarray
    delta_v: float
    gyro_bias: np.ndarray
    star_error: np.ndarray
    star_count: float
    est_attitude_err: np.ndarray
    est_attitude_bounds: np.ndarray

    def __init__(self, results, i):
        object.__setattr__(self, "_results", results)
        object.__setattr__(self, "_i", i)

    def __getattr__(self, name):
        if isinstance(getattr(self._results, name), np.ndarray):
            return getattr(self._results, name).T[self._i]
        else:
            return getattr(self._results, name)[self._i]

    def __setattr__(self, name, value):
        if isinstance(getattr(self._results, name), np.ndarray):
            getattr(self._results, name).T[self._i] = value
        else:
            getattr(self._results, name)[self._i] = value

    def __repr__(self):
        s, i = self._results, self._i
        return f"Result({s.target_orbit[i]}, {s.chaser_orbit[i]})"