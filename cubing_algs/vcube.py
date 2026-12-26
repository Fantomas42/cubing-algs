"""Virtual cube implementation for simulating moves and tracking state."""
from collections.abc import Iterable
from functools import cache
from functools import cached_property
from pathlib import Path
from typing import TYPE_CHECKING
from typing import Unpack

from cubing_algs.algorithm import Algorithm
from cubing_algs.annotations import CornerOrientation
from cubing_algs.annotations import CornerPermutation
from cubing_algs.annotations import CubeCubiesOriented
from cubing_algs.annotations import CubeDisplayMask
from cubing_algs.annotations import CubeFacelets
from cubing_algs.annotations import CubeMask
from cubing_algs.annotations import CubeOrientation
from cubing_algs.annotations import EdgeOrientation
from cubing_algs.annotations import EdgePermutation
from cubing_algs.annotations import FaceFacelets
from cubing_algs.annotations import FaceletPieceType
from cubing_algs.annotations import SpatialOrientation
from cubing_algs.constants import DEFAULT_CUBE_SIZE
from cubing_algs.constants import FACE_INDEXES
from cubing_algs.constants import FACE_NUMBER
from cubing_algs.constants import FACE_ORDER
from cubing_algs.constants import MAX_CUBE_SIZE
from cubing_algs.constants import OFFSET_ORIENTATION_MAP
from cubing_algs.constants import ORIENTATION_FACE_MOVES
from cubing_algs.constants import ROTATIONS
from cubing_algs.constants import WIDE_CHAR
from cubing_algs.display.files import check_destination
from cubing_algs.display.image import ImageDisplay
from cubing_algs.display.options import AnimationOptions
from cubing_algs.display.options import CubeOptions
from cubing_algs.display.options import ModelOptions
from cubing_algs.display.options import PageOptions
from cubing_algs.display.options import PictureOptions
from cubing_algs.display.options import PlayOptions
from cubing_algs.display.options import StillModelOptions
from cubing_algs.display.options import StripOptions
from cubing_algs.display.options import WindowOptions
from cubing_algs.display.options import check_options
from cubing_algs.display.vcube import VCubeDisplay
from cubing_algs.exceptions import InvalidCubeSizeError
from cubing_algs.exceptions import InvalidFaceIndexError
from cubing_algs.exceptions import InvalidMoveError
from cubing_algs.exceptions import InvalidOrientationError
from cubing_algs.exceptions import NotSupportedCubeSizeError
from cubing_algs.extensions import rotate
from cubing_algs.facelets import cubies_to_facelets
from cubing_algs.facelets import facelets_to_cubies
from cubing_algs.integrity import VCubeIntegrityChecker
from cubing_algs.move import Move
from cubing_algs.solved_state import SOLVED_FACELETS_3x3x3
from cubing_algs.solved_state import get_solved_facelets
from cubing_algs.solver import DEFAULT_MAX_LENGTH
from cubing_algs.solver import WILDCARD
from cubing_algs.solver import PartialSolution
from cubing_algs.solver import facelets_to_facelets_algorithm
from cubing_algs.solver import facelets_to_facelets_partial
from cubing_algs.transform.invert import invert_moves

if TYPE_CHECKING:  # pragma: no cover
    from cubing_algs.display.gl.web import WebPage

# The face centers of a cube held in UF, in the order of the faces
UF_CENTERS = ''.join(FACE_ORDER)

# The solved 2x2x2 held in each of the 24 orientations, by its face centers
HELD_CUBES = {
    held[::4]: held
    for held in (
        rotate.rotate_moves(get_solved_facelets(2), moves, 2)
        for moves in ORIENTATION_FACE_MOVES.values()
    )
}


@cache
def whole_turns(size: int) -> dict[str, str]:
    """
    Map the moves turning a whole cube to the same turn of a 2x2x2.

    They are the rotations, and the wide moves covering every layer:
    ``4Rw`` turns a 4x4x4 as ``x`` does, and so does ``Rw`` a 2x2x2.

    Args:
        size: Size of the cube.

    Returns:
        The move of the 2x2x2 for every spelling of these moves, a layer
        being written with two digits at most.

    """
    layers = [
        f'{ first }{ last }'
        for first in ('', '1-', '01-')
        for last in (f'{ size }', f'{ size:02}')
    ]
    if size == 2:
        layers.append('')

    turns = {rotation: rotation for rotation in ROTATIONS}
    for layer in layers:
        for face in FACE_ORDER:
            wide = f'{ face }{ WIDE_CHAR }'
            turns[f'{ layer }{ wide }'] = wide
            turns[f'{ layer }{ face.lower() }'] = wide

    return {
        f'{ move }{ modifier }': f'{ turn }{ modifier }'
        for move, turn in turns.items()
        for modifier in ('', "'", '2', "2'")
    }


def check_solver_sizes(method: str, *sizes: int) -> None:
    """
    Check that the solver can work on cubes of these sizes.

    Args:
        method: Name of the method calling the solver.
        sizes: Sizes of the cubes given to the solver.

    Raises:
        NotSupportedCubeSizeError: If a size is not 3, naming the first
            one at fault.

    """
    for size in sizes:
        if size != 3:
            msg = f'{ method } is not available on cube with size { size }'
            raise NotSupportedCubeSizeError(msg)


class VCube(VCubeIntegrityChecker):  # ruff: ignore[too-many-public-methods]
    """
    Virtual cube for tracking moves on facelets.

    Represents a Rubik's cube state using a facelet string where each
    character represents a facelet color.

    Supports arbitrary cube sizes:
    - 2x2x2: 24-character string (6 faces * 4 facelets)
    - 3x3x3: 54-character string (6 faces * 9 facelets)
    - NxNxN: 6*N*N-character string
    """

    face_number: int = FACE_NUMBER

    def __init__(
            self,
            initial: CubeFacelets | None = None,
            *,
            size: int = DEFAULT_CUBE_SIZE,
            check: bool = True,
            history: list[str] | None = None,
    ) -> None:
        """
        Initialize a virtual cube with optional initial state and history.

        Args:
            initial: Optional initial state string. If None, uses solved state.
            size: Size of the cube. Default is 3.
              (2 for 2x2x2, 3 for 3x3x3, etc.).
            check: Whether to check cube integrity on initialization.
            history: Optional move history to restore.

        Raises:
            InvalidCubeSizeError: If size <= 0 or size > MAX_CUBE_SIZE,
                before anything is allocated.

        """
        if size <= 0:
            msg = f'Cube size must be positive, got {size}'
            raise InvalidCubeSizeError(msg)

        if size > MAX_CUBE_SIZE:
            # The size is not shown: it may be too long to print
            msg = f'Cube size must be at most {MAX_CUBE_SIZE}'
            raise InvalidCubeSizeError(msg)

        self.size = size
        self.face_size = size * size

        # How a cube without fixed centers is held, which its state does
        # not tell once scrambled: the centers it would have, kept by
        # rotate(). Empty when the centers are read on the state.
        self._centers = '' if size % 2 else UF_CENTERS

        if initial:
            self._state = initial
            if check:
                self.check_integrity()
        elif size == 3:
            self._state = SOLVED_FACELETS_3x3x3
        else:
            self._state = get_solved_facelets(size)

        self.history: list[str] = history or []

        if self._centers and initial:
            centers = self.solved_centers
            if centers:
                self._centers = centers
            elif history:
                self.follow_turns(history)

    @property
    def state(self) -> CubeFacelets:
        """The current state of the cube as a facelet string."""
        return self._state

    @property
    def has_fixed_centers(self) -> bool:
        """Check if the cube has fixed centers."""
        return bool(self.size % 2)

    @cached_property
    def center_index(self) -> int:
        """
        The center index for a face.

        For odd-sized cubes (3x3x3, 5x5x5, etc.), returns the index of the
        physical center facelet. For 2x2x2, returns 0 (top-left position).
        For other even-sized cubes (4x4x4, 6x6x6, etc.), returns a virtual
        center position calculated as face_size + 1, alias the top-left
        piece of a virtual center.

        Returns:
            The index of the center position within a face.

        """
        if self.has_fixed_centers:
            return self.face_size // 2
        if self.size == 2:
            return 0
        return self.size + 1

    @cached_property
    def facelet_piece_types(self) -> dict[int, list[FaceletPieceType]]:
        """
        The piece types for every facelet index on the cube.

        Each value is a list ordered from most specific to least specific,
        e.g. ['midge', 'edge'] or ['fixed_center', 'center'].

        Returns:
            Dictionary mapping facelet index to piece type list.

        """
        size = self.size
        middle = size // 2
        is_odd = self.has_fixed_centers
        result: dict[int, list[FaceletPieceType]] = {}

        for i in range(self.face_size):
            row, col = divmod(i, size)

            on_row_border = row == 0 or row == size - 1
            on_col_border = col == 0 or col == size - 1

            if on_row_border and on_col_border:
                result[i] = ['corner']
            elif on_row_border or on_col_border:
                if is_odd and middle in {row, col}:
                    result[i] = ['midge', 'edge']
                else:
                    result[i] = ['wing', 'edge']
            elif is_odd and row == middle and col == middle:
                result[i] = ['fixed_center', 'center']
            elif is_odd and middle in {row, col}:
                result[i] = ['t_center', 'center']
            elif min(row, size - 1 - row) == min(col, size - 1 - col):
                result[i] = ['x_center', 'center']
            else:
                result[i] = ['oblique_center', 'center']

        return result

    def get_facelet_piece_types(
            self,
            facelet_index: int,
    ) -> list[FaceletPieceType]:
        """
        Get the piece types for a specific facelet index.

        Args:
            facelet_index: Global facelet index (0-based).

        Returns:
            List of piece types from most specific to family.

        """
        return self.facelet_piece_types[facelet_index % self.face_size]

    @property
    def orientation(self) -> CubeOrientation:
        """
        The cube's orientation as a two-character string.

        Uses the top face center and front face center
        to determine the current orientation of the cube in space.

        For odd-sized cubes, uses the physical center facelet.
        For even-sized cubes, uses the virtual centers, which follow the
        turns of the whole cube. A cube built from a scrambled state
        without its history is held to be in UF: nothing tells otherwise.

        It might not work well with an unchecked state.

        Returns:
            A two-character string representing the orientation
            (e.g., 'UF' for white top, green front).

        """
        if self._centers:
            centers = self.solved_centers or self._centers
            return centers[0] + centers[2]

        top_center_index = self.center_index
        front_center_index = 2 * self.face_size + top_center_index

        return self._state[top_center_index] + self._state[front_center_index]

    @property
    def face_center_colors(self) -> tuple[str, ...]:
        """
        The center facelet colors for all faces.

        For odd-sized cubes, returns the physical center facelet colors.
        For even-sized cubes, returns the colors of the virtual centers.

        Returns:
            A tuple of center colors for all six faces in order
            (U, R, F, D, L, B).

        """
        if self._centers:
            return tuple(self.solved_centers or self._centers)

        center_index = self.center_index

        return tuple(
            self._state[(i * self.face_size) + center_index]
            for i in range(self.face_number)
        )

    @property
    def solved_centers(self) -> str:
        """
        The center colors read on the faces of a solved cube.

        They tell how it is held, whatever the moves which solved it.

        Returns:
            The six colors in the order of the faces, or an empty string
            when the cube is not solved.

        """
        centers = self._state[::self.face_size]

        return centers if centers in HELD_CUBES and self.is_solved else ''

    @property
    def is_solved(self) -> bool:
        """
        Check if the cube is in a solved state.

        Returns:
            True if the cube is solved.

        """
        return all(face * self.face_size in self._state for face in FACE_ORDER)

    @property
    def cubies(self) -> CubeCubiesOriented:
        """
        Convert the cube state to cubie representation.

        Returns:
            A tuple of (corner_permutation, corner_orientation,
            edge_permutation, edge_orientation, center_orientation).

        Raises:
            NotSupportedCubeSizeError: If cube.size != 3

        """
        if self.size == 3:
            return facelets_to_cubies(self._state)

        msg = f'cubies are not available on cube with size {self.size}'
        raise NotSupportedCubeSizeError(msg)

    @staticmethod
    # ruff: ignore[too-many-parameters, too-many-positional-parameters]
    def from_cubies(
            cp: CornerPermutation,
            co: CornerOrientation,
            ep: EdgePermutation,
            eo: EdgeOrientation,
            so: SpatialOrientation,
            scheme: CubeFacelets | None = None,
    ) -> 'VCube':
        """
        Create a VCube from cubie representation.

        Args:
            cp: Corner permutation array.
            co: Corner orientation array.
            ep: Edge permutation array.
            eo: Edge orientation array.
            so: Center orientation array.
            scheme: Optional color scheme to use.

        Returns:
            A new VCube with the specified cubie configuration.

        """
        return VCube(
            cubies_to_facelets(cp, co, ep, eo, so, scheme),
            check=not bool(scheme),
        )

    def is_equal(
            self,
            other_cube: 'VCube',
            *,
            strict: bool = True,
    ) -> bool:
        """
        Compare two cubes for equality with optional orientation flexibility.

        In strict mode, compares exact facelet states.
        In non-strict mode, reorients the other cube to match
        this cube's orientation before comparing. The state of a cube
        without fixed centers does not tell how it is held: the other
        cube is then compared in each of the 24 orientations.

        Args:
            other_cube: The cube to compare against.
            strict: If True, compare exact states; if False, allow
                orientation differences.

        Returns:
            True if the cubes are equal according to the comparison mode.

        """
        if self._state == other_cube.state:
            return True

        if strict:
            return False

        orientations = (
            (self.orientation, ) if self.has_fixed_centers
            else ORIENTATION_FACE_MOVES
        )

        return any(
            self._state == other_cube.oriented_copy(orientation).state
            for orientation in orientations
        )

    def rotate(
            self,
            moves: Algorithm | Move | str,
            *,
            history: bool = True,
    ) -> CubeFacelets:
        """
        Apply a sequence of moves to the cube.

        Args:
            moves: The moves to apply to the cube.
            history: If True, record moves in the cube's history.

        Returns:
            The new state of the cube after applying the moves.

        Raises:
            InvalidMoveError: If a move is invalid.

        """
        moves_str = str(moves)

        if not moves_str:
            return self._state

        try:
            self._state = rotate.rotate_moves(
                self._state, moves_str, self.size,
            )
        except ValueError as e:
            raise InvalidMoveError(str(e)) from e
        else:
            if history:
                self.history.extend(moves_str.split())
            # Each move turning the whole cube has a lower case letter
            if self._centers and not moves_str.isupper():
                self.follow_turns(moves_str.split())
            return self._state

    def follow_turns(self, played: list[str]) -> None:
        """
        Turn the virtual centers with the moves turning the whole cube.

        Args:
            played: The moves played, on a cube without fixed centers.

        """
        whole = whole_turns(self.size)
        turns = [whole[move] for move in played if move in whole]

        if turns:
            self._centers = rotate.rotate_moves(
                HELD_CUBES[self._centers], ' '.join(turns), 2,
            )[::4]

    def undo(self, move_number: int = 1) -> CubeFacelets:
        """
        Undo moves from history.

        Args:
            move_number: Number of moves to undo. Default is 1.

        Returns:
            The new state of the cube after undoing the moves.
            Zero or a negative number undoes nothing.

        """
        if move_number <= 0:
            return self._state

        moves = Algorithm(Move(m) for m in self.history[-move_number:])
        del self.history[-move_number:]

        return self.rotate(invert_moves(moves), history=False)

    def copy(self, *, full: bool = False) -> 'VCube':
        """
        Create a copy of the cube with optional history preservation.

        The copy is held as the cube is, with or without the history.

        Args:
            full: If True, copy the move history as well.

        Returns:
            A new VCube instance with the same state.

        """
        cube = VCube(
            self._state,
            size=self.size,
            check=False,
        )
        cube._centers = self._centers

        if full:
            cube.history = list(self.history)

        return cube

    def compute_orientation_moves(self, faces: CubeOrientation) -> str:
        """
        Calculate the moves needed to orient the cube to specific faces.

        Args:
            faces: A string specifying the desired face orientation
                (e.g., 'UF').

        Returns:
            A string of moves needed to achieve the desired orientation.

        Raises:
            InvalidOrientationError: If a orientation key is not valid.

        """
        top_face, front_face = self.check_face_orientations(faces)

        orientation_key = str(self.get_face_index(top_face))

        if front_face:
            orientation_key += str(self.get_face_index(front_face))

        try:
            return OFFSET_ORIENTATION_MAP[orientation_key]
        except KeyError as e:
            raise InvalidOrientationError(str(e)) from e

    def oriented_copy(
            self,
            faces: CubeOrientation,
            *,
            full: bool = False,
    ) -> 'VCube':
        """
        Create a copy of the cube oriented to specific faces.

        Args:
            faces: The desired face orientation (e.g., 'UF').
            full: If True, copy the move history as well.

        Returns:
            A new VCube instance oriented to the specified faces.

        """
        cube: VCube = self.copy(full=full)
        if cube._centers:
            # Read on the faces if solved, as the moves below are
            cube._centers = self.solved_centers or self._centers

        try:
            moves = self.compute_orientation_moves(faces)
        except (InvalidFaceIndexError, InvalidOrientationError):
            # Can only happen with fixed centers which are not the six
            # faces, on an unchecked state: there is nothing to orient.
            moves = ''

        if moves:
            cube.rotate(moves, history=full)

        return cube

    def display(  # ruff: ignore[too-many-parameters]
            self,
            *,
            mode: str = '',
            layout: str = '',
            orientation: CubeOrientation = '',
            mask: CubeDisplayMask = '',
            palette: str = '',
            effect: str = '',
            facelet: str = '',
            style: str = '',
    ) -> str:
        """
        Generate a visual representation of the cube.

        Args:
            mode: Display mode for layout/orientation/mask
                  (e.g., 'oll', 'pll', 'cross', 'f2l').
            layout: Display layout ('cube', 'top', 'linear', 'extended').
            orientation: Cube orientation string for reorienting the view.
            mask: Mask to filter which facelets are displayed.
            palette: Color palette to use.
            effect: Visual effect to apply.
            facelet: Facelet mode for display.
            style: Letter style preset to apply.

        Returns:
            A string containing the visual representation of the cube.

        """
        return VCubeDisplay(
            self,
            palette,
            effect,
            facelet,
            style,
        ).display(
            mode=mode,
            layout=layout,
            orientation=orientation,
            mask=mask,
        )

    def show(  # ruff: ignore[too-many-parameters]
            self,
            *,
            mode: str = '',
            layout: str = '',
            orientation: CubeOrientation = '',
            mask: CubeDisplayMask = '',
            palette: str = '',
            effect: str = '',
            facelet: str = '',
            style: str = '',
    ) -> None:
        """Print a visual representation of the cube."""
        print(  # ruff: ignore[print]
            self.display(
                mode=mode,
                layout=layout,
                orientation=orientation,
                mask=mask,
                palette=palette,
                effect=effect,
                facelet=facelet,
                style=style,
            ),
            end='',
        )

    def image(  # ruff: ignore[too-many-parameters]
            self,
            *,
            mode: str = '',
            layout: str = '',
            orientation: CubeOrientation = '',
            mask: CubeDisplayMask = '',
            palette: str = '',
            image_size: int = 0,
            rotation: str = '',
            distance: float = 0.0,
            arrows: str = '',
    ) -> str:
        """
        Render the cube as an SVG image.

        Args:
            mode: Display preset that sets layout, orientation, and mask
                  together (e.g., 'oll', 'pll', 'cross', 'f2l').
            layout: Display layout; 'top' renders a flat 2D top-view,
                    otherwise a 3D perspective view is used.
            orientation: Cube orientation string for reorienting the view
                         before rendering.
            mask: Mask to filter which facelets are displayed.
            palette: Color palette name for sticker colors.
            image_size: Output image dimension in pixels (width and height).
            rotation: Camera rotation string for the 3D view, composed of
                      axis-angle pairs (e.g., 'y45x-30').
            distance: Camera distance from the cube center for the 3D view.
            arrows: Comma-separated arrow definitions.

        Returns:
            SVG string of the cube.

        """
        return ImageDisplay(
            self,
            palette,
        ).render(
            mode=mode,
            layout=layout,
            orientation=orientation,
            mask=mask,
            image_size=image_size,
            rotation=rotation,
            distance=distance,
            arrows=arrows,
        )

    def held(self, options: CubeOptions) -> 'VCube':
        """
        Turn the cube the way the options of a 3D rendering hold it.

        Args:
            options: The options, of which the orientation is read.

        Returns:
            A copy of the cube held that way, history included, or the
            cube itself when no orientation is given.

        """
        orientation = options.get('orientation')

        if not orientation:
            return self

        return self.oriented_copy(orientation, full=True)

    def render(self, **options: Unpack[PictureOptions]) -> bytes:
        """
        Render the cube as a PNG image, on the GPU and without a window.

        The framing, the palette, the modes and the masks are the ones
        of ``image()``: the same cube comes out the same way in both
        backends, lit like a solid rather than drawn flat.

        Requires the ``opengl`` extra.
        ``python -m cubing_algs showroom`` walks through every look, and
        gives the code of each.

        Args:
            options: The cube and the picture to make of it: ``mode``,
                ``orientation``, ``mask``, ``palette``, ``image_size``,
                ``rotation``, ``distance``, ``lighting``, ``material``...
                Each one is described in
                ``cubing_algs.display.options.PictureOptions`` and in
                the ``CubeOptions`` it extends.

        Returns:
            The bytes of a PNG image, its background left transparent.

        """
        # ruff: disable[import-outside-top-level]
        from cubing_algs.display.gl import Presentation
        from cubing_algs.display.gl import render
        # ruff: enable[import-outside-top-level]

        check_options(PictureOptions, options)

        return render(self.held(options), Presentation.from_options(options))

    def show_3d(self, **options: Unpack[PictureOptions]) -> None:
        """
        Print the cube in the terminal, as ``render()`` draws it.

        The picture is made of half blocks in 24 bit colors, two pixels
        a character, and takes the room there is. A terminal announcing
        the graphics protocol of Kitty shows the true image. What is half
        transparent, a halo for instance, is only kept on a ``scenery``
        by the characters. Written to a file or to a pipe, it is as wide
        as the ``COLUMNS`` variable says, 80 by default.

        Requires the ``opengl`` extra.

        Args:
            options: The options of ``render()``. Each one is described
                in ``cubing_algs.display.options.PictureOptions`` and in
                the classes it extends.

        """
        # ruff: disable[import-outside-top-level]
        from cubing_algs.display.gl import Presentation
        from cubing_algs.display.gl import show
        # ruff: enable[import-outside-top-level]

        check_options(PictureOptions, options)

        show(
            self.held(options), Presentation.from_options(options),
            options.get('image_size') or 0,
        )

    def play_3d(
            self,
            moves: Iterable[Move | str] | Move | str,
            **options: Unpack[PlayOptions],
    ) -> None:
        """
        Play an algorithm on the cube in the terminal.

        The call lasts as long as the animation, which plays once unless
        ``loop`` says otherwise. Ctrl-C stops it: ``KeyboardInterrupt``
        goes on its way once the cursor is back. Written to a file or to
        a pipe, only the last image is. The cube is left untouched.

        Requires the ``opengl`` extra.

        Args:
            moves: The algorithm to play.
            options: The options of ``animate()``, but for the ones about
                the file, ``lossless`` and ``dither``. Each one is
                described in ``cubing_algs.display.options.PlayOptions``
                and in the classes it extends.

        """
        # ruff: disable[import-outside-top-level]
        from cubing_algs.display.gl import Presentation
        from cubing_algs.display.gl import play
        from cubing_algs.display.gl.terminal import terminal_playback
        # ruff: enable[import-outside-top-level]

        check_options(PlayOptions, options)

        play(
            self.held(options), moves, Presentation.from_options(options),
            terminal_playback(options), size=options.get('image_size') or 0,
        )

    def to_model(
            self,
            path: str | Path,
            moves: Iterable[Move | str] | Move | str = '',
            **options: Unpack[ModelOptions],
    ) -> Path:
        """
        Write the cube as a 3D object, still or playing an algorithm.

        A ``.glb`` file, the binary glTF, opens in a browser page, in a
        presentation, in Blender or on an Android phone; a ``.usdz`` one
        opens in augmented reality on an Apple device. The cube is as
        large as a real one, 57 millimeters wide, and stands on the
        ground. Every piece is an object of its own; the mask code ``3``
        takes it away.

        The light, the ground, the camera and the drawing are the ones of
        whoever shows the object: their options are refused.

        Nothing is required but for the materials something is drawn in,
        ``marble``, ``iridescent``, ``lava`` and ``galaxy``: they are
        baked by the GPU, hence need the ``opengl`` extra.

        Args:
            path: Where the object is written, its extension saying what
                it is.
            moves: An algorithm the object plays, nothing by default. The
                cube itself is left untouched.
            options: ``material``, ``shape``, ``palette``, ``mode``,
                ``mask``, ``orientation`` and ``overlay``, and how the
                moves are played: ``feel``, ``speed`` and
                ``move_duration``, which are refused without any. Each one
                is described in
                ``cubing_algs.display.options.ModelOptions`` and in the
                classes it extends.

        Returns:
            The path written to.

        """
        # ruff: disable[import-outside-top-level]
        from cubing_algs.display.gl import Playback
        from cubing_algs.display.gl import Presentation
        from cubing_algs.display.gl import write_model
        from cubing_algs.parsing import parse_moves
        # ruff: enable[import-outside-top-level]

        played = parse_moves(moves)
        check_options(ModelOptions if played else StillModelOptions, options)

        return write_model(
            self.held(options), path, played,
            Presentation.from_options(options),
            Playback.from_options(options),
        )

    def to_html(
            self,
            path: str | Path | None = None,
            moves: Iterable[Move | str] | Move | str = '',
            **options: Unpack[PageOptions],
    ) -> 'WebPage':
        """
        Put the cube in a web page, still or playing an algorithm.

        A single file, some hundred kilobytes, which asks nothing of the
        network: it opens from a mail, a disk or a server. The browser draws
        the cube itself, as ``render()`` would, and lets whoever reads the
        page play the moves, stop on one and turn the cube around, with a
        mouse, a finger or a keyboard. It takes WebGL 2, and the page says so
        where it is missing.

        Neither a GPU nor the ``opengl`` extra is needed to write it.

        Args:
            path: Where the page is written, nowhere when left out.
            moves: An algorithm the page plays, nothing by default. The
                cube itself is left untouched.
            options: The options of ``animate()``, but ``lossless`` and
                ``dither``, with ``voice`` and ``title``. Each one is
                described in ``cubing_algs.display.options.PageOptions`` and
                in the classes it extends.

        Returns:
            The page, which a notebook shows when it is the value of a cell.

        """
        # ruff: disable[import-outside-top-level]
        from cubing_algs.display.gl.web import cube_page
        from cubing_algs.parsing import parse_moves
        # ruff: enable[import-outside-top-level]

        check_options(PageOptions, options)
        check_destination(path)

        return cube_page(
            self.held(options), parse_moves(moves), options,
        ).written(path)

    def view(self, **options: Unpack[WindowOptions]) -> None:
        """
        Open a window showing the cube, and turn it around until it closes.

        The mouse orbits the cube, the wheel zooms, and the letters of
        the notation turn it one animated move at a time. The cube of
        the viewer is a copy: nothing done in the window reaches this
        one.

        What the window is not given here - an external orientation from
        a bluetooth sensor, moves pushed while it is open - is reached
        by building a ``cubing_algs.display.gl.Viewer`` directly.

        Requires the ``opengl`` extra.

        Args:
            options: The options of ``render()``, how the cube moves
                (``feel``, ``shutter``, ``speed``, ``camera``,
                ``move_duration``) and the window
                itself (``window_size``, ``debug``, ``show_axes``). Each
                one is described in
                ``cubing_algs.display.options.WindowOptions`` and in the
                classes it extends.

        """
        # ruff: ignore[import-outside-top-level]
        from cubing_algs.display.gl import Viewer

        Viewer.from_options(self.held(options), options).run()

    def animate(
            self,
            moves: Iterable[Move | str] | Move | str,
            path: str | Path,
            **options: Unpack[AnimationOptions],
    ) -> list[Path]:
        """
        Play an algorithm on the cube and write it as an animation.

        The cube is left untouched: an animation starts from the state
        it is in and plays the moves on a copy of it.

        The extension of the path says what is written: ``.webp``, every
        color and what is half transparent in it, ``.gif``, 256 colors,
        or ``.png``, a numbered file per frame. The first two need
        Pillow; without it the numbered PNG files are written instead.

        Requires the ``opengl`` extra.

        Args:
            moves: The algorithm to play.
            path: Where the animation is written.
            options: The options of ``render()``, how the cube moves
                (``feel``, ``shutter``, ``speed``, ``camera``,
                ``move_duration``) and how the animation is written
                (``frame_rate``, ``loop``, ``hold_start``, ``hold_end``,
                ``lossless``, ``dither``). Each one is described in
                ``cubing_algs.display.options.AnimationOptions`` and in
                the classes it extends.

        Returns:
            The paths written to: the animation alone, or one per
            frame.

        """
        # ruff: disable[import-outside-top-level]
        from cubing_algs.display.gl import Playback
        from cubing_algs.display.gl import Presentation
        from cubing_algs.display.gl import animate
        # ruff: enable[import-outside-top-level]

        check_options(AnimationOptions, options)

        return animate(
            self.held(options),
            moves,
            path,
            Presentation.from_options(options),
            Playback.from_options(options),
        )

    def strip(
            self,
            moves: Iterable[Move | str] | Move | str,
            **options: Unpack[StripOptions],
    ) -> bytes:
        """
        Draw an algorithm played on the cube as a strip, move after move.

        Every drawing is the cube halfway through a move, named in its
        corner. Pauses and timestamps, which show nothing on a still
        picture, are left out. The cube itself is left untouched.

        Requires the ``opengl`` extra.

        Args:
            moves: The algorithm to draw.
            options: The options of ``render()``, ``image_size`` being
                the side of each drawing, 256 pixels by default, and
                ``columns``. Each one is described in
                ``cubing_algs.display.options.StripOptions`` and in the
                classes it extends.

        Returns:
            The bytes of a PNG image, its background left transparent.

        """
        # ruff: disable[import-outside-top-level]
        from cubing_algs.display.gl import Presentation
        from cubing_algs.display.gl import strip
        from cubing_algs.display.gl.filmstrip import STRIP_COLUMNS
        from cubing_algs.display.gl.filmstrip import STRIP_SIZE
        # ruff: enable[import-outside-top-level]

        check_options(StripOptions, options)

        columns = options.get('columns')
        options['image_size'] = options.get('image_size') or STRIP_SIZE

        return strip(
            self.held(options),
            moves,
            Presentation.from_options(options),
            STRIP_COLUMNS if columns is None else columns,
        )

    def get_face(self, face: str) -> FaceFacelets:
        """
        Get the facelets of a specific face by face letter.

        Args:
            face: The face letter (e.g., 'U', 'F', 'R').

        Returns:
            A string of face_size characters representing the facelets
            on that face.

        """
        index = FACE_INDEXES[face]
        return self._state[index * self.face_size: (index + 1) * self.face_size]

    def get_face_index(self, face: str) -> int:
        """
        Get the index of a face by its center color.

        Args:
            face: The center color of the face to find.

        Returns:
            The index (0-5) of the face with that center color.

        Raises:
            InvalidFaceIndexError: If a face is not found.

        """
        try:
            return self.face_center_colors.index(face)
        except ValueError as e:
            raise InvalidFaceIndexError(str(e)) from e

    def get_face_by_center(self, face: str) -> FaceFacelets:
        """
        Get the facelets of a face by its center color.

        Args:
            face: The center color to search for.

        Returns:
            A string of face_size characters representing the facelets
            on that face.

        """
        index = self.get_face_index(face)

        return self._state[index * self.face_size: (index + 1) * self.face_size]

    def to_algorithm(
            self,
            other: 'VCube',
            *,
            max_length: int = DEFAULT_MAX_LENGTH,
            time_budget: float | None = None,
            target_length: int | None = None,
    ) -> Algorithm:
        """
        Build Algorithm to pass from a cube state to another.

        Args:
            other: Another VCube instance.
            max_length: maximal number of face moves, up to 30.
            time_budget: seconds to spend shortening the solution,
                math.inf for no limit, or None for the shortest
                solution found within a fixed budget of nodes after the
                first, the same on every machine.
            target_length: the search stops on the first solution of at
                most this many face moves, shortening it meanwhile; 0
                asks for the shortest solution. None stops after the
                budget of nodes, or with a time budget, on the shortest.

        Returns:
            An algorithm to apply to the cube as it is held: it starts
            with the rotations to UF when the cube is held otherwise.

        Note:
            Raises NotSupportedCubeSizeError if cube.size != 3 or
            other.size != 3.

            Without a time budget nor a target length, the search gives
            up after 1000 seconds without a solution. Raises the errors of
            cubing_algs.solver.facelets_to_facelets_phases, which tells
            more about the search.

        """
        check_solver_sizes('to_algorithm', self.size, other.size)

        self_uf = self.oriented_copy('UF', full=False)
        other_uf = other.oriented_copy('UF', full=False)

        algorithm = facelets_to_facelets_algorithm(
            self_uf.state,
            other_uf.state,
            max_length=max_length,
            time_budget=time_budget,
            target_length=target_length,
        )

        # The solution holds from UF, the cube may be held otherwise
        algorithm = self.compute_orientation_moves('UF') + algorithm

        orientation = other_uf.compute_orientation_moves(other.orientation)

        if orientation:
            algorithm += orientation

        return algorithm

    def to_partial_algorithm(
            self,
            other: 'VCube',
            mask: CubeMask,
            *,
            max_length: int = DEFAULT_MAX_LENGTH,
            time_budget: float | None = None,
    ) -> PartialSolution:
        """
        Build Algorithm to bring some facelets to the state of another cube.

        The other facelets end anywhere: the mask of a cross asks for the
        cross alone, in 8 face moves at most. A mask made for display may
        ask for less than it seems: OLL_MASK alone breaks the F2L, where
        union_masks(F2L_MASK, OLL_MASK) keeps it.

        Args:
            other: Another VCube instance.
            mask: The facelets to bring in place, '1' at their positions
                on the other cube, as it is held.
            max_length: maximal number of face moves, up to 30.
            time_budget: seconds to spend searching the shortest
                solution, math.inf for no limit, or None for a fixed
                budget of nodes, the same on every machine.

        Returns:
            An algorithm to apply to the cube as it is held, which ends
            held as the other one, and is_fallback, True when it may not
            be the shortest.

        Raises:
            ValueError: If the mask is malformed

        Note:
            Raises NotSupportedCubeSizeError if cube.size != 3 or
            other.size != 3.

            Past its budget, the search gives way to a longer solution,
            is_fallback being True:
            cubing_algs.solver.facelets_to_facelets_partial tells more
            about it, and which errors are raised.

        """
        check_solver_sizes('to_partial_algorithm', self.size, other.size)

        if len(mask) != len(other.state) or set(mask) - {'0', '1'}:
            msg = f'mask must be { len(other.state) } characters among 0 1'
            raise ValueError(msg)

        other_uf = other.oriented_copy('UF')
        goal = rotate.rotate_moves(
            ''.join(
                facelet if bit == '1' else WILDCARD
                for facelet, bit in zip(other.state, mask, strict=True)
            ),
            other.compute_orientation_moves('UF'),
            3,
        )

        solution = facelets_to_facelets_partial(
            self.oriented_copy('UF').state,
            goal,
            max_length=max_length,
            time_budget=time_budget,
        )

        return PartialSolution(
            self.compute_orientation_moves('UF')
            + solution.algorithm
            + other_uf.compute_orientation_moves(other.orientation),
            is_fallback=solution.is_fallback,
        )

    def __str__(self) -> str:
        """
        Return the facelets of the cube.

        Returns:
            A multi-line string showing each face and its facelets.

        """
        faces = [f'{ face }: { self.get_face(face)}' for face in FACE_ORDER]

        return '\n'.join(faces)

    def __repr__(self) -> str:
        """
        Return a string representation that can be used
        to recreate the VCube.

        Returns:
            A Python expression that can recreate this VCube object.

        """
        if self.size == DEFAULT_CUBE_SIZE:
            return f"VCube('{ self._state }')"

        return f"VCube('{ self._state }', size={ self.size })"
