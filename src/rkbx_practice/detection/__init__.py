"""Detecciones: transiciones, fader cuts, bass swaps, loops y efectos."""

from .bass_swap import BassSwapDetector
from .buttons import ButtonDetector
from .cuts import FaderCutDetector
from .effects import EffectsDetector
from .jumps import JumpDetector
from .loops import LoopDetector
from .frame import DeckFrame, Frame, build_frame
from .transitions import TransitionDetector
from .volume import LeadDeckTracker, crossfader_factor, effective_volume

__all__ = [
    "BassSwapDetector", "ButtonDetector", "FaderCutDetector", "EffectsDetector", "JumpDetector", "LoopDetector", "DeckFrame", "Frame", "build_frame",
    "TransitionDetector", "LeadDeckTracker", "crossfader_factor", "effective_volume",
]
