"""Command line interface: ``soundforge presets|render|run|describe|serve``."""

from __future__ import annotations

import argparse
import json
import os
import sys

from .. import __version__, analyze, preset, list_presets, preset_names
from ..export import export as _export, read_wav


def _cmd_presets(args):
    rows = list_presets(args.query)
    if args.json:
        print(json.dumps([{"name": r[0], "description": r[1], "tags": r[2]} for r in rows], indent=2))
        return 0
    if not rows:
        print("no presets match %r" % args.query)
        return 1
    width = max(len(r[0]) for r in rows)
    for name, desc, tags in rows:
        print("%-*s  %s  [%s]" % (width, name, desc, " ".join(tags)))
    print("\n%d presets" % len(rows))
    return 0


def _cmd_render(args):
    if args.all:
        outdir = args.out or args.preset or "presets"
        names = preset_names()
        os.makedirs(outdir, exist_ok=True)
        for name in names:
            _export(preset(name, seed=args.seed, pitch=args.pitch, speed=args.speed),
                    os.path.join(outdir, name + ".wav"))
        print("rendered %d presets to %s/" % (len(names), outdir))
        return 0
    name = args.preset or "laser"
    path = args.out or (name.lower().replace(" ", "_") + ".wav")
    s = preset(name, seed=args.seed, pitch=args.pitch, speed=args.speed)
    _export(s, path)
    if args.json:
        _export(s, os.path.splitext(path)[0] + ".json")
    print(analyze.describe(s))
    problems = analyze.validate(s)
    print("validate:", problems or "[] (ok)")
    print("wrote", path)
    return 0 if not problems else 2


def _cmd_run(args):
    path = args.script
    with open(path, "r", encoding="utf-8") as fh:
        code = fh.read()
    globs = {"__name__": "__main__", "__file__": os.path.abspath(path)}
    exec(compile(code, path, "exec"), globs)
    return 0


def _cmd_describe(args):
    s = read_wav(args.path)
    print(analyze.describe(s))
    print("validate:", analyze.validate(s) or "[] (ok)")
    if args.spectrogram:
        print(analyze.ascii_spectrogram(s))
    return 0


def _cmd_serve(_args):
    from .mcp_server import serve

    return serve()


def build_parser():
    p = argparse.ArgumentParser(prog="soundforge",
                                description="SoundForge - the AI writes Python, SoundForge is the synthesizer.")
    p.add_argument("--version", action="version", version="soundforge " + __version__)
    sub = p.add_subparsers(dest="command")

    q = sub.add_parser("presets", help="list preset sound effects")
    q.add_argument("query", nargs="?", default=None, help="filter by name/description/tag")
    q.add_argument("--json", action="store_true", help="machine-readable output")
    q.set_defaults(fn=_cmd_presets)

    r = sub.add_parser("render", help="render a preset (or all of them) to WAV")
    r.add_argument("preset", nargs="?", default=None)
    r.add_argument("out", nargs="?", default=None, help="output .wav path")
    r.add_argument("--pitch", type=float, default=1.0, help="frequency multiplier")
    r.add_argument("--speed", type=float, default=1.0, help="playback speed multiplier")
    r.add_argument("--seed", type=int, default=None, help="seed for randomised presets")
    r.add_argument("--all", action="store_true", help="render every preset into OUT directory")
    r.add_argument("--json", action="store_true", help="also write a JSON manifest")
    r.set_defaults(fn=_cmd_render)

    x = sub.add_parser("run", help="run a Python script that uses soundforge")
    x.add_argument("script")
    x.set_defaults(fn=_cmd_run)

    d = sub.add_parser("describe", help="analyse a WAV file")
    d.add_argument("path")
    d.add_argument("--spectrogram", action="store_true")
    d.set_defaults(fn=_cmd_describe)

    s = sub.add_parser("serve", help="start the MCP server on stdio (for AI agents)")
    s.set_defaults(fn=_cmd_serve)
    return p


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "fn", None):
        parser.print_help()
        return 1
    try:
        return args.fn(args)
    except (ValueError, RuntimeError, OSError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
