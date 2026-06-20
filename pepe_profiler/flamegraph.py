"""Genera un flame graph HTML interactivo a partir de un CollapsedProfile.

Usa d3-flame-graph (CDN) y embebe los datos como JSON, así el HTML es un
único archivo que se abre directamente en el navegador. Colorea por lenguaje
según los sufijos `_[p]`, `_[php]`, `_[k]`.
"""
from __future__ import annotations

import json
from pathlib import Path

from .collapsed import CollapsedProfile

_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="utf-8">
<title>{title}</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/d3-flame-graph@4.1.3/dist/d3-flamegraph.css">
<style>
  body {{ margin: 0; font-family: -apple-system, Segoe UI, Roboto, sans-serif; background:#fff; }}
  header {{ padding: 12px 16px; background:#1f2933; color:#fff; }}
  header h1 {{ font-size: 16px; margin: 0; }}
  header small {{ color:#9aa5b1; }}
  #controls {{ padding: 8px 16px; border-bottom:1px solid #eee; }}
  #search {{ padding:4px 8px; width:260px; }}
  #chart {{ padding: 8px 0; }}
  .legend {{ font-size:12px; color:#52606d; margin-left:12px; }}
  .legend span {{ display:inline-block; width:10px; height:10px; margin:0 3px 0 10px; vertical-align:middle; }}
</style>
</head>
<body>
<header>
  <h1>{title}</h1>
  <small>{subtitle}</small>
</header>
<div id="controls">
  <input id="search" placeholder="Buscar función (resalta coincidencias)…">
  <button id="reset">Reset zoom</button>
  <span class="legend">
    <span style="background:#7cb5ec"></span>Python
    <span style="background:#b388ff"></span>PHP
    <span style="background:#ff9896"></span>kernel
    <span style="background:#90ed7d"></span>nativo
  </span>
</div>
<div id="chart"></div>
<script src="https://cdn.jsdelivr.net/npm/d3@7"></script>
<script src="https://cdn.jsdelivr.net/npm/d3-flame-graph@4.1.3/dist/d3-flamegraph.min.js"></script>
<script>
const data = {data_json};

function colorByLang(name) {{
  if (name.endsWith('_[p]')) return '#7cb5ec';
  if (name.endsWith('_[php]')) return '#b388ff';
  if (name.endsWith('_[k]')) return '#ff9896';
  return '#90ed7d';
}}

const chart = flamegraph()
  .width(document.documentElement.clientWidth - 16)
  .cellHeight(18)
  .transitionDuration(250)
  .minFrameSize(1)
  .setColorMapper((d) => colorByLang(d.data.name));

d3.select("#chart").datum(data).call(chart);

document.getElementById('search').addEventListener('input', (e) => {{
  const term = e.target.value.trim();
  if (term) chart.search(term); else chart.clear();
}});
document.getElementById('reset').addEventListener('click', () => chart.resetZoom());
window.addEventListener('resize', () => chart.width(document.documentElement.clientWidth - 16).update());
</script>
</body>
</html>
"""


def render_html(
    profile: CollapsedProfile,
    title: str = "pepe-profiler flame graph",
    subtitle: str = "",
) -> str:
    tree = profile.to_tree(root_name="all")
    if not subtitle:
        subtitle = f"{profile.total_samples()} samples · {len(profile.stacks)} stacks únicos"
    return _HTML_TEMPLATE.format(
        title=title,
        subtitle=subtitle,
        data_json=json.dumps(tree, separators=(",", ":")),
    )


def write_html(
    profile: CollapsedProfile,
    output: str | Path,
    title: str = "pepe-profiler flame graph",
) -> Path:
    output = Path(output)
    output.write_text(render_html(profile, title=title), encoding="utf-8")
    return output
