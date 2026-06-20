# pepe-profiler

Profiler **multi-lenguaje estilo gProfiler** (PHP / Python / C++ / Go / Rust)
con **flame graphs** interactivos. Cada lenguaje se perfila con la herramienta
adecuada, todos los stacks se unifican en el formato *collapsed* común y se
renderizan en un único flame graph coloreado por lenguaje.

```
 backends (py-spy / phpspy / perf / sampler builtin)
        │  produce stacks por lenguaje
        ▼
   StackMerger  ──►  formato collapsed  ──►  flame graph HTML (d3-flame-graph)
   (sufijos _[p], _[php], _[k], appid)
```

## Por qué corre hoy mismo

A diferencia de gProfiler, **no necesitas instalar nada** para probarlo: incluye
un *sampling profiler* puro-Python in-process (`SamplingProfiler`). Los backends
externos (`py-spy`, `phpspy`, `perf`) se usan automáticamente **si están en el
PATH**; si no, el backend lo dice con un mensaje claro.

## Instalación

```bash
pip install -e .          # instala el paquete y el comando `pepe-profiler`
pip install -e '.[dev]'   # + pytest
```

> Si tu pip es antiguo (build isolation con setuptools < 61) verás `Successfully
> built UNKNOWN`. En ese caso instala sin aislamiento, usando el setuptools del
> entorno: `pip install -e . --user --no-build-isolation`.
>
> En cualquier caso **no hace falta instalar** para usarlo: `python -m pepe_profiler …`.

## Uso rápido

```bash
# Demo end-to-end sin dependencias: perfila una carga sintética y genera HTML
python -m pepe_profiler demo -d 5 -F 200 -o ./profiles
# abre ./profiles/demo.html en el navegador

# Perfilar un proceso Python por PID (requiere py-spy)
python -m pepe_profiler record -l python --pid 12345 -d 30 -F 99

# Perfilar PHP por nombre de proceso (requiere phpspy) + nativo system-wide
python -m pepe_profiler record -l php -l native -d 30 --appid mi-api

# Generar flame graph desde un .col existente
python -m pepe_profiler flamegraph profile.col -o flame.html

# Fusionar varios .col de distintos lenguajes
python -m pepe_profiler merge python=py.col php=php.col native=cpp.col -o all.col
```

## Como librería

```python
from pepe_profiler import SamplingProfiler, StackMerger, write_html

with SamplingProfiler(hz=200) as p:
    mi_funcion_pesada()
profile = p.result()

merger = StackMerger()
merger.add_profile(profile, lang="python", appid="batch")
write_html(merger.profile, "flame.html")
```

## Backends y dependencias por lenguaje

| Lenguaje   | Herramienta        | Instalación                                  |
|------------|--------------------|----------------------------------------------|
| Python     | py-spy (o builtin) | `pip install py-spy`                         |
| PHP        | phpspy             | https://github.com/adsr/phpspy               |
| C/C++/Go   | linux `perf`       | `apt install linux-tools-common linux-tools-$(uname -r)` |

Para `perf` system-wide necesitas permisos de kernel:

```bash
sudo sysctl kernel.perf_event_paranoid=-1
sudo sysctl kernel.kptr_restrict=0
```

## Formato collapsed

Una línea por stack único, frames de raíz a hoja separados por `;`, seguido del
nº de samples. Sufijos por lenguaje para coloreado:

```
appid: api;main_[p];handler_[p];db_query_[p] 123
malloc;memcpy 45
sys_write_[k] 7
```

Es el formato de Brendan Gregg, así que también es compatible con
`flamegraph.pl` y otros visores.

## Arquitectura

| Módulo                         | Responsabilidad                                  |
|--------------------------------|--------------------------------------------------|
| `collapsed.py`                 | parse/serialize collapsed + árbol para flamegraph|
| `sampler.py`                   | sampling profiler puro-Python in-process         |
| `backends/`                    | py-spy / phpspy / perf, interfaz común           |
| `merger.py`                    | unifica stacks multi-lenguaje (sufijos, appid)   |
| `flamegraph.py`                | HTML autocontenido con d3-flame-graph            |
| `orchestrator.py`              | ejecuta backends, fusiona y genera salida        |
| `cli.py`                       | comandos `record` / `demo` / `flamegraph` / `merge` |

## Tests

```bash
python -m pytest tests/ -q
```

## Roadmap

- [ ] Backend eBPF (PyPerf / async-profiler) para menor overhead
- [ ] Modo `--continuous` con subida a un backend de almacenamiento
- [ ] Backends Java (async-profiler) y Node.js
- [ ] Diff de flame graphs entre dos capturas
