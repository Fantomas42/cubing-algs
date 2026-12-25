"""Custom exception classes for cube algorithm parsing and manipulation."""


class CubingAlgsError(Exception):
    """Base exception for all cubing-algs library errors."""


class InvalidCubeSizeError(CubingAlgsError):
    """Exception raised when a cube size is invalid (e.g., less than 2)."""


class InvalidFaceError(CubingAlgsError):
    """Exception raised when an invalid face is encountered."""


class InvalidCubeStateError(CubingAlgsError):
    """
    Exception raised when an invalid cube state is encountered.

    This covers structural issues such as incorrect facelets string length,
    invalid characters, wrong color counts, non-unique centers, invalid
    corner/edge permutations or orientations, and parity mismatches.
    """


class InvalidMoveError(CubingAlgsError):
    """
    Exception raised when an invalid move notation is encountered.

    This can occur when parsing algorithms with incorrect or unsupported
    move notations.
    """


class NotSupportedCubeSizeError(CubingAlgsError):
    """
    Exception raised when an operation is not supported for the cube's size.

    This can occur when using code with partial implementation.
    """


class InvalidBracketError(InvalidMoveError):
    """Exception raised when an invalid bracket formation is encountered."""


class InvalidOperatorError(InvalidMoveError):
    """Exception raised when an invalid operator is encountered."""


class InvalidPatternNameError(CubingAlgsError):
    """Exception raised when requesting a pattern with an invalid name."""


class InvalidCaseNameError(CubingAlgsError):
    """Exception raised when requesting a case with an invalid name."""


class InvalidCollectionNameError(CubingAlgsError):
    """Exception raised when requesting a collection with an invalid name."""


class InvalidStepError(CubingAlgsError):
    """Exception raised when step name is not recognized."""


class InvalidSlotSpecError(CubingAlgsError):
    """Exception raised when an invalid F2L slot is specified."""


class InvalidPieceSpecError(CubingAlgsError):
    """Exception raised when a piece specification cannot be parsed."""


class InvalidOrientationError(CubingAlgsError):
    """Exception raised when requesting an orientation with an invalid value."""


class InvalidFaceIndexError(CubingAlgsError):
    """Exception raised when requesting a non-existent face index by center."""


class InvalidFaceletsSolveError(CubingAlgsError):
    """
    Exception raised when the solver encounters invalid facelet format.

    This occurs when the facelets string cannot be solved, typically due to
    an impossible or malformed cube state passed to the solver. Every
    error of the solver derives from it.
    """


class FaceletsColorCountError(InvalidFaceletsSolveError):
    """Exception raised when a cube does not hold 9 facelets of each color."""


class FaceletsOrientationError(InvalidFaceletsSolveError):
    """Exception raised when a cube to solve is not held in UF orientation."""


class MissingEdgeError(InvalidFaceletsSolveError):
    """Exception raised when a cube does not hold each edge exactly once."""


class EdgeFlipError(InvalidFaceletsSolveError):
    """Exception raised when a cube has a single flipped edge."""


class MissingCornerError(InvalidFaceletsSolveError):
    """Exception raised when a cube does not hold each corner exactly once."""


class CornerTwistError(InvalidFaceletsSolveError):
    """Exception raised when a cube has a twisted corner."""


class PermutationParityError(InvalidFaceletsSolveError):
    """Exception raised when a cube has two pieces exchanged."""


class PartialFaceletsError(InvalidFaceletsSolveError):
    """
    Exception raised when facelets known in part cannot be solved.

    No cube shows the known facelets, or both cubes have unknown ones.
    """


class SolutionNotFoundError(InvalidFaceletsSolveError):
    """
    Exception raised when the solver finds no solution.

    No solution exists within the maximal length, or none was found
    before the time budget ran out.
    """


class PaletteAlreadyExistsError(CubingAlgsError):
    """Exception raised when registering a palette that already exists."""


class EffectAlreadyExistsError(CubingAlgsError):
    """Exception raised when registering an effect that already exists."""


class StyleAlreadyExistsError(CubingAlgsError):
    """Exception raised when registering a style that already exists."""


class UnknownOptionError(CubingAlgsError, ValueError):
    """
    Exception raised when a 3D rendering is asked for something unknown.

    An option the output does not take, or a value the option does not
    have: a rendering never falls back on a default in silence.
    """


class MosaicError(CubingAlgsError, ValueError):
    """
    Exception raised when a mosaic cannot be made, or drawn as asked.

    Its faces make no wall, or an option means nothing with another one
    on so many cubes.
    """


class DuelError(CubingAlgsError, ValueError):
    """
    Exception raised when a duel opposes what does not compare.

    Two algorithms leaving the cube in different states solve different
    cases, and which one is the faster tells nothing.
    """
