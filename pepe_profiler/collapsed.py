"""Lectura/escritura del formato *collapsed stack* (estilo Brendan Gregg).

Cada línea es:  frame1;frame2;frame3 <samples>

Las líneas que empiezan con '#' son metadata/comentarios y se ignoran al
construir el flame graph, pero se conservan al re-escribir si se pide.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, Iterator, List, Tuple


@dataclass
class CollapsedProfile:
    """Conjunto de stacks colapsados: stack (tupla de frames) -> nº de samples."""

    stacks: Dict[Tuple[str, ...], int] = field(default_factory=dict)
    comments: List[str] = field(default_factory=list)

    def add(self, frames: Iterable[str], samples: int = 1) -> None:
        key = tuple(frames)
        if not key:
            return
        self.stacks[key] = self.stacks.get(key, 0) + samples

    def total_samples(self) -> int:
        return sum(self.stacks.values())

    def merge(self, other: "CollapsedProfile") -> None:
        for key, samples in other.stacks.items():
            self.stacks[key] = self.stacks.get(key, 0) + samples

    # ---- IO -------------------------------------------------------------
    @classmethod
    def parse(cls, text: str) -> "CollapsedProfile":
        prof = cls()
        for raw in text.splitlines():
            line = raw.rstrip("\n")
            if not line.strip():
                continue
            if line.startswith("#"):
                prof.comments.append(line)
                continue
            # El nº de samples es lo último; el resto es el stack.
            try:
                stack_str, count_str = line.rsplit(" ", 1)
                count = int(count_str)
            except ValueError:
                # Línea malformada: la ignoramos en vez de explotar.
                continue
            frames = [f for f in stack_str.split(";") if f]
            prof.add(frames, count)
        return prof

    @classmethod
    def load(cls, path: str | Path) -> "CollapsedProfile":
        return cls.parse(Path(path).read_text(encoding="utf-8"))

    def to_text(self, include_comments: bool = True) -> str:
        lines: List[str] = []
        if include_comments:
            lines.extend(self.comments)
        # Orden estable y determinista: por samples desc, luego alfabético.
        for key, samples in sorted(
            self.stacks.items(), key=lambda kv: (-kv[1], kv[0])
        ):
            lines.append(f"{';'.join(key)} {samples}")
        return "\n".join(lines) + "\n"

    def dump(self, path: str | Path, include_comments: bool = True) -> Path:
        path = Path(path)
        path.write_text(self.to_text(include_comments), encoding="utf-8")
        return path

    # ---- Árbol para flame graph ----------------------------------------
    def to_tree(self, root_name: str = "root") -> dict:
        """Convierte los stacks colapsados en un árbol jerárquico
        {name, value, children} compatible con d3-flame-graph."""
        root = {"name": root_name, "value": 0, "children": []}
        index: Dict[Tuple[str, ...], dict] = {(): root}

        for frames, samples in self.stacks.items():
            node = root
            path: Tuple[str, ...] = ()
            for frame in frames:
                path = path + (frame,)
                child = index.get(path)
                if child is None:
                    child = {"name": frame, "value": 0, "children": []}
                    node["children"].append(child)
                    index[path] = child
                node = child
            node["value"] += samples

        _accumulate(root)
        return root


    # ---- Agregación por función -----------------------------------------
    def function_totals(self) -> Tuple[Dict[str, int], Dict[str, int]]:
        """Devuelve (self_samples, total_samples) por función.

        - self_samples  (exclusivo): samples donde la función es la hoja del stack.
        - total_samples (inclusivo): samples de stacks donde la función aparece,
          contada una sola vez por stack (no infla con recursión).
        """
        self_s: Dict[str, int] = {}
        total_s: Dict[str, int] = {}
        for frames, samples in self.stacks.items():
            leaf = frames[-1]
            self_s[leaf] = self_s.get(leaf, 0) + samples
            for fn in set(frames):
                total_s[fn] = total_s.get(fn, 0) + samples
        return self_s, total_s


def _accumulate(node: dict) -> int:
    """Propaga los valores de hijos hacia el padre (un frame incluye a sus hijos)."""
    total = node["value"]
    for child in node["children"]:
        total += _accumulate(child)
    node["value"] = total
    return total


def iter_collapsed(path: str | Path) -> Iterator[Tuple[Tuple[str, ...], int]]:
    """Itera (frames, samples) de un archivo sin cargarlo entero en memoria."""
    with open(path, "r", encoding="utf-8") as fh:
        for raw in fh:
            line = raw.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            try:
                stack_str, count_str = line.rsplit(" ", 1)
                count = int(count_str)
            except ValueError:
                continue
            frames = tuple(f for f in stack_str.split(";") if f)
            if frames:
                yield frames, count
