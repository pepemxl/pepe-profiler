"""Carga de trabajo sintética para el comando `demo`, empaquetada dentro de
pepe_profiler para que funcione también vía el console-script instalado.

Perfil de CPU desigual a propósito: `_hot_loop` debe dominar el flame graph.
"""
from __future__ import annotations

import math
import time


def _hot_loop(n: int) -> float:
    total = 0.0
    for i in range(n):
        total += math.sqrt(i) * math.sin(i)
    return total


def _string_churn(n: int) -> int:
    acc = ""
    for i in range(n):
        acc += str(i % 97)
        if len(acc) > 1000:
            acc = acc[500:]
    return len(acc)


def _light_work(n: int) -> int:
    return sum(i * i for i in range(n))


def run_workload(duration: float = 5.0) -> None:
    end = time.perf_counter() + duration
    while time.perf_counter() < end:
        _hot_loop(60_000)      # caliente
        _string_churn(8_000)   # tibio
        _light_work(5_000)     # frío
