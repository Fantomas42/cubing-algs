# ruff: file-ignore[import-outside-top-level]
"""
The showroom: a window in which every look is one key away.

Each option naming its values in a registry is an axis one walks along,
forth and back, with the cube before one's eyes. What it takes to get the
same picture - the Python and the command line - is written in the
terminal at every step, ready to be copied.

Nothing is listed here: a value added to a registry is on its axis.
"""
from collections.abc import Mapping
from dataclasses import dataclass
from dataclasses import field
from random import Random
from typing import Self
from typing import override

from cubing_algs.constants import DEFAULT_CUBE_SIZE
from cubing_algs.display.exhibit import SEXY
from cubing_algs.display.exhibit import Exhibit
from cubing_algs.display.exhibit import axes
from cubing_algs.display.exhibit import chosen
from cubing_algs.display.exhibit import is_motion
from cubing_algs.display.gl.camera import fit_aspect
from cubing_algs.display.gl.constants import WINDOW_TITLE
from cubing_algs.display.gl.constants import HelpEntry
from cubing_algs.display.gl.constants import help_block
from cubing_algs.display.gl.constants import output
from cubing_algs.display.gl.constants import viewer_entries
from cubing_algs.display.gl.context import GLFWWindow
from cubing_algs.display.gl.host import GlfwHost
from cubing_algs.display.gl.host import key_letter
from cubing_algs.display.gl.renderer import Renderer
from cubing_algs.display.gl.viewer import VIEWER_FIELDS
from cubing_algs.display.gl.viewer import Viewer
from cubing_algs.display.look import CLASSIC_LOOK
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.scrambler.constants import DEFAULT_RNG
from cubing_algs.vcube import VCube

SHOWROOM_TITLE = f'{ WINDOW_TITLE } showroom'

# How many axes have a key of their own, the digits of a keyboard. The
# arrows reach all of them.
DIGITS = 9

# How likely an axis is left at its default in a combination drawn at
# random: with every option changed at once, none of them is seen.
PLAIN_SHARE = 0.5


def showroom_help() -> str:
    """
    Write the list of the keys the showroom answers.

    Returns:
        The block its window prints when it opens.

    """
    return help_block(SHOWROOM_TITLE, (
        *(
            HelpEntry(str(number), f'Next { name }: { ", ".join(values) }')
            for number, (name, values) in enumerate(axes().items(), start=1)
            if number <= DIGITS
        ),
        HelpEntry('Shift 1 to 9', 'The one before'),
        HelpEntry('Up Down', 'Choose what the two other arrows change'),
        HelpEntry('Left Right', 'The one before, the next one'),
        HelpEntry('N', 'A new combination, at random'),
        HelpEntry('Enter', 'Play the algorithm again'),
        HelpEntry('Home', 'Back to where it started'),
        HelpEntry('F1', 'Print this list again'),
        *viewer_entries(),
    ))


def plain_look() -> dict[str, str]:
    """
    Give every axis its default value.

    Returns:
        The values, by the name of their option.

    """
    return {name: values[0] for name, values in axes().items()}


def told(exhibit: Exhibit, heading: str = '') -> str:
    """
    Write how to get what is shown.

    Args:
        exhibit: What is shown.
        heading: What goes above the code, its label when left out.

    Returns:
        The lines the terminal is given.

    """
    return '\n'.join([
        '', f'--- { heading or exhibit.label }',
        exhibit.python, '', exhibit.command,
    ])


class ShowroomViewer(Viewer):
    """A viewer whose options change while it is being looked at."""

    def restyle(self, options: Mapping[str, str]) -> None:
        """
        Draw the same cube otherwise, from the same place.

        The moves under way are finished at once. The passes and the
        programs already built are kept; only the mesh is built again, when
        the form of the pieces is another one, and the one before is given
        back.

        Args:
            options: The options, by name.

        """
        shape, camera = self.presentation.shape, self.playback.camera

        # What was pushed and never drawn is in the queue of the viewer
        self.advance(0.0)

        while not self.animation.finished:
            self.animation.advance(self.duration)

        for name, value in options.items():
            setattr(self, VIEWER_FIELDS.get(name, name), value)

        self.read_options()
        self.geometry = self.presentation.geometry(self.cube.size)
        self.reload()

        # TAB opens and closes the cube as well: only a new form does here
        if self.presentation.shape is not shape:
            self.exploded = bool(self.presentation.shape.spread)

        if self.playback.camera != camera:
            self.reset_camera()

        self.camera.fov = fit_aspect(self.framing_fov, self.camera.aspect)

        stage = self.stage

        if stage is not None and stage.renderer.geometry != self.geometry:
            stage.renderer.release()
            stage.renderer = Renderer.create(stage.context, self.geometry)


@dataclass
class ShowroomHost(GlfwHost):
    """
    A window walking through the options, and telling how to get each look.

    ``algorithm`` is what is played, from a solved cube. ``picked`` holds
    the value of every axis, by name, and ``axis`` the one the arrows
    change. The rest of the keys are the ones of any window.
    """

    viewer: ShowroomViewer
    algorithm: str = SEXY
    rng: Random = DEFAULT_RNG
    picked: dict[str, str] = field(init=False, default_factory=dict[str, str])
    axis: str = field(init=False, default='')

    def __post_init__(self) -> None:
        """Start from what is drawn when nothing is asked for."""
        self.picked = plain_look()
        self.axis = next(iter(self.picked))
        self.shortcuts = f'{ showroom_help() }\n{ told(self.exhibit()) }'

    @classmethod
    def of(cls, algorithm: str = SEXY, size: int = DEFAULT_CUBE_SIZE) -> Self:
        """
        Set the showroom of an algorithm up.

        Args:
            algorithm: What is played.
            size: Size of the cube.

        Returns:
            The host, whose ``run()`` opens the window.

        Raises:
            InvalidMoveError: When the cube cannot play the algorithm.

        """
        viewer = ShowroomViewer(VCube(size=size))

        if algorithm and not viewer.push(algorithm):
            msg = f'A { size }x{ size } cannot play { algorithm }'
            raise InvalidMoveError(msg)

        return cls(viewer, title=SHOWROOM_TITLE, algorithm=algorithm)

    @property
    def samples(self) -> int:
        """
        Tell how many samples the window itself is asked for.

        Returns:
            The ones of the look needing them, whatever is shown first: a
            window is given them when it opens, once and for all.

        """
        return CLASSIC_LOOK.samples

    def exhibit(self) -> Exhibit:
        """
        Describe what the window shows.

        Returns:
            The cube as its moves have left it, or the algorithm being
            played, with the options that change something.

        """
        viewer = self.viewer
        playing = not viewer.animation.finished or bool(viewer.pending)

        return Exhibit(
            self.algorithm if playing else ' '.join(viewer.cube.history),
            chosen(self.picked), viewer.cube.size, played=playing,
        )

    def tell(self, heading: str = '') -> None:
        """
        Write what is shown, and the code giving the same picture.

        Args:
            heading: What was just done. What is shown when left out.

        """
        exhibit = self.exhibit()

        self.set_title(f'{ SHOWROOM_TITLE } - { exhibit.label }')
        output(told(exhibit, heading))

    def play(self) -> None:
        """Play the algorithm again, from a solved cube."""
        self.viewer.reset_cube()
        self.viewer.push(self.algorithm)

    def wear(self, picked: Mapping[str, str]) -> None:
        """
        Give some axes another value.

        What changes how the cube moves is seen on a cube moving: the
        algorithm is then played again.

        Args:
            picked: The new values, by the name of their option.

        """
        moved = any(
            is_motion(name) and value != self.picked[name]
            for name, value in picked.items()
        )
        self.picked |= picked

        self.viewer.restyle(self.picked)

        if moved:
            self.play()

    def walk(self, name: str, step: int) -> None:
        """
        Take the next value of an axis, or the one before.

        Args:
            name: The name of the option.
            step: How many values further, less than zero going back.

        """
        values = axes()[name]
        place = (values.index(self.picked[name]) + step) % len(values)

        self.axis = name
        self.wear({name: values[place]})
        self.tell(self.choice(name))

    def choice(self, name: str) -> str:
        """
        Write the values of an axis, the one picked standing out.

        Args:
            name: The name of the option.

        Returns:
            One line.

        """
        return f'{ name }: ' + ' '.join(
            f'[{ value }]' if value == self.picked[name] else value
            for value in axes()[name]
        )

    def turn_to(self, step: int) -> None:
        """
        Have the arrows change another axis.

        Args:
            step: How many axes further, less than zero going back.

        """
        names = list(axes())

        self.axis = names[(names.index(self.axis) + step) % len(names)]
        output(f'\n--- { self.choice(self.axis) }')

    def draw_lots(self) -> None:
        """Take a combination at random."""
        self.wear({
            name: values[0] if self.rng.random() < PLAIN_SHARE
            else self.rng.choice(values)
            for name, values in axes().items()
        })
        self.tell()

    def start_over(self) -> None:
        """Come back to what the window opened on."""
        self.wear(plain_look())
        self.viewer.reset_camera()
        self.play()
        self.tell()

    @override
    def on_key(
            self,
            _window: GLFWWindow,
            key: int,
            _scancode: int,
            action: int,
            mods: int,
    ) -> None:
        """
        React to a key, the ones of the showroom first.

        Args:
            _window: The window the key was pressed in.
            key: The glfw code of the key.
            _scancode: Platform specific code of the key.
            action: Whether the key was pressed, released or repeated.
            mods: The modifier keys held down with it.

        """
        import glfw

        if action == glfw.PRESS and self.on_showroom_key(
                key, -1 if mods & glfw.MOD_SHIFT else 1,
        ):
            return

        super().on_key(_window, key, _scancode, action, mods)

    def on_showroom_key(self, key: int, step: int) -> bool:
        """
        Answer a key no other window has.

        A digit is read at its place, a French keyboard writing one with
        Shift alone.

        Args:
            key: The glfw code of the key.
            step: Which way a digit goes along its axis.

        Returns:
            Whether the key was one of them.

        """
        import glfw

        names = list(axes())[:DIGITS]
        digit = key - glfw.KEY_1

        if 0 <= digit < len(names):
            self.walk(names[digit], step)
        elif key in {glfw.KEY_LEFT, glfw.KEY_RIGHT}:
            self.walk(self.axis, 1 if key == glfw.KEY_RIGHT else -1)
        elif key in {glfw.KEY_UP, glfw.KEY_DOWN}:
            self.turn_to(1 if key == glfw.KEY_DOWN else -1)
        elif key in {glfw.KEY_ENTER, glfw.KEY_KP_ENTER}:
            self.play()
            self.tell()
        elif key == glfw.KEY_HOME:
            self.start_over()
        elif key == glfw.KEY_F1:
            output(showroom_help())
        elif key_letter(key) == 'N':
            self.draw_lots()
        else:
            return False

        return True
