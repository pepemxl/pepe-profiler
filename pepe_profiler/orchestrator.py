"""Orquestador: ejecuta uno o varios backends, fusiona y genera el flame graph."""
from __future__ import annotations

import time
from pathlib import Path
from typing import Dict, List, Optional

from .backends import BACKENDS, BackendError
from .collapsed import CollapsedProfile
from .flamegraph import write_html
from .merger import StackMerger


class UnifiedProfiler:
    def __init__(self, output_dir: str | Path = "./profiles") -> None:
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)

    def profile_once(
        self,
        langs: List[str],
        duration: int = 10,
        frequency: int = 99,
        pid: Optional[int] = None,
        appid: Optional[str] = None,
    ) -> Dict[str, Path]:
        merger = StackMerger()
        errors: Dict[str, str] = {}

        for lang in langs:
            backend_cls = BACKENDS.get(lang)
            if backend_cls is None:
                errors[lang] = f"backend desconocido: {lang}"
                continue
            backend = backend_cls()
            try:
                prof = backend.profile(duration=duration, frequency=frequency, pid=pid)
                merger.add_profile(prof, lang=lang, appid=appid)
            except BackendError as exc:
                errors[lang] = str(exc)

        ts = time.strftime("%Y%m%d_%H%M%S")
        col_path = self.output_dir / f"profile_{ts}.col"
        html_path = self.output_dir / f"profile_{ts}.html"
        merger.write(col_path)
        write_html(merger.profile, html_path, title=f"pepe-profiler {ts}")

        return {"collapsed": col_path, "flamegraph": html_path, "errors": errors}
