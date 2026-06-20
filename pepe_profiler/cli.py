"""CLI de pepe-profiler."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from .collapsed import CollapsedProfile
from .flamegraph import write_html
from .merger import StackMerger
from .orchestrator import UnifiedProfiler


def _cmd_record(args: argparse.Namespace) -> int:
    langs: List[str] = args.lang
    prof = UnifiedProfiler(output_dir=args.output_dir)
    result = prof.profile_once(
        langs=langs,
        duration=args.duration,
        frequency=args.frequency,
        pid=args.pid,
        appid=args.appid,
    )
    for lang, err in result["errors"].items():
        print(f"[!] {lang}: {err}", file=sys.stderr)
    print(f"[+] collapsed : {result['collapsed']}")
    print(f"[+] flamegraph: {result['flamegraph']}")
    return 0 if not result["errors"] or len(result["errors"]) < len(langs) else 1


def _cmd_demo(args: argparse.Namespace) -> int:
    """Perfila una carga de trabajo de ejemplo con el sampler builtin."""
    from .demo_workload import run_workload
    from .sampler import SamplingProfiler

    print(f"[*] Perfilando carga de ejemplo {args.duration}s @ {args.frequency}Hz…")
    sampler = SamplingProfiler(hz=args.frequency)
    sampler.start()
    run_workload(duration=args.duration)
    profile = sampler.stop()

    merger = StackMerger()
    merger.add_profile(profile, lang="python", appid="demo")

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    col = merger.write(out_dir / "demo.col")
    html = write_html(merger.profile, out_dir / "demo.html", title="pepe-profiler demo")
    print(f"[+] {profile.total_samples()} samples, {len(profile.stacks)} stacks")
    print(f"[+] collapsed : {col}")
    print(f"[+] flamegraph: {html}")

    if getattr(args, "store", False):
        from .storage import Storage

        store = Storage.from_env()
        store.init_schema()
        pid = store.save(
            merger.profile, service=args.service or "demo", lang="python",
            duration_s=args.duration, frequency_hz=args.frequency,
        )
        store.close()
        print(f"[+] guardado en MySQL: profile id={pid}")
    return 0


def _cmd_flamegraph(args: argparse.Namespace) -> int:
    profile = CollapsedProfile.load(args.input)
    out = write_html(profile, args.output, title=args.title)
    print(f"[+] flamegraph: {out}")
    return 0


def _cmd_merge(args: argparse.Namespace) -> int:
    merger = StackMerger()
    for spec in args.inputs:
        if "=" in spec:
            lang, path = spec.split("=", 1)
        else:
            lang, path = "native", spec
        merger.add_collapsed_file(path, lang=lang)
    out = merger.write(args.output)
    print(f"[+] merged: {out} ({merger.profile.total_samples()} samples)")
    return 0


def _parse_date(s: str):
    import datetime as dt

    if s in ("today", "hoy"):
        return dt.date.today()
    if s in ("yesterday", "ayer"):
        return dt.date.today() - dt.timedelta(days=1)
    return dt.date.fromisoformat(s)


def _cmd_store(args: argparse.Namespace) -> int:
    from .storage import Storage

    profile = CollapsedProfile.load(args.input)
    store = Storage.from_env()
    store.init_schema()
    pid = store.save(
        profile,
        service=args.service,
        lang=args.lang,
        duration_s=args.duration,
        frequency_hz=args.frequency,
        label=args.label,
    )
    store.close()
    print(f"[+] guardado profile id={pid} service={args.service} "
          f"({profile.total_samples()} samples)")
    return 0


def _cmd_list(args: argparse.Namespace) -> int:
    from .storage import Storage

    store = Storage.from_env()
    store.init_schema()
    rows = store.list_profiles(service=args.service, limit=args.limit)
    store.close()
    print(f"{'id':>5}  {'fecha/hora':<19}  {'service':<20}  {'lang':<8}  samples  label")
    for r in rows:
        print(f"{r.id:>5}  {r.captured_at:%Y-%m-%d %H:%M:%S}  {r.service:<20}  "
              f"{r.lang:<8}  {r.total_samples:>7}  {r.label or ''}")
    return 0


def _cmd_compare(args: argparse.Namespace) -> int:
    from . import diff as diffmod

    # Modo archivos (sin DB) o modo DB (por ids o por fechas/servicio).
    if args.before_file and args.after_file:
        before = CollapsedProfile.load(args.before_file)
        after = CollapsedProfile.load(args.after_file)
    else:
        from .storage import Storage

        store = Storage.from_env()
        store.init_schema()
        if args.before_id and args.after_id:
            before = store.load(args.before_id)
            after = store.load(args.after_id)
        elif args.service and args.before and args.after:
            bid = store.latest_id_for_date(args.service, _parse_date(args.before))
            aid = store.latest_id_for_date(args.service, _parse_date(args.after))
            if bid is None or aid is None:
                print("[!] no hay capturas para esas fechas/servicio", file=sys.stderr)
                store.close()
                return 1
            before, after = store.load(bid), store.load(aid)
        else:
            print("[!] especifica --before-file/--after-file, --before-id/--after-id, "
                  "o --service con --before/--after", file=sys.stderr)
            store.close()
            return 2
        store.close()

    result = diffmod.compare(before, after, inclusive=not args.exclusive)
    print(diffmod.format_report(result, limit=args.top))
    if args.output:
        out = diffmod.write_differential_html(before, after, args.output)
        print(f"[+] flame graph diferencial: {out}")
    return 0


def _cmd_trend(args: argparse.Namespace) -> int:
    from .storage import Storage

    store = Storage.from_env()
    store.init_schema()
    rows = store.function_trend(args.service, args.function, limit=args.limit)
    store.close()
    print(f"Tendencia de '{args.function}' en {args.service}:")
    print(f"  {'fecha':<12}  {'samples':>8}  {'%total':>7}")
    for date, samples, pct in rows:
        print(f"  {str(date):<12}  {samples:>8}  {pct:>6.2f}%")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="pepe-profiler",
        description="Profiler multi-lenguaje estilo gProfiler (PHP/Python/C++…).",
    )
    sub = p.add_subparsers(dest="command", required=True)

    rec = sub.add_parser("record", help="perfila y genera flame graph")
    rec.add_argument(
        "-l", "--lang", action="append", required=True,
        choices=["python", "php", "native"],
        help="lenguaje a perfilar (repetible)",
    )
    rec.add_argument("-d", "--duration", type=int, default=10)
    rec.add_argument("-F", "--frequency", type=int, default=99)
    rec.add_argument("-p", "--pid", type=int, default=None)
    rec.add_argument("--appid", default=None, help="etiqueta de servicio")
    rec.add_argument("-o", "--output-dir", default="./profiles")
    rec.set_defaults(func=_cmd_record)

    demo = sub.add_parser("demo", help="perfila una carga de ejemplo (sin deps externas)")
    demo.add_argument("-d", "--duration", type=int, default=5)
    demo.add_argument("-F", "--frequency", type=int, default=200)
    demo.add_argument("-o", "--output-dir", default="./profiles")
    demo.add_argument("--store", action="store_true", help="persistir en MySQL")
    demo.add_argument("-s", "--service", default="demo")
    demo.set_defaults(func=_cmd_demo)

    fg = sub.add_parser("flamegraph", help="genera HTML desde un .col")
    fg.add_argument("input")
    fg.add_argument("-o", "--output", default="flamegraph.html")
    fg.add_argument("--title", default="pepe-profiler flame graph")
    fg.set_defaults(func=_cmd_flamegraph)

    mg = sub.add_parser("merge", help="fusiona varios .col (lang=ruta)")
    mg.add_argument("inputs", nargs="+", help="p.ej. python=a.col php=b.col native=c.col")
    mg.add_argument("-o", "--output", default="merged.col")
    mg.set_defaults(func=_cmd_merge)

    st = sub.add_parser("store", help="guarda un .col en MySQL")
    st.add_argument("input")
    st.add_argument("-s", "--service", required=True)
    st.add_argument("-l", "--lang", default="mixed")
    st.add_argument("-d", "--duration", type=int, default=None)
    st.add_argument("-F", "--frequency", type=int, default=None)
    st.add_argument("--label", default=None)
    st.set_defaults(func=_cmd_store)

    ls = sub.add_parser("list", help="lista capturas guardadas en MySQL")
    ls.add_argument("-s", "--service", default=None)
    ls.add_argument("-n", "--limit", type=int, default=50)
    ls.set_defaults(func=_cmd_list)

    cmp = sub.add_parser(
        "compare", help="compara dos capturas (regresiones/mejoras + flame graph diff)"
    )
    cmp.add_argument("--before-file", default=None, help="modo archivos: .col 'antes'")
    cmp.add_argument("--after-file", default=None, help="modo archivos: .col 'ahora'")
    cmp.add_argument("--before-id", type=int, default=None, help="modo DB: id 'antes'")
    cmp.add_argument("--after-id", type=int, default=None, help="modo DB: id 'ahora'")
    cmp.add_argument("-s", "--service", default=None, help="modo DB por fecha")
    cmp.add_argument("--before", default=None, help="fecha 'antes' (YYYY-MM-DD|ayer)")
    cmp.add_argument("--after", default=None, help="fecha 'ahora' (YYYY-MM-DD|hoy)")
    cmp.add_argument("--exclusive", action="store_true",
                     help="comparar samples self (hoja) en vez de inclusivos")
    cmp.add_argument("--top", type=int, default=10)
    cmp.add_argument("-o", "--output", default=None, help="salida HTML flame graph diff")
    cmp.set_defaults(func=_cmd_compare)

    tr = sub.add_parser("trend", help="histórico de una función entre capturas")
    tr.add_argument("-s", "--service", required=True)
    tr.add_argument("-f", "--function", required=True)
    tr.add_argument("-n", "--limit", type=int, default=30)
    tr.set_defaults(func=_cmd_trend)

    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
