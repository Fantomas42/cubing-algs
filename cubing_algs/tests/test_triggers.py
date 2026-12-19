"""Tests for trigger patterns and their variations."""
import unittest

from cubing_algs.algorithm import Algorithm
from cubing_algs.impacts import CycleAnalysis
from cubing_algs.impacts import compute_impacts
from cubing_algs.triggers import TRIGGER_PATTERNS
from cubing_algs.triggers import TriggerMatch
from cubing_algs.triggers import TriggerPattern
from cubing_algs.triggers import TriggerVariation
from cubing_algs.triggers import VariationKind
from cubing_algs.vcube import VCube


class TestTriggerPattern(unittest.TestCase):
    """Test the TriggerPattern NamedTuple."""

    def test_creation(self) -> None:
        """Test basic creation."""
        pattern = TriggerPattern(
            name='Test',
            moves='R U R',
            category='basic',
            ergonomic_bonus=0.1,
            speed_multiplier=1.2,
            variations=[TriggerVariation("L U L'", VariationKind.LEFTY)],
            aliases=['test'],
            description='A test trigger.',
        )
        self.assertEqual(pattern.name, 'Test')
        self.assertEqual(pattern.moves, 'R U R')
        self.assertEqual(pattern.category, 'basic')

    def test_trigger_patterns_count(self) -> None:
        """Test that all 15 trigger patterns are defined."""
        self.assertEqual(len(TRIGGER_PATTERNS), 16)

    def test_primary_moves_are_unique(self) -> None:
        """Test that each pattern has unique primary moves."""
        seen: dict[str, str] = {}
        for pattern in TRIGGER_PATTERNS:
            if pattern.moves in seen:
                self.fail(
                    f"Pattern '{pattern.name}' has the same moves as "
                    f"'{seen[pattern.moves]}': '{pattern.moves}'",
                )
            seen[pattern.moves] = pattern.name

    def test_no_primary_moves_in_other_variations(self) -> None:
        """
        Test that no pattern's primary moves appear
        as another pattern's variation.
        """
        primary_moves = {p.moves: p.name for p in TRIGGER_PATTERNS}
        for pattern in TRIGGER_PATTERNS:
            for variation in pattern.variations:
                if (
                        variation.moves in primary_moves
                        and primary_moves[variation.moves] != pattern.name
                ):
                    self.fail(
                        f"Variation '{variation.moves} "
                        f"of '{pattern.name}' duplicates "
                        f"primary moves of '{primary_moves[variation.moves]}'",
                    )


class TestTriggerVariationKinds(unittest.TestCase):
    """Test that trigger variations carry an explicit kind."""

    def test_variations_are_typed(self) -> None:
        """Test that every variation is a TriggerVariation with a kind."""
        for pattern in TRIGGER_PATTERNS:
            for variation in pattern.variations:
                with self.subTest(
                        pattern=pattern.name, variation=variation,
                ):
                    self.assertIsInstance(variation, TriggerVariation)
                    self.assertIsInstance(variation.kind, VariationKind)

    def test_back_face_variations_marked_back(self) -> None:
        """Test that variations using the B face are marked BACK."""
        for pattern in TRIGGER_PATTERNS:
            for variation in pattern.variations:
                with self.subTest(
                        pattern=pattern.name, variation=variation.moves,
                ):
                    uses_back = any(
                        token.upper().startswith('B')
                        for token in variation.moves.split()
                    )
                    if uses_back:
                        self.assertEqual(variation.kind, VariationKind.BACK)
                    else:
                        self.assertNotEqual(
                            variation.kind, VariationKind.BACK,
                        )

    def test_left_hand_variations_marked_lefty(self) -> None:
        """Test that L-based mirror variations are marked LEFTY."""
        sexy = next(p for p in TRIGGER_PATTERNS if p.name == 'Sexy Move')
        kinds = {v.moves: v.kind for v in sexy.variations}
        self.assertEqual(kinds["L' U' L U"], VariationKind.LEFTY)
        self.assertEqual(kinds["R' U' R U"], VariationKind.INVERSE)
        self.assertEqual(kinds["L U L' U'"], VariationKind.LEFTY)


class TestTriggerDescriptions(unittest.TestCase):
    """Test that the descriptions say what the moves do to a cube."""

    def test_orientation_claims(self) -> None:
        """Test the pieces a description says keep their orientation."""
        for pattern in TRIGGER_PATTERNS:
            cube = VCube()
            cube.rotate(pattern.moves)
            _, co, _, eo, _ = cube.cubies

            with self.subTest(pattern=pattern.name):
                if 'no orientation changes' in pattern.description:
                    self.assertFalse(any(co))
                    self.assertFalse(any(eo))
                if 'no edge orientation changes' in pattern.description:
                    self.assertFalse(any(eo))


class TestTriggerMatch(unittest.TestCase):
    """Test the TriggerMatch NamedTuple."""

    def test_creation(self) -> None:
        """Test basic creation."""
        pattern = TRIGGER_PATTERNS[0]
        match = TriggerMatch(
            pattern=pattern,
            start_index=0,
            end_index=3,
            matched_moves="R U R' U'",
        )
        self.assertEqual(match.start_index, 0)
        self.assertEqual(match.end_index, 3)
        self.assertEqual(match.matched_moves, "R U R' U'")


class TestTriggerVariationsConsistency(unittest.TestCase):
    """Verify that each trigger's variations have identical cubie impacts."""

    @staticmethod
    def impacts_for(moves: str) -> tuple[
        int | None, int | None, int | None, int | None,
        CycleAnalysis | None, CycleAnalysis | None,
        int | None, int | None,
    ]:
        """
        Compute the cubie-level impact summary for a move sequence.

        Returns a tuple of the metrics that must match across all variations
        of a trigger: corners_moved, corners_twisted, edges_moved,
        edges_flipped, corner_cycle_analysis, edge_cycle_analysis,
        corner_parity, edge_parity.

        Returns:
            Cubies informations.

        """
        impact = compute_impacts(Algorithm.parse_moves(moves))
        return (
            impact.cubies_corners_moved,
            impact.cubies_corners_twisted,
            impact.cubies_edges_moved,
            impact.cubies_edges_flipped,
            impact.cubies_corner_cycle_analysis,
            impact.cubies_edge_cycle_analysis,
            impact.cubies_corner_parity,
            impact.cubies_edge_parity,
        )

    def test_variations_match_main(self) -> None:
        """
        Each variation of a trigger must have
        the same cubie impact as the main.
        """
        for trigger in TRIGGER_PATTERNS:
            if not trigger.variations:
                continue
            main_impact = self.impacts_for(trigger.moves)
            for variation in trigger.variations:
                with self.subTest(
                        trigger=trigger.name, variation=variation.moves,
                ):
                    var_impact = self.impacts_for(variation.moves)
                    self.assertEqual(
                        main_impact,
                        var_impact,
                        msg=(
                            f"Trigger '{trigger.name}': variation "
                            f"'{variation.moves}' has different cubie impacts "
                            f"than main '{trigger.moves}'.\n"
                            f"  main:      {main_impact}\n"
                            f"  variation: {var_impact}"
                        ),
                    )
