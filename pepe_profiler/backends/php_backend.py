"""Backend de PHP basado en phpspy (https://github.com/adsr/phpspy)."""
from __future__ import annotations

from typing import List, Optional

from ..collapsed import CollapsedProfile
from .base import BackendError, ProfilerBackend


class PHPBackend(ProfilerBackend):
    lang = "php"
    binary = "phpspy"

    def profile(
        self,
        duration: int = 10,
        frequency: int = 100,
        pid: Optional[int] = None,
        pgrep: str = "php",
        **kwargs,
    ) -> CollapsedProfile:
        self.ensure_available()

        cmd: List[str] = [
            self.binary,
            "--rate-hz", str(frequency),
            "--limit", str(duration * frequency * 50),  # tope de samples
        ]
        if pid is not None:
            cmd += ["--pid", str(pid)]
        else:
            cmd += ["--pgrep", pgrep]

        # phpspy emite stacks "no colapsadas" (un frame por línea, separadas
        # por línea en blanco). Las colapsamos nosotros.
        proc = self._run(cmd, timeout=duration + 30)
        if proc.returncode != 0 and not proc.stdout:
            raise BackendError(
                f"phpspy falló: {proc.stderr.strip() or 'sin procesos PHP'}"
            )
        return self._parse_phpspy(proc.stdout)

    @staticmethod
    def _parse_phpspy(text: str) -> CollapsedProfile:
        prof = CollapsedProfile()
        current: List[str] = []
        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                if current:
                    prof.add(reversed(current), 1)
                    current = []
                continue
            if line.startswith("#"):
                continue
            # Formato típico:  "<n> <func> <file>:<line>"
            parts = line.split(" ", 1)
            frame = parts[1] if len(parts) == 2 else line
            current.append(frame.replace(";", ","))
        if current:
            prof.add(reversed(current), 1)
        return prof
