"""MCP (Model Context Protocol) server exposing SoundForge to any AI agent.

Run with:  ``soundforge serve``  (or ``python -m soundforge.tools.mcp_server``)

Implements the stdio transport of the MCP spec (JSON-RPC 2.0, newline-delimited messages):
``initialize``, ``tools/list``, ``tools/call``, ``ping``. Tools:

- ``list_presets``      - find a ready-made sound effect by name, description or tag
- ``make_sound``        - render a preset with pitch/speed/seed variations to out/<name>.wav
- ``run_python``        - run full SoundForge Python in a sandboxed subprocess (the real power)
- ``inspect_sound``     - describe + validate + text spectrogram of a WAV file
- ``read_docs``         - let the agent load llms.txt / AI_SDK_SPEC.md / the API contract itself
- ``list_examples``     - runnable example scripts the agent can copy

Nothing is written to stdout except protocol messages; logs go to stderr.
"""

from __future__ import annotations

import base64
import json
import os
import sys
import traceback

from .. import __version__, analyze, preset, list_presets, preset_names
from ..export import read_wav

PROTOCOL_VERSION = "2024-11-05"
SERVER_INFO = {"name": "soundforge", "version": __version__}

TOOLS = [
    {
        "name": "list_presets",
        "description": "List SoundForge preset sound effects (name, description, tags). Optionally "
                       "filter with a query string. Call this first to find a starting point.",
        "inputSchema": {"type": "object", "properties": {
            "query": {"type": "string", "description": "filter by name/description/tag, e.g. 'explosion'"}}},
    },
    {
        "name": "make_sound",
        "description": "Render a preset sound effect to out/<name>.wav and return its stats and "
                       "validation. Use pitch/speed/seed for variations. For anything more custom "
                       "use run_python.",
        "inputSchema": {"type": "object", "required": ["preset"], "properties": {
            "preset": {"type": "string", "description": "preset name from list_presets"},
            "filename": {"type": "string", "description": "output file name (default <preset>.wav), written under out/"},
            "pitch": {"type": "number", "description": "frequency multiplier (1.2 = about +3 semitones)"},
            "speed": {"type": "number", "description": "playback speed multiplier (also shifts pitch)"},
            "seed": {"type": "integer", "description": "seed for randomised presets - change for variations"},
            "format": {"type": "string", "description": "wav (default), mp3, ogg, flac (need ffmpeg)"},
            "include_audio": {"type": "boolean", "description": "return the audio as base64 (default false)"}}},
    },
    {
        "name": "run_python",
        "description": "Run a Python script that uses the soundforge library in a fresh sandboxed "
                       "subprocess. Write every output file to out/. Returns stdout (print "
                       "b.describe(), b.validate()) and the list of produced files.",
        "inputSchema": {"type": "object", "required": ["code"], "properties": {
            "code": {"type": "string", "description": "Python source using `import soundforge as sf`"},
            "timeout": {"type": "number", "description": "seconds (default 60, max 300)"},
            "include_audio": {"type": "boolean", "description": "include data URIs of produced audio (default false)"}}},
    },
    {
        "name": "inspect_sound",
        "description": "Analyse a WAV file: description, validation problems and a text spectrogram "
                       "so you can verify a sound without ears.",
        "inputSchema": {"type": "object", "required": ["path"], "properties": {
            "path": {"type": "string", "description": "path to a .wav file"},
            "spectrogram": {"type": "boolean", "description": "include text spectrogram (default true)"}}},
    },
    {
        "name": "read_docs",
        "description": "Load SoundForge documentation into your context: 'llms.txt' (module map and "
                       "golden rules), 'spec' (full API reference), 'presets' (descriptions) or "
                       "'example:<name>' (a runnable example script).",
        "inputSchema": {"type": "object", "properties": {
            "section": {"type": "string", "description": "llms.txt | spec | presets | example:<name>",
                        "default": "llms.txt"}}},
    },
    {
        "name": "list_examples",
        "description": "List the runnable example scripts in the installed package.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _docs_dir():
    root = os.environ.get("SOUNDFORGE_DOCS")
    if root and os.path.isdir(root):
        return root
    return None


def _read_doc(name):
    root = _docs_dir()
    if not root:
        return "Docs folder not found. Set SOUNDFORGE_DOCS to the repository root (or pip install from git " \
               "and read https://github.com/Nikoiscolikockop/soundforge/blob/main/%s)." % name
    path = os.path.join(root, name)
    if not os.path.isfile(path):
        raise ValueError("no document %r in %s" % (name, root))
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def _examples_dir():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cand = os.path.join(os.path.dirname(here), "examples")
    return cand if os.path.isdir(cand) else None


def _ok(data, include_audio=None):
    content = [{"type": "text", "text": json.dumps(data, indent=2)}]
    if include_audio:
        content.append({"type": "audio", "data": include_audio, "mimeType": "audio/wav"})
    return {"content": content}


def _err(message):
    return {"content": [{"type": "text", "text": "ERROR: %s" % message}], "isError": True}


def _tool_list_presets(args):
    rows = list_presets(args.get("query"))
    return _ok({"count": len(rows), "presets": [{"name": n, "description": d, "tags": t} for n, d, t in rows]})


def _project_out():
    """Where MCP-produced files land: $SOUNDFORGE_OUT, else ./out of the directory the server runs in."""
    return os.environ.get("SOUNDFORGE_OUT") or os.path.join(os.getcwd(), "out")


def _tool_make_sound(args):
    from .sandbox import SoundForgeSandbox

    name = str(args["preset"])
    fmt = str(args.get("format", "wav")).lower().lstrip(".")
    filename = args.get("filename") or ("%s.%s" % (name.lower().replace(" ", "_"), fmt))
    target = os.path.join("out", filename)
    code = (
        "import soundforge as sf\n"
        "s = sf.preset(%r, seed=%r, pitch=%r, speed=%r)\n"
        "print(sf.analyze.describe(s))\n"
        "print('validate:', sf.analyze.validate(s))\n"
        "sf.export(s, %r)\n" % (name, args.get("seed"), args.get("pitch", 1.0), args.get("speed", 1.0), target))
    result = SoundForgeSandbox(timeout=120, outdir=_project_out()).run(code)
    if not result["ok"]:
        return _err(result["error"])
    wav_path = os.path.join(_project_out(), filename)
    payload = {"preset": name, "stdout": result["stdout"], "path": wav_path,
               "files": result.get("copied", [])}
    if args.get("include_audio") and fmt == "wav" and os.path.isfile(wav_path):
        with open(wav_path, "rb") as fh:
            payload["audio_base64"] = base64.b64encode(fh.read()).decode("ascii")
    return _ok(payload)


def _tool_run_python(args):
    from .sandbox import SoundForgeSandbox

    timeout = max(1.0, min(float(args.get("timeout", 60)), 300.0))
    code = "import os\nos.makedirs('out', exist_ok=True)\n" + str(args["code"])
    result = SoundForgeSandbox(timeout=timeout, outdir=_project_out()).run(code)
    payload = {"ok": result["ok"], "stdout": result["stdout"], "error": result["error"],
               "files": result.get("copied", []) or result["files"]}
    if args.get("include_audio"):
        payload["audio_data_uris"] = result["audio"]
    return _ok(payload)


def _tool_inspect(args):
    path = str(args["path"])
    s = read_wav(path)
    data = {"path": path, "description": analyze.describe(s), "validate": analyze.validate(s),
            "stats": analyze.stats(s)}
    if args.get("spectrogram", True):
        data["spectrogram"] = analyze.ascii_spectrogram(s)
    return _ok(data)


def _tool_read_docs(args):
    section = str(args.get("section", "llms.txt")).strip()
    if section == "llms.txt":
        text = _read_doc("llms.txt")
    elif section == "spec":
        text = _read_doc("AI_SDK_SPEC.md")
    elif section == "presets":
        rows = list_presets()
        text = "\n".join("%-16s %s  [%s]" % (n, d, " ".join(t)) for n, d, t in rows)
    elif section.startswith("example:"):
        name = section[len("example:"):]
        ex = _examples_dir()
        if not ex:
            return _err("examples folder not found")
        path = os.path.join(ex, name if name.endswith(".py") else name + ".py")
        if not os.path.isfile(path):
            return _err("unknown example %r - call list_examples" % name)
        with open(path, "r", encoding="utf-8") as fh:
            text = fh.read()
    else:
        return _err("section must be llms.txt, spec, presets or example:<name>")
    return _ok({"section": section, "text": text})


def _tool_list_examples(_args):
    ex = _examples_dir()
    if not ex:
        return _err("examples folder not found")
    return _ok({"examples": sorted(f for f in os.listdir(ex) if f.endswith(".py"))})


HANDLERS = {
    "list_presets": _tool_list_presets,
    "make_sound": _tool_make_sound,
    "run_python": _tool_run_python,
    "inspect_sound": _tool_inspect,
    "read_docs": _tool_read_docs,
    "list_examples": _tool_list_examples,
}


def handle(request):
    """Handle one JSON-RPC request dict; returns a response dict or None (for notifications)."""
    method = request.get("method")
    rid = request.get("id")
    if method == "initialize":
        result = {"protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}}, "serverInfo": SERVER_INFO}
    elif method == "ping":
        result = {}
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        name = request.get("params", {}).get("name")
        if name not in HANDLERS:
            return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "unknown tool %r" % name}}
        try:
            return {"jsonrpc": "2.0", "id": rid, "result": HANDLERS[name](request["params"].get("arguments") or {})}
        except Exception as exc:  # report tool errors to the agent instead of killing the server
            traceback.print_exc(file=sys.stderr)
            return {"jsonrpc": "2.0", "id": rid, "result": _err("%s: %s" % (type(exc).__name__, exc))}
    elif method and method.startswith("notifications/"):
        return None
    elif rid is None:
        return None
    else:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "method not found: %r" % method}}
    if rid is None:
        return None
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def _iter_messages(stream):
    """Yield JSON-RPC messages; supports newline-delimited and Content-Length framed input."""
    buf = b""
    while True:
        line = stream.readline()
        if not line:
            return
        if line.strip() in (b"", b"\r", b"\n"):
            continue
        if line.startswith(b"Content-Length:"):
            try:
                length = int(line.split(b":", 1)[1].strip())
            except ValueError:
                continue
            while True:
                blank = stream.readline()
                if not blank or blank.strip() == b"":
                    break
            buf = stream.read(length)
            line = buf
        try:
            yield json.loads(line.decode("utf-8"))
        except ValueError:
            print("soundforge-mcp: ignoring non-JSON line", file=sys.stderr)


def serve():
    """Run the MCP server on stdin/stdout until stdin closes. Returns 0."""
    for req in _iter_messages(sys.stdin.buffer):
        try:
            response = handle(req)
        except Exception:
            traceback.print_exc(file=sys.stderr)
            response = {"jsonrpc": "2.0", "id": req.get("id"),
                        "error": {"code": -32603, "message": "internal error"}}
        if response is not None:
            sys.stdout.write(json.dumps(response) + "\n")
            sys.stdout.flush()
    return 0


if __name__ == "__main__":
    serve()
