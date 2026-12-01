# Contributing

1. Fork, branch, edit.
2. `pip install -e ".[dev]"` and `pytest tests/ -q` - keep the suite green. The full-preset sweep tests are slow but they are the contract: every preset must build and validate cleanly on every seed.
3. New presets must be registered with a description and tags via `@_reg(...)` and pass `analyze.validate()` for at least three seeds.
4. Follow the existing style: typed public functions, docstrings with units (seconds, Hz, dB), no new dependencies in the core (stdlib only; Pillow/ffmpeg are optional accelerators).
5. Any audio feature that can produce NaN/Inf, DC offset or unbounded feedback must be guarded and covered by a test.
