"""Unifica stacks de varios lenguajes en un único perfil colapsado.

Convención de sufijos (compatible con la coloración de flamegraph.pl/d3):
    _[p]    -> Python
    _[php]  -> PHP
    _[k]    -> kernel
    (vacío) -> nativo (C/C++/Go)

Opcionalmente inyecta un frame `appid: <servicio>` cerca de la raíz para
poder separar procesos/servicios dentro del mismo flame graph.
"""
from __future__ import annotations

from pathlib import Path
from typing import Iterable, Optional

from .collapsed import CollapsedProfile, iter_collapsed

SUFFIXES = {
    "python": "_[p]",
    "php": "_[php]",
    "native": "",
    "kernel": "_[k]",
    "ruby": "_[rb]",
    "nodejs": "_[js]",
}


class StackMerger:
    def __init__(self) -> None:
        self.profile = CollapsedProfile()

    def add_stack(
        self,
        frames: Iterable[str],
        samples: int,
        lang: str = "native",
        appid: Optional[str] = None,
    ) -> None:
        suffix = SUFFIXES.get(lang, "")
        frames = [f"{f}{suffix}" if suffix and not f.endswith(suffix) else f for f in frames]
        if appid:
            frames = [f"appid: {appid}", *frames]
        self.profile.add(frames, samples)

    def add_profile(
        self, profile: CollapsedProfile, lang: str = "native", appid: Optional[str] = None
    ) -> None:
        for frames, samples in profile.stacks.items():
            self.add_stack(frames, samples, lang=lang, appid=appid)

    def add_collapsed_file(
        self, path: str | Path, lang: str = "native", appid: Optional[str] = None
    ) -> None:
        for frames, samples in iter_collapsed(path):
            self.add_stack(frames, samples, lang=lang, appid=appid)

    def write(self, path: str | Path) -> Path:
        return self.profile.dump(path)
