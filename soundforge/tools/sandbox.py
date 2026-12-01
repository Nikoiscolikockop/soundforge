"""Run AI-generated SoundForge code in a short-lived subprocess and collect what it wrote.

    from soundforge.tools.sandbox import SoundForgeSandbox

    result = SoundForgeSandbox(timeout=60).run("import soundforge as sf\\n...")
    result["ok"], result["stdout"], result["error"], result["files"], result["audio"]
"""

from __future__ import annotations

import base64
import os
import shutil
import subprocess
import sys
import tempfile

_PACKAGE_PARENT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

PRELUDE = "import os\nos.makedirs('out', exist_ok=True)\n"


class SoundForgeSandbox:
    """Executes generated Python in an isolated temporary directory with a timeout.

    ``outdir`` (optional) is where everything the code wrote to ``out/`` is copied afterwards,
    e.g. ``outdir="./out"`` drops the audio files into the host project.
    """

    def __init__(self, timeout=60.0, python=sys.executable, outdir=None):
        self.timeout = timeout
        self.python = python
        self.outdir = outdir

    def run(self, code, timeout=None):
        workdir = tempfile.mkdtemp(prefix="sf_sandbox_")
        script = os.path.join(workdir, "user_code.py")
        with open(script, "w", encoding="utf-8") as fh:
            fh.write(code)
        try:
            proc = subprocess.run(
                [self.python, script],
                cwd=workdir,
                capture_output=True,
                text=True,
                timeout=timeout or self.timeout,
                env=dict(os.environ, PYTHONIOENCODING="utf-8",
                         PYTHONPATH=_PACKAGE_PARENT + os.pathsep + os.environ.get("PYTHONPATH", "")),
            )
            ok = proc.returncode == 0
            result = {
                "ok": ok,
                "stdout": proc.stdout.strip(),
                "error": None if ok else (proc.stderr.strip() or "unknown error"),
                "files": self._collect(workdir),
                "audio": self._audio(workdir),
                "workdir": workdir,
            }
        except subprocess.TimeoutExpired:
            result = {"ok": False, "stdout": "", "error": "TimeoutExpired: code exceeded %.0f seconds"
                      % (timeout or self.timeout), "files": [], "audio": {}, "workdir": workdir}
        if self.outdir:
            result["copied"] = self.copy_outputs(result, self.outdir)
        return result

    @staticmethod
    def _collect(workdir):
        produced = []
        for root, _dirs, names in os.walk(workdir):
            for name in names:
                if name == "user_code.py":
                    continue
                produced.append(os.path.relpath(os.path.join(root, name), workdir).replace(os.sep, "/"))
        produced.sort()
        return produced

    @staticmethod
    def _audio(workdir, max_bytes=4_000_000):
        """Data URIs for every audio file the code produced (so a chat UI can play them inline)."""
        import mimetypes

        out = {}
        for root, _dirs, names in os.walk(workdir):
            for name in names:
                ext = os.path.splitext(name)[1].lower()
                if ext not in (".wav", ".mp3", ".ogg", ".flac", ".m4a"):
                    continue
                full = os.path.join(root, name)
                if os.path.getsize(full) > max_bytes:
                    continue
                with open(full, "rb") as fh:
                    b64 = base64.b64encode(fh.read()).decode("ascii")
                mime = mimetypes.guess_type(name)[0] or "audio/wav"
                out[os.path.relpath(full, workdir).replace(os.sep, "/")] = "data:%s;base64,%s" % (mime, b64)
        return out

    def copy_outputs(self, result, dest_dir):
        """Copy the produced files into ``dest_dir``; returns the copied paths."""
        os.makedirs(dest_dir, exist_ok=True)
        copied = []
        for rel in result["files"]:
            dst = os.path.join(dest_dir, os.path.relpath(rel, "out") if rel.startswith("out") else rel)
            parent = os.path.dirname(dst)
            if parent:
                os.makedirs(parent, exist_ok=True)
            try:
                shutil.copy2(os.path.join(result["workdir"], rel), dst)
            except OSError:
                continue
            copied.append(dst)
        return copied


if __name__ == "__main__":
    demo = '''import soundforge as sf

b = sf.new_sound()
b.preset("laser", pitch=1.3).reverb(0.6, 0.4, 0.25)
print(b.describe())
print("validate:", b.validate())
b.export("out/laser.wav")
'''
    res = SoundForgeSandbox(timeout=60).run(demo)
    print("ok:", res["ok"])
    print(res["stdout"] or res["error"])
    print("files:", res["files"])
