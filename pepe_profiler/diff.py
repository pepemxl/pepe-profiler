"""Comparación de dos perfiles (p.ej. hoy vs ayer).

Detecta aumento/disminución del uso de funciones y genera un *flame graph
diferencial* (rojo = más uso, azul = menos uso).

Toda la lógica es pura sobre `CollapsedProfile`, sin dependencias de la base de
datos, para que sea fácilmente testeable.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .collapsed import CollapsedProfile


@dataclass
class FunctionDelta:
    function: str
    before_samples: int
    after_samples: int
    before_pct: float      # % del total de samples en el perfil "before"
    after_pct: float       # % del total de samples en el perfil "after"
    delta_pct: float       # puntos porcentuales (after_pct - before_pct)

    @property
    def is_new(self) -> bool:
        return self.before_samples == 0 and self.after_samples > 0

    @property
    def is_gone(self) -> bool:
        return self.after_samples == 0 and self.before_samples > 0

    @property
    def ratio(self) -> Optional[float]:
        """after_pct / before_pct (None si antes era 0)."""
        if self.before_pct == 0:
            return None
        return self.after_pct / self.before_pct


@dataclass
class ProfileDiff:
    before_total: int
    after_total: int
    functions: List[FunctionDelta]  # ordenadas por delta_pct desc

    def regressions(self, limit: int = 15, min_pct: float = 0.1) -> List[FunctionDelta]:
        return [f for f in self.functions if f.delta_pct >= min_pct][:limit]

    def improvements(self, limit: int = 15, min_pct: float = 0.1) -> List[FunctionDelta]:
        out = [f for f in self.functions if f.delta_pct <= -min_pct]
        return list(reversed(out))[:limit]


def compare(
    before: CollapsedProfile,
    after: CollapsedProfile,
    inclusive: bool = True,
) -> ProfileDiff:
    """Compara dos perfiles a nivel de función.

    Normaliza por porcentaje del total de cada perfil, de modo que capturas con
    distinta duración o frecuencia siguen siendo comparables.
    """
    b_self, b_total = before.function_totals()
    a_self, a_total = after.function_totals()
    b_map = b_total if inclusive else b_self
    a_map = a_total if inclusive else a_self

    b_sum = before.total_samples() or 1
    a_sum = after.total_samples() or 1

    deltas: List[FunctionDelta] = []
    for fn in set(b_map) | set(a_map):
        bs = b_map.get(fn, 0)
        as_ = a_map.get(fn, 0)
        b_pct = bs / b_sum * 100.0
        a_pct = as_ / a_sum * 100.0
        deltas.append(
            FunctionDelta(
                function=fn,
                before_samples=bs,
                after_samples=as_,
                before_pct=b_pct,
                after_pct=a_pct,
                delta_pct=a_pct - b_pct,
            )
        )

    deltas.sort(key=lambda d: d.delta_pct, reverse=True)
    return ProfileDiff(before.total_samples(), after.total_samples(), deltas)


# ---- Reporte de texto ----------------------------------------------------
def format_report(diff: ProfileDiff, limit: int = 10) -> str:
    lines: List[str] = []
    lines.append(
        f"Comparación: before={diff.before_total} samples  "
        f"after={diff.after_total} samples"
    )
    lines.append("")
    lines.append(f"▲ Más uso (regresiones)  — top {limit}")
    lines.append(f"  {'Δpp':>7}  {'antes%':>7}  {'ahora%':>7}  función")
    for d in diff.regressions(limit):
        tag = "  [NUEVA]" if d.is_new else ""
        lines.append(
            f"  {d.delta_pct:>+7.2f}  {d.before_pct:>7.2f}  {d.after_pct:>7.2f}  "
            f"{d.function}{tag}"
        )
    lines.append("")
    lines.append(f"▼ Menos uso (mejoras)  — top {limit}")
    lines.append(f"  {'Δpp':>7}  {'antes%':>7}  {'ahora%':>7}  función")
    for d in diff.improvements(limit):
        tag = "  [ELIMINADA]" if d.is_gone else ""
        lines.append(
            f"  {d.delta_pct:>+7.2f}  {d.before_pct:>7.2f}  {d.after_pct:>7.2f}  "
            f"{d.function}{tag}"
        )
    return "\n".join(lines) + "\n"


# ---- Flame graph diferencial --------------------------------------------
def differential_tree(
    before: CollapsedProfile, after: CollapsedProfile, root_name: str = "all"
) -> dict:
    """Árbol con `value` y `delta` por nodo para d3-flame-graph diferencial.

    El perfil `before` se reescala al total de `after` para comparar formas y no
    tamaños absolutos. value = max(after, before_escalado) para que las funciones
    que desaparecen también tengan ancho visible; delta = after - before_escalado.
    """
    b_sum = before.total_samples()
    a_sum = after.total_samples()
    scale = (a_sum / b_sum) if b_sum else 1.0

    root = {"name": root_name, "value": 0, "delta": 0, "children": []}
    index: Dict[Tuple[str, ...], dict] = {(): root}

    all_stacks = set(before.stacks) | set(after.stacks)
    for frames in all_stacks:
        a = after.stacks.get(frames, 0)
        b = before.stacks.get(frames, 0) * scale
        value = int(round(max(a, b)))
        delta = int(round(a - b))
        node = root
        path: Tuple[str, ...] = ()
        for frame in frames:
            path = path + (frame,)
            child = index.get(path)
            if child is None:
                child = {"name": frame, "value": 0, "delta": 0, "children": []}
                node["children"].append(child)
                index[path] = child
            node = child
        node["value"] += value
        node["delta"] += delta

    _accumulate_diff(root)
    return root


def _accumulate_diff(node: dict) -> Tuple[int, int]:
    value, delta = node["value"], node["delta"]
    for child in node["children"]:
        cv, cd = _accumulate_diff(child)
        value += cv
        delta += cd
    node["value"], node["delta"] = value, delta
    return value, delta


_DIFF_HTML = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>{title}</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/d3-flame-graph@4.1.3/dist/d3-flamegraph.css">
<style>
  body {{ margin:0; font-family:-apple-system,Segoe UI,Roboto,sans-serif; }}
  header {{ padding:12px 16px; background:#1f2933; color:#fff; }}
  header h1 {{ font-size:16px; margin:0; }}
  header small {{ color:#9aa5b1; }}
  #controls {{ padding:8px 16px; border-bottom:1px solid #eee; }}
  .legend {{ font-size:12px; color:#52606d; margin-left:12px; }}
  .legend b {{ display:inline-block; width:10px; height:10px; margin:0 3px 0 12px; vertical-align:middle; }}
</style>
</head>
<body>
<header>
  <h1>{title}</h1>
  <small>{subtitle}</small>
</header>
<div id="controls">
  <input id="search" placeholder="Buscar función…" style="padding:4px 8px;width:260px">
  <button id="reset">Reset zoom</button>
  <span class="legend">
    <b style="background:#d62728"></b>más uso (regresión)
    <b style="background:#bbbbbb"></b>sin cambio
    <b style="background:#1f77b4"></b>menos uso (mejora)
  </span>
</div>
<div id="chart"></div>
<script src="https://cdn.jsdelivr.net/npm/d3@7"></script>
<script src="https://cdn.jsdelivr.net/npm/d3-flame-graph@4.1.3/dist/d3-flamegraph.min.js"></script>
<script>
const data = {data_json};
const maxAbs = {max_abs};

function diffColor(d) {{
  const delta = d.data.delta || 0;
  if (maxAbs === 0 || delta === 0) return '#bbbbbb';
  const t = Math.min(1, Math.abs(delta) / maxAbs);
  if (delta > 0) {{   // más uso -> rojo
    const g = Math.round(180 * (1 - t));
    return `rgb(214,${{40 + g}},${{40 + g}})`;
  }} else {{          // menos uso -> azul
    const r = Math.round(180 * (1 - t));
    return `rgb(${{31 + r}},${{119 - Math.round(40*t)}},180)`;
  }}
}}

const chart = flamegraph()
  .width(document.documentElement.clientWidth - 16)
  .cellHeight(18)
  .transitionDuration(250)
  .minFrameSize(1)
  .differential(true)
  .setColorMapper(diffColor);

d3.select("#chart").datum(data).call(chart);
document.getElementById('search').addEventListener('input', e => {{
  const t = e.target.value.trim(); t ? chart.search(t) : chart.clear();
}});
document.getElementById('reset').addEventListener('click', () => chart.resetZoom());
window.addEventListener('resize', () =>
  chart.width(document.documentElement.clientWidth - 16).update());
</script>
</body>
</html>
"""


def _max_abs_delta(node: dict) -> int:
    m = abs(node.get("delta", 0))
    for child in node["children"]:
        m = max(m, _max_abs_delta(child))
    return m


def render_differential_html(
    before: CollapsedProfile,
    after: CollapsedProfile,
    title: str = "Flame graph diferencial",
    subtitle: str = "",
) -> str:
    tree = differential_tree(before, after)
    if not subtitle:
        subtitle = (
            f"before={before.total_samples()} · after={after.total_samples()} samples "
            f"· rojo=más uso, azul=menos uso"
        )
    # max_abs sobre nodos hoja para escala de color estable
    max_abs = max(1, _leaf_max_abs(tree))
    return _DIFF_HTML.format(
        title=title,
        subtitle=subtitle,
        data_json=json.dumps(tree, separators=(",", ":")),
        max_abs=max_abs,
    )


def _leaf_max_abs(node: dict) -> int:
    if not node["children"]:
        return abs(node.get("delta", 0))
    return max(_leaf_max_abs(c) for c in node["children"])


def write_differential_html(
    before: CollapsedProfile,
    after: CollapsedProfile,
    output: str | Path,
    title: str = "Flame graph diferencial",
) -> Path:
    output = Path(output)
    output.write_text(render_differential_html(before, after, title=title), encoding="utf-8")
    return output
