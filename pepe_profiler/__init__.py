"""pepe-profiler: profiler multi-lenguaje estilo gProfiler.

Componentes principales:
    - SamplingProfiler  : sampler puro-Python in-process (sin deps)
    - StackMerger       : unifica stacks de varios lenguajes
    - CollapsedProfile  : formato común collapsed
    - UnifiedProfiler   : orquestador (backends + merge + flamegraph)
    - flamegraph        : generación de HTML interactivo
"""
from .collapsed import CollapsedProfile
from .diff import ProfileDiff, compare, write_differential_html
from .flamegraph import render_html, write_html
from .merger import StackMerger
from .orchestrator import UnifiedProfiler
from .sampler import SamplingProfiler

__version__ = "0.1.0"

__all__ = [
    "CollapsedProfile",
    "StackMerger",
    "SamplingProfiler",
    "UnifiedProfiler",
    "ProfileDiff",
    "compare",
    "render_html",
    "write_html",
    "write_differential_html",
    "__version__",
]
