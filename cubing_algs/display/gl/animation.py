"""
Animation of the GPU rendering backend.

Turns an algorithm into the series of scenes drawing it: one move at a
time, the layers it carries turning while the rest of the cube stands
still, and the move landing on the ``VCube`` once its turn is over.

Pure Python, and driven by elapsed time rather than by a loop of its
own: ``advance()`` is handed the seconds gone by and gives back the
scene to draw right now. Nothing blocks and nothing sleeps, so the very
same animation plays in a window and in an offscreen encoder.

**A move carries a date, it starts on that date, and it lasts the gap
separating it from the next one**, bounded by the beat and by a floor.
A move with no date keeps the beat, so an ordinary algorithm plays
exactly as it always did; a gap between the end of a turn and the start
of the next is a **rest**, the cube standing still, which is the whole
information a replay of a solve carries. The dates come from the ``@``
of a timed algorithm, anchored on the first, or from whoever pushes a
move into the queue as it arrives.
"""
from collections import deque
from collections.abc import Iterable
from collections.abc import Iterator
from collections.abc import Mapping
from collections.abc import Sequence
from dataclasses import replace
from itertools import chain
from itertools import islice
from operator import is_
from typing import TYPE_CHECKING
from typing import NamedTuple

from cubing_algs.display.feel import steepest
from cubing_algs.display.gl.constants import FRAME_RATE
from cubing_algs.display.gl.constants import MILLISECONDS
from cubing_algs.display.gl.constants import MINIMUM_MOVE_DURATION
from cubing_algs.display.gl.constants import MOVE_DURATION
from cubing_algs.display.gl.constants import PAUSE_DURATION
from cubing_algs.display.gl.constants import clamp
from cubing_algs.display.gl.geometry import CubeGeometry
from cubing_algs.display.gl.geometry import Cubie
from cubing_algs.display.gl.overlay import Gauge
from cubing_algs.display.gl.overlay import read_history
from cubing_algs.display.gl.presentation import DEFAULT_PRESENTATION
from cubing_algs.display.gl.presentation import Presentation
from cubing_algs.display.gl.scene import UNTURNED
from cubing_algs.display.gl.scene import Anchor
from cubing_algs.display.gl.scene import Color
from cubing_algs.display.gl.scene import CubieInstance
from cubing_algs.display.gl.scene import Scene
from cubing_algs.display.gl.scene import Turning
from cubing_algs.display.gl.scene import build_scene
from cubing_algs.display.gl.scene import paint_scene
from cubing_algs.display.gl.scene import resolve_display
from cubing_algs.display.gl.scene import shown_colors
from cubing_algs.display.gl.trails import trace
from cubing_algs.display.gl.turns import Turn
from cubing_algs.display.gl.turns import build_turn
from cubing_algs.display.options import DEFAULT_FEEL
from cubing_algs.display.options import Feel
from cubing_algs.move import Move
from cubing_algs.parsing import parse_moves

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.vcube import VCube


class Cue(NamedTuple):
    """
    When a move is played: what an animation says of its own future.

    A pause is one too, whose ``turn`` is nothing at all.
    """

    move: Move
    turn: 'Turn | None'
    start: float
    duration: float

    @property
    def end(self) -> float:
        """
        Tell when the move is over.

        Returns:
            The moment, on the same clock as ``start``.

        """
        return self.start + self.duration


def turned_anchors(
        anchors: Mapping[Cubie, Anchor],
        turn: Turn,
        size: int,
) -> dict[Cubie, Anchor]:
    """
    Follow the pieces a move carries, and how they turned with it.

    What lets a pattern go with its piece: once a move has landed the
    cube is built again from its colors alone, which say nothing of the
    piece that came to a place, nor of how it lies there - a center that
    turned on itself least of all.

    Args:
        anchors: The anchor of the piece standing at each place.
        turn: The rotation the move applied.
        size: Size of the cube.

    Returns:
        The anchors once the move has landed.

    """
    places = {cubie[:3]: cubie for cubie in anchors}
    first, second = (turn.axis + 1) % 3, (turn.axis + 2) % 3

    # Where a quarter turn takes each axis, and each way along it
    taken = {
        turn.axis + 1: turn.axis + 1,
        first + 1: second + 1,
        second + 1: -first - 1,
    }
    taken |= {-axis: -reached for axis, reached in taken.items()}

    moved = dict(anchors)

    for cubie, held in anchors.items():
        if not turn.carries(cubie):
            continue

        place = [cubie.x, cubie.y, cubie.z]
        x, y, z = held

        for _ in range(turn.quarters):
            place[first], place[second] = (
                size - 1 - place[second], place[first],
            )
            x, y, z = taken[x], taken[y], taken[z]

        moved[places[place[0], place[1], place[2]]] = (x, y, z)

    return moved


def turned_scene(scene: Scene, turn: Turn, progress: float) -> Scene:
    """
    Build the scene a turn has reached, part way through a move.

    Only the instances the move carries are rebuilt, and only their
    model matrix changes: the colors of a cubie belong to the piece and
    follow it around without anything to do.

    Args:
        scene: The scene of the cube before the move.
        turn: The rotation the move applies.
        progress: How far the turn has gone, from 0 to 1.

    Returns:
        The scene to draw right now.

    """
    rotation = turn.matrix(progress)
    axis, layers = turn.axis, turn.coordinates

    # Written out rather than through mapped() and replace(), which cost
    # more than the products: a 7x7 has two hundred and eighteen pieces,
    # forty-nine of them turning, on every frame.
    placed = tuple([
        CubieInstance(
            instance.cubie, rotation @ instance.model, instance.colors,
            instance.anchor,
        )
        if instance.cubie[axis] in layers
        else instance
        for instance in scene.instances
    ])

    if all(map(is_, placed, scene.instances)):
        return scene

    # Whole layers turning together hide one another as at rest
    turning = None if len(layers) == scene.size else Turning(
        axis=axis,
        low=min(layers),
        high=max(layers),
        angle=turn.angle * progress,
    )

    return Scene(
        scene.geometry, placed, scene.plastic, turning, scene.time,
        scene.trails,
    )


def mixed(
        colors: tuple[Color, ...],
        reached: tuple[Color, ...],
        share: float,
) -> tuple[Color, ...]:
    """
    Take the colors of a piece some of the way to others.

    Args:
        colors: The six colors it leaves.
        reached: The ones it goes to.
        share: How far, from 0 to 1.

    Returns:
        The colors in between, or the very ones it leaves when nothing
        changes.

    """
    if colors == reached:
        return colors

    return tuple([
        (
            red + (red_to - red) * share,
            green + (green_to - green) * share,
            blue + (blue_to - blue) * share,
        )
        for (red, green, blue), (red_to, green_to, blue_to) in zip(
            colors, reached, strict=True,
        )
    ])


def faded_scene(
        scene: Scene,
        reached: Sequence[tuple[Color, ...]],
        share: float,
) -> Scene:
    """
    Take the colors of a whole cube some of the way to others.

    Args:
        scene: The cube.
        reached: The colors each of its pieces goes to.
        share: How far, from 0 to 1.

    Returns:
        The same cube, the pieces keeping their colors left untouched.

    """
    return replace(scene, instances=tuple([
        instance if (
            colors := mixed(instance.colors, goal, share)
        ) is instance.colors
        else replace(instance, colors=colors)
        for instance, goal in zip(scene.instances, reached, strict=True)
    ]))


class Animation:
    """
    An algorithm playing on a cube, one move at a time.

    A state machine driven by elapsed time: ``advance()`` is handed the
    seconds gone by since the last call and gives back the scene to
    draw. It never blocks, so the caller keeps its loop, be it the event
    loop of a window or the frame counter of an encoder.

    It consumes a **queue of dated moves** rather than a fixed tuple, so
    the very same machine plays an algorithm given whole and a stream a
    producer feeds it move by move through ``extend()``. A date is what
    settles the cadence: a move starts on its own, and lasts until the
    next one is due.

    The cube is a copy: playing an algorithm never touches the cube it
    was given. A move is applied to that copy only once its turn is
    over, so the state of the cube and what is on screen never disagree.
    """

    def __init__(
            self,
            cube: 'VCube',
            moves: Iterable[Move | str] | Move | str,
            presentation: Presentation = DEFAULT_PRESENTATION,
            *,
            duration: float = MOVE_DURATION,
            feel: Feel = DEFAULT_FEEL,
    ) -> None:
        """
        Set an algorithm up to be played on a cube.

        The mode is resolved once, here: it may reorient the cube, and
        that orientation is read from the state of the cube, which the
        algorithm is precisely about to change. The moves are therefore
        played on the cube as the mode presents it.

        Args:
            cube: The cube to play the algorithm on, left untouched.
            moves: The algorithm to play. More are added later with
                ``extend()``, an empty one being a perfectly good start.
            presentation: The picture to make, of which the palette, the
                mode and the mask are read: an animation builds scenes,
                and knows nothing of how they are framed or drawn.
            duration: How long a single quarter turn lasts, in seconds.
                A half turn is given ``HALF_TURN_FACTOR`` times that.
            feel: How a layer goes from one place to the other meanwhile.

        Raises:
            ValueError: When a move is given no time to happen.

        """
        if duration <= 0:
            msg = f'A move must last some time, got { duration }'
            raise ValueError(msg)

        self.cube, self.mask = resolve_display(
            cube.copy(full=True),
            presentation.palette,
            mode=presentation.mode,
            mask=presentation.mask,
        )

        self.presentation = presentation
        self.duration = duration
        self.feel = feel
        self.minimum = MINIMUM_MOVE_DURATION
        self.pause = PAUSE_DURATION
        self.geometry: CubeGeometry = presentation.geometry(self.cube.size)

        self.pending: deque[tuple[Move, float | None]] = deque()
        self.clock = 0.0
        self.end = 0.0
        self.elapsed = 0.0
        self.step = duration
        self.turn: Turn | None = None
        self.move: Move | None = None
        self.date: float | None = None
        self.turned: tuple[float, Scene] | None = None

        # How the piece at each place has turned, for its pattern to follow
        self.anchors: dict[Cubie, Anchor] = dict.fromkeys(
            self.geometry.cubies, UNTURNED,
        )
        # What an overlay paints now, once the move under way has landed,
        # and whether it knows of every move that is waiting
        self.gauge = (
            Gauge(presentation.overlay, self.cube.size)
            if presentation.overlay.measure else None
        )
        self.ahead = self.gauge
        self.reached: tuple[tuple[Color, ...], ...] = ()
        self.surprised = False

        self.trails = trace(
            presentation.trails,
            shown_colors(self.cube, presentation.colors, self.mask),
            self.cube.size,
        ) if presentation.trails else None

        self.resting = self.build_scene()

        self.extend(moves)
        self.load()

    def build_scene(self, painted: Sequence[Color] = ()) -> Scene:
        """
        Build the scene of the cube as it stands right now.

        Args:
            painted: The colors of an overlay. What it now measures when
                left out.

        Returns:
            The scene of the current state of the cube, its patterns
            where the moves have taken them.

        """
        if self.gauge is not None and not painted:
            painted = self.gauge.paint()

        scene = build_scene(
            self.cube,
            self.presentation.colors,
            self.geometry,
            mask=self.mask,
        )

        if painted:
            scene = paint_scene(scene, self.cube, self.mask, painted)

        if self.trails is not None:
            scene = replace(scene, trails=self.trails)

        if not self.presentation.material.pattern:
            return scene

        return scene.anchored(self.anchors)

    def resume(self) -> None:
        """
        Have an overlay go on from the history of the cube.

        It otherwise tells of the moves the animation plays, and of those
        alone. To be called before any is.
        """
        if self.gauge is None:
            return

        self.gauge = self.ahead = Gauge(
            self.presentation.overlay, self.cube.size,
            read_history(self.cube),
        )
        self.resting = self.build_scene()

    def level(self, scale: float) -> None:
        """
        Read an overlay on the scale of another animation.

        To be called before any move is added.

        Args:
            scale: The highest value of the scale, unless this animation
                leads to a higher one.

        """
        if self.gauge is not None:
            self.gauge.floor = scale
            # Told as such while the first move is waited for
            self.gauge.bound = max(scale, self.gauge.bound)

    @property
    def following(self) -> float | None:
        """
        Tell when the move waiting at the head of the queue is due.

        Returns:
            The date of the next move, None when nothing is waiting or
            when what waits carries no date.

        """
        if not self.pending:
            return None

        return self.pending[0][1]

    def extend(
            self,
            moves: Iterable[Move | str] | Move | str,
            at: float | None = None,
    ) -> None:
        """
        Add moves to the queue, dated by whatever dates them.

        The door of a live producer: a thread pushing a move as it
        happens hands its arrival over as ``at``, and the cadence of the
        animation is the cadence of that hand. A timed algorithm dates
        itself through its ``@``, anchored on the first one so that an
        algorithm starting at twelve seconds does not open on twelve
        seconds of nothing.

        Only the **first** move of an untimed batch takes ``at``: an
        algorithm pushed whole is one entry, hence one date, hence the
        nominal beat for everything behind it, where four key presses
        are four dates, hence the cadence of the fingers.

        The timestamps are dropped on the way in, the parser of the core
        refusing an ``@`` it never produced itself.

        Args:
            moves: The moves to add.
            at: When the entry arrived, on the clock of the animation.
                None for moves carrying no date of their own.

        """
        waiting = bool(self.pending)
        anchor: int | None = None
        base = self.clock if at is None else at

        for position, move in enumerate(parse_moves(moves)):
            date = at if position == 0 else None

            if move.is_timed:
                if anchor is None:
                    anchor = move.timed

                date = base + (move.timed - anchor) / MILLISECONDS

            self.pending.append((move.untimed, date))
            self.surprised = True

        if not waiting:
            self.revise()

    def schedule(
            self,
            turn: Turn,
            date: float | None,
            following: float | None,
    ) -> float:
        """
        Tell how long the turn about to start is given to happen.

        A move lasts the gap separating it from the next one: played at
        the speed it was truly made, a ``U2`` flicked in a tenth of a
        second turns a hundred and eighty degrees in a tenth of a
        second, and there is no other honest reading of that gesture.
        The beat caps it, so nothing ever drags, and the floor keeps a
        turn readable.

        Args:
            turn: The rotation about to start.
            date: When the move is due, None when it carries no date.
            following: When the move behind it is due, None when nothing
                dated waits.

        Returns:
            The duration to give the turn, in seconds.

        """
        beat = turn.duration(self.duration)

        if date is None or following is None:
            return beat

        return max(min(beat, following - date), self.minimum)

    def retime(self, duration: float) -> None:
        """
        Change the duration of the turn under way without making it jump.

        Where a turn stands is read as ``elapsed / step``, so shrinking
        the step alone would send the layer flying forward. The elapsed
        time is remapped instead, which leaves the angle exactly where
        it was: how far the turn has gone is what is kept, not how long
        it has taken.

        Args:
            duration: The duration the turn should have had, in seconds.

        """
        self.elapsed = duration * (self.elapsed / self.step)
        self.step = duration

    def revise(self) -> None:
        """
        Give the turn under way the duration its successor now calls for.

        A move pushed into an empty queue arrives after the one being
        played had to guess its own duration, having nothing behind it:
        that guess is the beat, and this is where it is settled. It is
        what keeps the cube a single move behind the fingers whatever
        the cadence, rather than a whole beat behind.
        """
        if self.turn is None or self.date is None or self.following is None:
            return

        self.retime(self.schedule(self.turn, self.date, self.following))

    def load(self) -> None:
        """
        Start the next move that is both due and turns something.

        A move whose date has not come yet is left where it is: the gap
        in front of it is a rest, nothing turns, and the scene stands
        still. A pause turns nothing and never reaches the cube, but it
        says a hesitation: it holds what follows back by its own beat,
        which a later date of its own overrides.
        """
        self.turned = None

        while self.pending:
            move, date = self.pending[0]

            if date is not None and date > self.clock:
                break

            self.pending.popleft()
            start = self.end if date is None else max(date, self.end)
            turn = build_turn(move, self.cube.size)

            if turn is None:
                self.end = start + self.pause
                continue

            self.move = move
            self.date = date
            self.turn = turn
            self.elapsed = self.clock - start
            self.step = self.schedule(turn, date, self.following)
            self.look_ahead(move)

            return

        self.move = None
        self.date = None
        self.turn = None
        self.elapsed = 0.0
        self.step = self.duration

    def look_ahead(self, move: Move) -> None:
        """
        Work out the colors of an overlay once a move has landed.

        They are what the pieces go to while it turns. A scale moved by
        what was added to the queue is taken in here, with them, so that
        nothing ever changes at once.

        Args:
            move: The move about to turn.

        """
        if self.gauge is None:
            return

        self.ahead = self.gauge.copy()
        self.ahead.play(move)

        if self.surprised:
            self.ahead.foresee([waiting for waiting, _ in self.pending])
            self.surprised = False

        self.reached = tuple([
            instance.colors for instance in self.build_scene(
                self.ahead.paint(self.gauge.tracker.standing),
            ).instances
        ])

    def cues(self) -> Iterator[Cue]:
        """
        Tell when every move left is played, the one under way included.

        What is read here is what will happen, unless something is added
        to the queue meanwhile: the dates and the durations are worked
        out as ``load()`` does, without waiting for them.

        Yields:
            The cue of each move and of each pause, in order, on the
            clock of the animation.

        """
        end = self.end

        if self.turn is not None and self.move is not None:
            cue = Cue(
                self.move, self.turn, self.clock - self.elapsed, self.step,
            )
            end = cue.end

            yield cue

        behind = chain(
            islice((date for _, date in self.pending), 1, None), (None,),
        )

        for (move, date), following in zip(
                self.pending, behind, strict=False,
        ):
            turn = build_turn(move, self.cube.size)
            start = end if date is None else max(date, end)
            cue = Cue(
                move, turn, start,
                self.pause if turn is None
                else self.schedule(turn, date, following),
            )
            end = cue.end

            yield cue

    def swiftness(self) -> float:
        """
        Tell how fast a layer turns, now or right after, at the most.

        Returns:
            The speed, in radians per second, null when nothing turns
            and nothing waits.

        """
        return steepest(self.feel.curve) * max(
            (
                abs(cue.turn.angle) / cue.duration
                for cue in islice(self.cues(), 2)
                if cue.turn is not None
            ),
            default=0.0,
        )

    @property
    def finished(self) -> bool:
        """
        Tell whether every move has been played.

        A rest is not the end: nothing turns, but a move is waiting for
        its date, and the frames of that wait are what a replay is made
        of. A pause closing an algorithm is such a rest, with nothing
        behind it but the time it holds.

        Returns:
            True when the cube has reached its final state.

        """
        return (
            self.turn is None
            and not self.pending
            and self.clock >= self.end
        )

    @property
    def scene(self) -> Scene:
        """
        Build the scene to draw at the current moment.

        A move waiting behind a pause is loaded before its turn comes,
        with a negative elapsed time: the very same resting scene is
        handed back frame after frame, which is what the instance cache
        of the renderer reads. A material changing by itself is another
        picture at every moment, hence another scene, holding the very
        same pieces.

        Returns:
            The cube, the layers of the move under way turned as far as
            they have gone.

        """
        scene = self.resting

        if self.turn is not None and self.elapsed > 0.0:
            progress = self.feel.curve(clamp(self.elapsed / self.step))

            # A layer waiting where it is going is the very same picture
            if self.turned is None or self.turned[0] != progress:
                if self.gauge is not None:
                    scene = faded_scene(
                        scene, self.reached, clamp(progress),
                    )

                self.turned = (
                    progress, turned_scene(scene, self.turn, progress),
                )

            scene = self.turned[1]

        if self.presentation.material.flow:
            return replace(scene, time=self.clock)

        return scene

    def land(self, move: Move) -> None:
        """
        Land the move under way on the cube, and load the next one.

        This is the only place the state of the cube changes, which is
        what keeps the final state of an animation equal to the one a
        plain ``VCube.rotate()`` of the whole algorithm gives.

        Args:
            move: The move that has just finished turning.

        """
        self.cube.rotate(move)
        self.end = self.clock - self.elapsed

        if self.turn is not None and self.presentation.material.pattern:
            self.anchors = turned_anchors(
                self.anchors, self.turn, self.cube.size,
            )

        self.gauge = self.ahead
        self.resting = self.build_scene()
        self.load()

    def advance(self, delta: float) -> Scene:
        """
        Let some time pass, and build the scene it leads to.

        A delta longer than a move is honored: several moves then land
        at once, which is what keeps an animation on time on a machine
        that cannot keep up. When nothing turns, the clock still runs:
        that is a rest, and the next move is waiting for its date.

        Args:
            delta: Seconds gone by since the last call. A negative one
                is ignored: an animation does not run backwards.

        Returns:
            The scene to draw right now.

        """
        gone = max(delta, 0.0)
        self.clock += gone

        if self.turn is None:
            self.load()
        else:
            self.elapsed += gone

        move = self.move

        while move is not None and self.elapsed >= self.step:
            self.elapsed -= self.step
            self.land(move)
            move = self.move

        return self.scene

    def play(self, frame_rate: float = FRAME_RATE) -> Iterator[Scene]:
        """
        Play the whole algorithm, one scene per frame.

        The first scene is the cube before anything happens and the last
        one the cube at rest, once every move has landed.

        Args:
            frame_rate: Frames per second the animation is sampled at.

        Yields:
            The scene of each frame, in order.

        Raises:
            ValueError: When the frame rate is not strictly positive.

        """
        if frame_rate <= 0:
            msg = f'A frame rate must be positive, got { frame_rate }'
            raise ValueError(msg)

        step = 1.0 / frame_rate

        yield self.scene

        while not self.finished:
            yield self.advance(step)
