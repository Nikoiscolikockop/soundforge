"""SoundForge - the AI writes Python, SoundForge is the synthesizer.

AI-native sound effect engine: oscillators, noise, envelopes, filters, reverb and 50+ presets,
pure Python, no models, no API keys. ``new_sound()`` returns a fluent builder; always call
``describe()`` and ``validate()`` before ``export()``.
"""

from __future__ import annotations

from . import analyze, env, export, fx, music, osc, presets, track
from .builder import SoundBuilder
from .core import DEFAULT_SR, Sound, as_sound
from .export import export, read_wav, to_data_uri, write_wav
from .presets import list_presets, preset, preset_info, preset_names
from .track import TrackBuilder, new_track, progression_chords, scale_notes

__version__ = "0.1.0"

__all__ = [
    "new_sound", "new_track", "Sound", "SoundBuilder", "TrackBuilder", "DEFAULT_SR", "as_sound",
    "preset", "list_presets", "preset_names", "preset_info", "scale_notes", "progression_chords",
    "export", "read_wav", "write_wav", "to_data_uri",
    "analyze", "env", "export", "fx", "music", "osc", "presets", "track", "__version__",
]


def new_sound(sr=DEFAULT_SR, name=None):
    """Create an empty :class:`~soundforge.builder.SoundBuilder` - the start of every sound."""
    return SoundBuilder(sr=sr, sound=Sound([], sr, name=name))
