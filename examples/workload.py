"""Ejemplo: la carga sintética del `demo` vive empaquetada en
`pepe_profiler.demo_workload`. Aquí solo la reexportamos para los ejemplos.
"""
from pepe_profiler.demo_workload import (  # noqa: F401
    _hot_loop,
    _light_work,
    _string_churn,
    run_workload,
)

if __name__ == "__main__":
    run_workload(3.0)
