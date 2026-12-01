"""Tests for the AI plugin layer: CLI, MCP server and sandbox."""

import json
import os
import subprocess
import sys

import pytest

from soundforge.tools.sandbox import SoundForgeSandbox

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------------- sandbox
def test_sandbox_runs_generated_code(tmp_path):
    code = (
        "import soundforge as sf\n"
        "b = sf.new_sound().preset('coin').normalize(0.9)\n"
        "print('OK', round(b.duration, 3))\n"
        "b.export('out/coin.wav')\n"
    )
    result = SoundForgeSandbox(timeout=60, outdir=str(tmp_path / "out")).run(code)
    assert result["ok"], result["error"]
    assert "OK" in result["stdout"]
    assert result["files"] == ["out/coin.wav"]
    assert os.path.isfile(str(tmp_path / "out" / "coin.wav"))
    assert any("coin.wav" in k for k in result["audio"])


def test_sandbox_reports_traceback_and_timeout():
    bad = SoundForgeSandbox().run("import soundforge as sf\nsf.preset('nope')")
    assert not bad["ok"] and "ValueError" in bad["error"]
    slow = SoundForgeSandbox(timeout=3).run("import time\ntime.sleep(30)")
    assert not slow["ok"] and "TimeoutExpired" in slow["error"]


# ----------------------------------------------------------------------- mcp
def _mcp(requests, cwd=None):
    inp = "".join(json.dumps(r) + "\n" for r in requests)
    env = dict(os.environ, PYTHONPATH=HERE, SOUNDFORGE_DOCS=HERE,
               SOUNDFORGE_OUT=str(cwd) if cwd else "")
    proc = subprocess.run([sys.executable, "-m", "soundforge.tools.mcp_server"],
                          input=inp, capture_output=True, text=True, env=env, cwd=str(cwd or HERE))
    assert proc.returncode == 0, proc.stderr
    return [json.loads(l) for l in proc.stdout.splitlines()], proc.stderr


def test_mcp_initialize_and_tools():
    msgs, _ = _mcp([
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "t"}}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        {"jsonrpc": "2.0", "id": 3, "method": "ping"},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
    ])
    assert msgs[0]["result"]["serverInfo"]["name"] == "soundforge"
    names = [t["name"] for t in msgs[1]["result"]["tools"]]
    assert {"list_presets", "make_sound", "run_python", "inspect_sound", "read_docs", "list_examples"} <= set(names)
    assert msgs[2]["result"] == {}


def test_mcp_make_sound_and_run_python(tmp_path):
    msgs, _ = _mcp([
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "make_sound", "arguments": {"preset": "coin", "filename": "c.wav"}}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "run_python", "arguments": {
             "code": "import soundforge as sf\n"
                     "b = sf.new_sound().preset('coin')\nprint(b.describe())\nb.export('out/c2.wav')\n"}}},
    ], cwd=tmp_path)
    r1 = json.loads(msgs[0]["result"]["content"][0]["text"])
    assert r1["path"].endswith("c.wav")
    assert os.path.isfile(os.path.join(str(tmp_path), "c.wav"))
    r2 = json.loads(msgs[1]["result"]["content"][0]["text"])
    assert r2["ok"] and os.path.isfile(os.path.join(str(tmp_path), "c2.wav"))


def test_mcp_errors_are_reported_not_fatal():
    msgs, _ = _mcp([
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
         "params": {"name": "make_sound", "arguments": {"preset": "nope"}}},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "bogus"}},
        {"jsonrpc": "2.0", "id": 3, "method": "no/such/method"},
    ])
    assert msgs[0]["result"]["isError"]
    assert "unknown tool" in msgs[1]["error"]["message"]
    assert msgs[2]["error"]["code"] == -32601


# ----------------------------------------------------------------------- cli
def _cli(*args):
    return subprocess.run([sys.executable, "-m", "soundforge.tools.cli", *args],
                          capture_output=True, text=True,
                          env=dict(os.environ, PYTHONPATH=HERE), cwd=HERE)


def test_cli_presets_and_render(tmp_path):
    out = _cli("presets", "explosion")
    assert out.returncode == 0 and "explosion" in out.stdout
    js = _cli("presets", "--json")
    data = json.loads(js.stdout)
    assert data[0]["name"]
    wav = os.path.join(str(tmp_path), "laser.wav")
    r = _cli("render", "laser", wav, "--json")
    assert r.returncode == 0 and os.path.isfile(wav)
    assert os.path.isfile(os.path.join(str(tmp_path), "laser.json"))
    d = _cli("describe", wav, "--spectrogram")
    assert d.returncode == 0 and "validate: []" in d.stdout


def test_cli_render_all_and_errors(tmp_path):
    outdir = os.path.join(str(tmp_path), "presets")
    r = _cli("render", "--all", outdir)
    assert r.returncode == 0
    assert len([f for f in os.listdir(outdir) if f.endswith(".wav")]) >= 70
    assert _cli("render", "no_such_preset").returncode == 1
    assert "error:" in _cli("render", "no_such_preset").stderr
