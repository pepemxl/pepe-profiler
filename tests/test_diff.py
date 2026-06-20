"""Tests de comparación entre perfiles (sin DB)."""
import json

from pepe_profiler.collapsed import CollapsedProfile
from pepe_profiler.diff import (
    compare,
    differential_tree,
    render_differential_html,
)


def test_function_totals_inclusive_and_self():
    prof = CollapsedProfile.parse("a;b;c 3\na;b 2\n")
    self_s, total_s = prof.function_totals()
    # 'a' aparece en ambos stacks (inclusivo = 5), nunca es hoja (self = 0)
    assert total_s["a"] == 5
    assert self_s.get("a", 0) == 0
    # 'c' es hoja en el primer stack
    assert self_s["c"] == 3
    assert total_s["c"] == 3
    # 'b' inclusivo = 5, self = 2 (hoja en el segundo stack)
    assert total_s["b"] == 5
    assert self_s["b"] == 2


def test_compare_detects_increase_decrease():
    before = CollapsedProfile.parse("main;slow 20\nmain;fast 80\n")  # total 100
    after = CollapsedProfile.parse("main;slow 60\nmain;fast 40\n")   # total 100
    diff = compare(before, after)
    by_fn = {d.function: d for d in diff.functions}
    # 'slow' subió de 20% a 60% -> +40pp
    assert round(by_fn["slow"].delta_pct, 1) == 40.0
    # 'fast' bajó de 80% a 40% -> -40pp
    assert round(by_fn["fast"].delta_pct, 1) == -40.0
    # regresiones encabezadas por 'slow', mejoras por 'fast'
    assert diff.regressions(5)[0].function == "slow"
    assert diff.improvements(5)[0].function == "fast"


def test_compare_normalizes_different_totals():
    # mismo reparto relativo pero distinto nº de samples -> delta ~0
    before = CollapsedProfile.parse("a;b 50\na;c 50\n")    # total 100
    after = CollapsedProfile.parse("a;b 500\na;c 500\n")   # total 1000
    diff = compare(before, after)
    for d in diff.functions:
        assert abs(d.delta_pct) < 1e-6


def test_compare_new_and_gone():
    before = CollapsedProfile.parse("main;old 100\n")
    after = CollapsedProfile.parse("main;new 100\n")
    diff = compare(before, after)
    by_fn = {d.function: d for d in diff.functions}
    assert by_fn["new"].is_new
    assert by_fn["old"].is_gone


def test_differential_tree_has_value_and_delta():
    before = CollapsedProfile.parse("main;slow 20\nmain;fast 80\n")
    after = CollapsedProfile.parse("main;slow 60\nmain;fast 40\n")
    tree = differential_tree(before, after)
    assert tree["name"] == "all"
    main = next(c for c in tree["children"] if c["name"] == "main")
    kids = {c["name"]: c for c in main["children"]}
    assert kids["slow"]["delta"] > 0   # creció -> rojo
    assert kids["fast"]["delta"] < 0   # decreció -> azul


def test_differential_html_embeds_valid_json():
    before = CollapsedProfile.parse("a;b 1\n")
    after = CollapsedProfile.parse("a;b 3\n")
    html = render_differential_html(before, after, title="diff")
    assert ".differential(true)" in html
    start = html.index("const data = ") + len("const data = ")
    end = html.index(";\n", start)
    data = json.loads(html[start:end])
    assert "delta" in data
