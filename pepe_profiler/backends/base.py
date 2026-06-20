"""Interfaz común de los backends de profiling por lenguaje."""
from __future__ import annotations

import shutil
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path
from typing import List, Optional

from ..collapsed import CollapsedProfile


class BackendError(RuntimeError):
    pass


class ProfilerBackend(ABC):
    #: nombre del lenguaje (clave usada por StackMerger.SUFFIXES)
    lang: str = "native"
    #: binario externo requerido (None si es puro-Python)
    binary: Optional[str] = None

    def available(self) -> bool:
        if self.binary is None:
            return True
        return shutil.which(self.binary) is not None

    def ensure_available(self) -> None:
        if not self.available():
            raise BackendError(
                f"'{self.binary}' no está en el PATH. Instálalo para usar el "
                f"backend de {self.lang} (ver README)."
            )

    @abstractmethod
    def profile(self, duration: int, frequency: int, **kwargs) -> CollapsedProfile:
        """Perfila y devuelve un CollapsedProfile."""

    # Utilidad compartida
    @staticmethod
    def _run(cmd: List[str], timeout: Optional[int] = None) -> subprocess.CompletedProcess:
        try:
            return subprocess.run(
                cmd, capture_output=True, text=True, timeout=timeout, check=False
            )
        except FileNotFoundError as exc:
            raise BackendError(f"No se pudo ejecutar {cmd[0]!r}: {exc}") from exc
