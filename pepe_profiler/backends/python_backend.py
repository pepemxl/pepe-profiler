"""Backend de Python.

Si hay un PID objetivo usa py-spy (perfila procesos externos sin tocarlos).
Si no hay py-spy pero se perfila el proceso actual, cae al sampler builtin.
"""
from __future__ import annotations

import os
from typing import Optional

from ..collapsed import CollapsedProfile
from ..sampler import SamplingProfiler
from .base import BackendError, ProfilerBackend


class PythonBackend(ProfilerBackend):
    lang = "python"
    binary = "py-spy"

    def profile(
        self,
        duration: int = 10,
        frequency: int = 100,
        pid: Optional[int] = None,
        **kwargs,
    ) -> CollapsedProfile:
        # py-spy es la vía preferida (perfila por PID, incl. procesos ajenos).
        if self.available() and pid is not None:
            return self._profile_pyspy(pid, duration, frequency)

        if pid is not None and pid != os.getpid():
            raise BackendError(
                "Perfilar otro PID requiere py-spy. Instálalo con "
                "`pip install py-spy` o descarga el binario."
            )

        # Fallback: sampler puro-Python para el proceso actual.
        sampler = SamplingProfiler(hz=frequency)
        sampler.start()
        import time

        time.sleep(duration)
        return sampler.stop()

    def _profile_pyspy(self, pid: int, duration: int, frequency: int) -> CollapsedProfile:
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".col", delete=False) as tmp:
            out = tmp.name
        cmd = [
            self.binary,
            "record",
            "--pid", str(pid),
            "--duration", str(duration),
            "--rate", str(frequency),
            "--format", "raw",  # raw == collapsed
            "--output", out,
            "--nonblocking",
        ]
        proc = self._run(cmd, timeout=duration + 30)
        if proc.returncode != 0:
            raise BackendError(f"py-spy falló: {proc.stderr.strip() or proc.stdout.strip()}")
        return CollapsedProfile.load(out)
