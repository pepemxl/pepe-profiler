"""Tests del núcleo (no requieren herramientas externas)."""
import json

from pepe_profiler.collapsed import CollapsedProfile
from pepe_profiler.merger import StackMerger
from pepe_profiler.flamegraph import render_html
from pepe_profiler.sampler import SamplingProfiler


def test_collapsed_roundtrip():
    text = "a;b;c 3\na;b;d 1\n# comentario\n"
    prof = CollapsedProfile.parse(text)
    assert prof.stacks[("a", "b", "c")] == 3
    assert prof.stacks[("a", "b", "d")] == 1
    assert prof.total_samples() == 4
    # re-parse del output debe ser estable
    prof2 = CollapsedProfile.parse(prof.to_text())
    assert prof2.stacks == prof.stacks


def test_collapsed_malformed_ignored():
    prof = CollapsedProfile.parse("sin_count\na;b notanumber\nx;y 2\n")
    assert prof.stacks == {("x", "y"): 2}


def test_tree_accumulation():
    prof = CollapsedProfile.parse("a;b 2\na;c 3\n")
    tree = prof.to_tree(root_name="root")
    assert tree["value"] == 5  # raíz = suma de todo
    a = next(c for c in tree["children"] if c["name"] == "a")
    assert a["value"] == 5
    names = {c["name"]: c["value"] for c in a["children"]}
    assert names == {"b": 2, "c": 3}


def test_merger_suffixes_and_appid():
    m = StackMerger()
    m.add_stack(["main", "handler"], 5, lang="python", appid="api")
    key = ("appid: api", "main_[p]", "handler_[p]")
    assert m.profile.stacks[key] == 5


def test_merger_combines_languages():
    m = StackMerger()
    m.add_stack(["f"], 1, lang="python")
    m.add_stack(["g"], 2, lang="php")
    m.add_stack(["h"], 4, lang="native")
    assert m.profile.stacks[("f_[p]",)] == 1
    assert m.profile.stacks[("g_[php]",)] == 2
    assert m.profile.stacks[("h",)] == 4


def test_flamegraph_html_embeds_valid_json():
    prof = CollapsedProfile.parse("a;b 2\n")
    html = render_html(prof, title="t")
    assert "<title>t</title>" in html
    start = html.index("const data = ") + len("const data = ")
    end = html.index(";\n", start)
    data = json.loads(html[start:end])
    assert data["name"] == "all"
    assert data["value"] == 2


def test_sampler_runs_and_collects():
    import math

    def busy():
        x = 0.0
        for i in range(200_000):
            x += math.sqrt(i)
        return x

    p = SamplingProfiler(hz=200)
    p.start()
    for _ in range(5):
        busy()
    prof = p.stop()
    assert prof.total_samples() > 0
    # algún frame de 'busy' debería aparecer
    assert any("busy" in f for stack in prof.stacks for f in stack)
