"""Turkish text frontend vendored from https://github.com/witetech/pocket-tts-turkish (Apache-2.0).

Only ``normalizer.py`` and ``frontend.py`` are copied, unchanged; see LICENSE in this folder.
"""

from .frontend import EMOTIONS, TextFrontend, resolve_emotion
from .normalizer import normalize

__all__ = ["EMOTIONS", "TextFrontend", "normalize", "resolve_emotion"]
