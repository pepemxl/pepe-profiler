"""Backend nativo (C/C++/Go/Rust) basado en linux `perf`.

Requiere permisos: perf_event_paranoid <= 1 (idealmente -1 para system-wide)
y kptr_restrict = 0 para resolver símbolos del kernel.
"""
from __future__ import annotations

import tempfile
from pathlib import Path
from typing import List, Optional

from ..collapsed import CollapsedProfile
from .base import BackendError, ProfilerBackend


class NativeBackend(ProfilerBackend):
    lang = "native"
    binary = "perf"

    def profile(
        self,
        duration: int = 10,
        frequency: int = 99,
        pid: Optional[int] = None,
        system_wide: bool = True,
        **kwargs,
    ) -> CollapsedProfile:
        self.ensure_available()
        self._check_permissions()

        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp) / "perf.data"
            cmd: List[str] = [
                self.binary, "record",
                "-g",                       # call graphs
                "-F", str(frequency),
                "-o", str(data),
            ]
            if pid is not None:
                cmd += ["-p", str(pid)]
            elif system_wide:
                cmd += ["-a"]
            cmd += ["--", "sleep", str(duration)]

            rec = self._run(cmd, timeout=duration + 30)
            if rec.returncode != 0:
                raise BackendError(f"perf record falló: {rec.stderr.strip()}")

            script = self._run([self.binary, "script", "-i", str(data)], timeout=120)
            if script.returncode != 0:
                raise BackendError(f"perf script falló: {script.stderr.strip()}")
            return self._parse_perf_script(script.stdout)

    def _check_permissions(self) -> None:
        try:
            level = int(Path("/proc/sys/kernel/perf_event_paranoid").read_text().strip())
        except (OSError, ValueError):
            return  # no podemos saberlo; dejamos que perf falle con su mensaje
        if level > 1:
            raise BackendError(
                f"perf_event_paranoid={level} no permite profiling. Ejecuta:\n"
                "  sudo sysctl kernel.perf_event_paranoid=-1\n"
                "  sudo sysctl kernel.kptr_restrict=0"
            )

    @staticmethod
    def _parse_perf_script(text: str) -> CollapsedProfile:
        """Parser de la salida de `perf script` al formato collapsed.

        Bloques separados por línea en blanco: 1ª línea = cabecera del sample,
        siguientes = frames (de hoja a raíz). Invertimos a raíz->hoja.
        """
        prof = CollapsedProfile()
        current: List[str] = []
        in_stack = False
        for raw in text.splitlines():
            line = raw.rstrip()
            if not line.strip():
                if current:
                    prof.add(reversed(current), 1)
                    current = []
                in_stack = False
                continue
            if not line.startswith((" ", "\t")):
                # cabecera del sample (comm pid ... ): empieza un stack nuevo
                in_stack = True
                current = []
                continue
            if in_stack:
                # "    addr funcname (dso)"  -> nos quedamos con funcname
                parts = line.split()
                if len(parts) >= 2:
                    func = parts[1]
                else:
                    func = parts[0]
                current.append(func.replace(";", ","))
        if current:
            prof.add(reversed(current), 1)
        return prof
