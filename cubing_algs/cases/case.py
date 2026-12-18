"""Case representation for cubing algorithms."""
from functools import cached_property
from typing import Final
from typing import NotRequired
from typing import TypedDict
from typing import cast

from cubing_algs.algorithm import Algorithm
from cubing_algs.constants import DEFAULT_CUBE_SIZE
from cubing_algs.parsing import parse_moves
from cubing_algs.transform.invert import invert_moves

# The methods solving another cube than the 3x3x3.
METHOD_CUBE_SIZES: Final[dict[str, int]] = {
    'Ortega': 2,
}


class RecognitionFeature(TypedDict):
    """Recognition feature information."""

    name: str
    description: str


class RecognitionCase(TypedDict):
    """Individual recognition case information."""

    description: str
    feature: RecognitionFeature
    notes: str
    observation: str


class RecognitionData(TypedDict):
    """Recognition pattern data for identifying a case."""

    cases: list[RecognitionCase]
    moves: list[str]


class BadmephistoRawData(TypedDict):
    """BadMephisto raw algorithm information (from JSON)."""

    algos: list[str]
    comment: str
    difficulty: int
    uid: str


class BadmephistoData(TypedDict):
    """BadMephisto algorithm information."""

    algos: list[Algorithm]
    comment: str
    difficulty: int
    uid: str


class LogiqxVariation(TypedDict):
    """Logiqx algorithm variation."""

    algo: str
    description: str
    tags: list[str]


class LogiqxAlgorithm(TypedDict):
    """Logiqx algorithm information."""

    algo: str
    description: str
    variations: NotRequired[list[LogiqxVariation]]


class CaseData(TypedDict):
    """Complete case data structure from JSON."""

    name: str
    code: str
    description: NotRequired[str]
    aliases: NotRequired[list[str]]
    arrows: NotRequired[str]
    symmetry: NotRequired[str]
    family: NotRequired[str]
    groups: NotRequired[list[str]]
    status: NotRequired[str]
    recognition: NotRequired[RecognitionData]
    optimal_cycles: NotRequired[int]
    optimal_htm: NotRequired[int]
    optimal_stm: NotRequired[int]
    probability: NotRequired[float]
    probability_label: NotRequired[str]
    main: NotRequired[str]
    algorithms: NotRequired[list[str]]
    badmephisto: NotRequired[BadmephistoRawData]
    logiqx: NotRequired[list[LogiqxAlgorithm]]
    sarah: NotRequired[dict[str, str]]


def copy_algorithms(algorithms: list[Algorithm]) -> list[Algorithm]:
    """
    Copy a list of algorithms, so that neither it nor they are shared.

    Args:
        algorithms: The algorithms to copy.

    Returns:
        A new list, holding a copy of each algorithm.

    """
    return [algorithm.copy() for algorithm in algorithms]


def copy_json[T](value: T) -> T:
    """
    Copy a value read from JSON, at every depth.

    JSON holds neither cycles nor shared references, which ``deepcopy()``
    spends most of its time looking for.

    Args:
        value: The value to copy, made of lists, dictionaries and scalars.

    Returns:
        A copy sharing no list nor dictionary with the value.

    """
    if isinstance(value, dict):
        return cast('T', {
            key: copy_json(item)
            for key, item in value.items()
        })

    if isinstance(value, list):
        return cast('T', [copy_json(item) for item in value])

    return value


class Case:  # ruff: ignore[too-many-public-methods]
    """
    Represents a single cubing case with its algorithms and properties.

    A case represents a specific cube configuration that needs to be solved,
    such as an OLL or PLL case, with associated algorithms and metadata.

    A case is shared by the whole process, and an algorithm can be modified
    in place: the algorithms are parsed once, into the ``parsed_*``
    properties, and the properties their readers use hand out a copy,
    free to be modified.
    """

    def __init__(self, method: str, step: str, data: CaseData) -> None:
        """
        Initialize a Case with method, step, and data.

        Args:
            method: The solving method (e.g., 'CFOP')
            step: The step within the method (e.g., 'OLL', 'PLL')
            data: Dictionary containing case properties and algorithms

        """
        self.method: str = method
        self.step: str = step
        self.data: CaseData = data

    @cached_property
    def name(self) -> str:
        """Case name identifier."""
        return self.data['name']

    @cached_property
    def code(self) -> str:
        """Case code or notation."""
        return self.data['code']

    @cached_property
    def cube_size(self) -> int:
        """Size of the cube the case belongs to: 2 for Ortega, 3 otherwise."""
        return METHOD_CUBE_SIZES.get(self.method, DEFAULT_CUBE_SIZE)

    @cached_property
    def family(self) -> str:
        """Family or category the case belongs to."""
        return self.data.get('family', '')

    @cached_property
    def groups(self) -> list[str]:
        """Groups or classifications for the case."""
        return self.data.get('groups', [])

    @cached_property
    def status(self) -> str:
        """Status of the case (e.g., active, deprecated)."""
        return self.data.get('status', '')

    @cached_property
    def description(self) -> str:
        """Human-readable description of the case."""
        return self.data.get('description', '')

    @cached_property
    def aliases(self) -> list[str]:
        """Alternative names for the case."""
        return self.data.get('aliases', [])

    @cached_property
    def arrows(self) -> str:
        """Arrow notation for visualizing piece movements."""
        return self.data.get('arrows', '')

    @cached_property
    def symmetry(self) -> str:
        """Symmetry properties of the case."""
        return self.data.get('symmetry', '')

    @cached_property
    def recognition(self) -> RecognitionData | None:
        """Recognition pattern for identifying the case."""
        return self.data.get('recognition')

    @cached_property
    def optimal_cycles(self) -> int:
        """Optimal number of cycles to solve the case, or 0 if not available."""
        return self.data.get('optimal_cycles', 0)

    @cached_property
    def optimal_htm(self) -> int:
        """Optimal HTM solution length, or 0 if not available."""
        return self.data.get('optimal_htm', 0)

    @cached_property
    def optimal_stm(self) -> int:
        """Optimal STM solution length, or 0 if not available."""
        return self.data.get('optimal_stm', 0)

    @cached_property
    def probability(self) -> float:
        """Probability of encountering this case."""
        return self.data.get('probability', 0.0)

    @cached_property
    def probability_label(self) -> str:
        """Human-readable label for the probability."""
        return self.data.get('probability_label', '')

    @cached_property
    def parsed_main_algorithm(self) -> Algorithm:
        """Shared parsing of ``main_algorithm``, never to be modified."""
        return parse_moves(self.data.get('main', ''))

    @cached_property
    def parsed_algorithms(self) -> list[Algorithm]:
        """Shared parsing of ``algorithms``, never to be modified."""
        return [
            parse_moves(moves)
            for moves in self.data.get('algorithms', [])
        ]

    @cached_property
    def parsed_setup_algorithms(self) -> list[Algorithm]:
        """Shared inversion of ``algorithms``, never to be modified."""
        return [
            algorithm.transform(invert_moves)
            for algorithm in self.parsed_algorithms
        ]

    @cached_property
    def parsed_badmephisto(self) -> BadmephistoData | None:
        """Shared parsing of ``badmephisto``, never to be modified."""
        raw = self.data.get('badmephisto')

        if raw is None:
            return None

        return BadmephistoData(
            algos=[
                parse_moves(algo_str) for algo_str in raw['algos']
            ],
            comment=raw['comment'],
            difficulty=raw['difficulty'],
            uid=raw['uid'],
        )

    @cached_property
    def parsed_two_phase_algorithms(self) -> list[Algorithm]:
        """Shared parsing of ``two_phase_algorithms``, never to be modified."""
        two_phase_data = cast('list[str]', self.data.get('two-phase', []))
        return [
            parse_moves(moves)
            for moves in two_phase_data
        ]

    @property
    def main_algorithm(self) -> Algorithm:
        """Primary algorithm for solving the case."""
        return self.parsed_main_algorithm.copy()

    @property
    def algorithms(self) -> list[Algorithm]:
        """All alternative algorithms for solving the case."""
        return copy_algorithms(self.parsed_algorithms)

    @property
    def setup_algorithms(self) -> list[Algorithm]:
        """The setup algorithms."""
        return copy_algorithms(self.parsed_setup_algorithms)

    @property
    def badmephisto(self) -> BadmephistoData | None:
        """
        BadMephisto information.

        http://badmephisto.com/
        """
        parsed = self.parsed_badmephisto

        if parsed is None:
            return None

        return BadmephistoData(
            algos=copy_algorithms(parsed['algos']),
            comment=parsed['comment'],
            difficulty=parsed['difficulty'],
            uid=parsed['uid'],
        )

    @property
    def logiqx(self) -> list[LogiqxAlgorithm] | None:
        """
        Logiqx information.

        https://logiqx.github.io/cubing-algs/html/
        """
        return copy_json(self.data.get('logiqx'))

    @property
    def sarah_pll_skips(self) -> dict[str, str] | None:
        """
        Sarah's cubing site information.

        https://sarah.cubing.net/3x3x3/pll-skip-cases
        """
        return copy_json(self.data.get('sarah'))

    @property
    def two_phase_algorithms(self) -> list[Algorithm]:
        """Algorithms computed by two-phase algorithm."""
        return copy_algorithms(self.parsed_two_phase_algorithms)

    @cached_property
    def pretty_name(self) -> str:
        """The pretty name of the case."""
        name = self.name
        if self.aliases:
            name += f' ({ self.aliases[0] })'
        return name

    @cached_property
    def cubing_fache_url(self) -> str:
        """The cubing.fache.fr URL."""
        if (
                self.method == 'CFOP'
                and self.step in {'OLL', 'PLL', 'F2L', 'AF2L'}
                and self.code != 'SKIP'
        ):
            return f'https://cubing.fache.fr/{ self.step }/{ self.code }.html'
        return ''

    def __str__(self) -> str:
        """
        Return a human-readable string representation of the case.

        Returns:
            String representation with case name

        """
        return f'Case { self.name }'

    def __repr__(self) -> str:
        """
        Return a developer-friendly string representation of the case.

        Returns:
            String representation with method, step, and case name

        """
        return (
            f"Case('{ self.method }', '{ self.step }', "
            f"{{'name': '{ self.name }'}})"
        )
