"""Sampling profiler puro-Python (in-process).

No requiere herramientas externas: muestrea periódicamente las pilas de
todos los hilos vivos con `sys._current_frames()` desde un hilo de fondo.
Es estadístico (igual que py-spy/perf): cuanto más tiempo pasa el programa
en una función, más veces aparece su stack en las muestras.

Limitación: sólo perfila el proceso actual. Para perfilar otro PID sin
modificar el código objetivo, usa el backend py-spy.
"""
from __future__ import annotations

import collections
import os
import sys
import threading
import time
from types import FrameType
from typing import Optional

from .collapsed import CollapsedProfile


def _format_frame(frame: FrameType) -> str:
    code = frame.f_code
    name = code.co_name
    # co_qualname existe en 3.11+, da nombres tipo Clase.metodo.
    qual = getattr(code, "co_qualname", None)
    if qual:
        name = qual
    filename = os.path.basename(code.co_filename) or "?"
    label = f"{name} ({filename}:{code.co_firstlineno})"
    # Los frames no pueden contener ';' (separador del formato collapsed).
    return label.replace(";", ",")


class SamplingProfiler:
    def __init__(self, hz: int = 100, include_idle: bool = False) -> None:
        if hz <= 0:
            raise ValueError("hz debe ser > 0")
        self.interval = 1.0 / hz
        self.include_idle = include_idle
        self._counts: "collections.Counter[tuple]" = collections.Counter()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._sampler_ident: int = -1
        self.samples_taken = 0

    def _snapshot(self) -> None:
        frames = sys._current_frames()
        for ident, frame in frames.items():
            if ident == self._sampler_ident:
                continue
            stack = []
            f: Optional[FrameType] = frame
            while f is not None:
                stack.append(_format_frame(f))
                f = f.f_back
            stack.reverse()  # raíz primero
            if stack:
                self._counts[tuple(stack)] += 1
        self.samples_taken += 1

    def _run(self) -> None:
        self._sampler_ident = threading.get_ident()
        next_t = time.perf_counter()
        while not self._stop.is_set():
            self._snapshot()
            next_t += self.interval
            sleep = next_t - time.perf_counter()
            if sleep > 0:
                self._stop.wait(sleep)
            else:
                # Nos retrasamos: re-sincronizamos para no acumular deuda.
                next_t = time.perf_counter()

    def start(self) -> "SamplingProfiler":
        if self._thread is not None:
            raise RuntimeError("el profiler ya está corriendo")
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run, name="pepe-sampler", daemon=True
        )
        self._thread.start()
        return self

    def stop(self) -> CollapsedProfile:
        if self._thread is None:
            raise RuntimeError("el profiler no está corriendo")
        self._stop.set()
        self._thread.join()
        self._thread = None
        return self.result()

    def result(self) -> CollapsedProfile:
        prof = CollapsedProfile()
        for stack, count in self._counts.items():
            prof.add(stack, count)
        prof.comments.append(
            f"# pepe-profiler builtin sampler: {self.samples_taken} samples "
            f"@ {1.0 / self.interval:.0f}Hz"
        )
        return prof

    # Permite usarlo como context manager: `with SamplingProfiler() as p: ...`
    def __enter__(self) -> "SamplingProfiler":
        return self.start()

    def __exit__(self, *exc) -> None:
        self.stop()
