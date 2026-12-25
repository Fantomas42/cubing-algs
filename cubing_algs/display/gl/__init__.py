"""
GPU rendering backend for VCube.

This sub-module is optional: it requires the ``opengl`` extra, which
ships ``moderngl`` for the rendering itself and ``glfw`` for the
interactive window.

Nothing here is imported when ``cubing_algs`` is loaded.
"""
from cubing_algs.display.gl.api import animate
from cubing_algs.display.gl.api import fingerprint
from cubing_algs.display.gl.api import render
from cubing_algs.display.gl.api import strip
from cubing_algs.display.gl.clock import MoveClock
from cubing_algs.display.gl.constants import Look
from cubing_algs.display.gl.duel import Duel
from cubing_algs.display.gl.film import timetable
from cubing_algs.display.gl.model_files import write_model
from cubing_algs.display.gl.mosaic import Mosaic
from cubing_algs.display.gl.overlay import Legend
from cubing_algs.display.gl.overlay import legend
from cubing_algs.display.gl.presentation import Playback
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.seal import Identicon
from cubing_algs.display.gl.seal import identicon
from cubing_algs.display.gl.sound import write_sound
from cubing_algs.display.gl.terminal import play
from cubing_algs.display.gl.terminal import show
from cubing_algs.display.gl.trails import closing_repetitions
from cubing_algs.display.gl.transforms import OrientationTracker
from cubing_algs.display.gl.transforms import Quat
from cubing_algs.display.gl.transforms import orientation_basis
from cubing_algs.display.gl.viewer import Stage
from cubing_algs.display.gl.viewer import Viewer
from cubing_algs.display.gl.web import WebPage

__all__ = [
    'Duel',
    'Identicon',
    'Legend',
    'Look',
    'Mosaic',
    'MoveClock',
    'OrientationTracker',
    'Playback',
    'Presentation',
    'Quat',
    'Stage',
    'Viewer',
    'WebPage',
    'animate',
    'closing_repetitions',
    'fingerprint',
    'identicon',
    'legend',
    'orientation_basis',
    'play',
    'render',
    'show',
    'strip',
    'timetable',
    'write_model',
    'write_sound',
]
