"""Unit tests for the rules (game.py), the AI (ai.py) and save/load.

Run:  python -m unittest -v
"""
import os
import random
import tempfile
import time
import unittest

from game import State
from ai import (AlphaBetaAI, GreedyAI, MinimaxAI, RandomAI, children,
                distances, evaluate, make_ai, walls_cutting)
from storage import load_game, save_game, state_from_dict, state_to_dict


def cell(r, c):
    return r * 9 + c


def with_pawns(p0, p1, turn=0):
    s = State()
    s.pawns, s.turn = (p0, p1), turn
    return s


class RulesTest(unittest.TestCase):
    def test_start_position(self):
        s = State()
        self.assertEqual(s.pawns, (cell(8, 4), cell(0, 4)))
        self.assertEqual(s.walls, (10, 10))
        self.assertEqual(distances(s), (8, 8))
        self.assertEqual(sorted(m[1] for m in s.pawn_moves()),
                         sorted([cell(7, 4), cell(8, 3), cell(8, 5)]))

    def test_wall_blocks_step(self):
        s = State().play(('h', 7, 4))          # wall between rows 7 and 8, cols 4-5
        s.turn = 0
        self.assertNotIn(('m', cell(7, 4)), s.pawn_moves())

    def test_straight_jump(self):
        s = with_pawns(cell(5, 4), cell(4, 4))
        self.assertIn(('m', cell(3, 4)), s.pawn_moves())
        self.assertNotIn(('m', cell(4, 4)), s.pawn_moves())

    def test_diagonal_jump_when_wall_behind(self):
        s = with_pawns(cell(5, 4), cell(4, 4))
        s = s.play(('h', 3, 4))                # wall behind the opponent
        s.turn = 0
        moves = {m[1] for m in s.pawn_moves()}
        self.assertNotIn(cell(3, 4), moves)
        self.assertTrue({cell(4, 3), cell(4, 5)} <= moves)

    def test_diagonal_jump_at_board_edge(self):
        s = with_pawns(cell(1, 4), cell(0, 4))
        moves = {m[1] for m in s.pawn_moves()}
        self.assertTrue({cell(0, 3), cell(0, 5)} <= moves)

    def test_wall_overlap_and_cross(self):
        s = State().play(('h', 3, 3))
        s.turn = 0
        self.assertFalse(s.wall_fits('h', 3, 3))   # same slot
        self.assertFalse(s.wall_fits('h', 3, 2))   # overlaps half
        self.assertFalse(s.wall_fits('h', 3, 4))
        self.assertFalse(s.wall_fits('v', 3, 3))   # crosses
        self.assertTrue(s.wall_fits('h', 3, 5))

    def test_path_rule(self):
        """Player 2 sits in a corridor (column 4, rows 0-1) whose only exit
        is south; a wall closing that exit fits but must be refused."""
        s = State().play(('v', 0, 3)).play(('v', 0, 4))
        s.turn = 0
        self.assertIsNotNone(s.distance(1))
        for wall in (('h', 1, 3), ('h', 1, 4)):
            self.assertTrue(s.wall_fits(*wall))
            self.assertFalse(s.wall_legal(*wall))
        self.assertTrue(s.wall_legal('h', 2, 4))     # leaves a way out

    def test_no_wall_ever_blocks(self):
        rng = random.Random(3)
        for _ in range(20):
            s = State()
            for _ in range(60):
                if s.winner() is not None:
                    break
                s = s.play(rng.choice(s.legal_moves()))
                self.assertIsNotNone(s.distance(0))
                self.assertIsNotNone(s.distance(1))

    def test_walls_run_out(self):
        s = State()
        s.walls = (0, 10)
        self.assertFalse(any(m[0] != 'm' for m in s.legal_moves()))

    def test_winner(self):
        s = with_pawns(cell(1, 0), cell(0, 8))
        s = s.play(('m', cell(0, 0)))
        self.assertEqual(s.winner(), 0)


class AITest(unittest.TestCase):
    def random_positions(self, n, seed=5):
        rng, out = random.Random(seed), []
        while len(out) < n:
            s = State()
            for _ in range(rng.randint(0, 30)):
                s = s.play(rng.choice(s.legal_moves()))
                if s.winner() is not None:
                    break
            if s.winner() is None:
                out.append(s)
        return out

    def test_children_are_legal_and_exact(self):
        for s in self.random_positions(25):
            legal = set(s.legal_moves())
            for move, child, d in children(s, distances(s)):
                self.assertIn(move, legal)
                self.assertEqual(d, distances(child))

    def test_walls_cutting_blocks_the_path(self):
        s = State()
        for wall in walls_cutting(s.path_edges(1)):
            t = s.copy()
            t._place(*wall)
            self.assertNotEqual(t.path_edges(1), s.path_edges(1))

    def test_every_level_returns_legal_move(self):
        for s in self.random_positions(4, seed=9):
            legal = set(s.legal_moves())
            for ai in (RandomAI(1), GreedyAI(1), MinimaxAI(3, seed=1),
                       AlphaBetaAI(time_limit=0.5, seed=1)):
                self.assertIn(ai.get_move(s), legal)

    def test_hard_respects_time_limit(self):
        ai = make_ai('hard', seed=0)
        for s in self.random_positions(3, seed=11):
            t = time.perf_counter()
            ai.get_move(s)
            self.assertLess(time.perf_counter() - t, 2.0)
            self.assertGreaterEqual(ai.last_depth, 2)

    def test_alphabeta_equals_minimax_value(self):
        """Pruning must not change the minimax value."""
        for s in self.random_positions(6, seed=13):
            mm = MinimaxAI(depth=3, seed=0)
            mm.get_move(s)
            for ordering in (False, True):
                ab = AlphaBetaAI(time_limit=None, depth=3, ordering=ordering,
                                 use_tt=False, seed=0)
                ab.get_move(s)
                self.assertEqual(ab.last_value, mm.last_value)
                self.assertLessEqual(ab.nodes, mm.nodes)

    def test_takes_immediate_win(self):
        s = with_pawns(cell(1, 4), cell(6, 0))
        for ai in (MinimaxAI(3), AlphaBetaAI(time_limit=1.0)):
            self.assertEqual(ai.get_move(s), ('m', cell(0, 4)))

    def test_blocks_opponent_about_to_win(self):
        """Opponent is one step from goal and far ahead: a wall is needed."""
        s = with_pawns(cell(8, 0), cell(7, 8), turn=0)
        move = AlphaBetaAI(time_limit=1.0, seed=0).get_move(s)
        self.assertNotEqual(move[0], 'm')

    def test_evaluation_symmetry(self):
        s = State()
        d = distances(s)
        self.assertEqual(evaluate(s, d, 0), -evaluate(s, d, 1))


class StorageTest(unittest.TestCase):
    def test_round_trip(self):
        s = State()
        for m in (('h', 3, 3), ('m', cell(7, 4)), ('v', 5, 1)):
            s = s.play(m)
        t = state_from_dict(state_to_dict(s))
        for attr in ('pawns', 'walls', 'h', 'v', 'turn', 'open'):
            self.assertEqual(getattr(s, attr), getattr(t, attr))

    def test_save_load_file(self):
        hist = [State(), State().play(('m', cell(7, 4)))]
        fd, path = tempfile.mkstemp(suffix='.json')
        os.close(fd)
        try:
            save_game(path, hist, 1, {'mode': 'Human vs Human'})
            h2, idx, settings = load_game(path)
            self.assertEqual(idx, 1)
            self.assertEqual(h2[1].pawns, hist[1].pawns)
            self.assertEqual(settings['mode'], 'Human vs Human')
        finally:
            os.remove(path)

    def test_round_trip_4p_custom_size(self):
        s = State(size=7, num_players=4, walls_per_player=6)
        s = s.play(('h', 2, 2)).play(('m', 10)).play(('v', 3, 4))
        t = state_from_dict(state_to_dict(s))
        for attr in ('size', 'num_players', 'pawns', 'walls', 'h', 'v', 'turn', 'open'):
            self.assertEqual(getattr(s, attr), getattr(t, attr))


class BonusModesTest(unittest.TestCase):
    def test_custom_board_sizes_and_walls(self):
        for size, w in ((5, 3), (7, 6), (11, 12)):
            s = State(size=size, num_players=2, walls_per_player=w)
            self.assertEqual(s.walls, (w, w))
            self.assertEqual(distances(s), (size - 1, size - 1))
            legal = set(s.legal_moves())
            for move, child, cd in children(s, distances(s)):
                self.assertIn(move, legal)
                self.assertEqual(cd, distances(child))

    def test_4p_start_and_turn_rotation(self):
        s = State(size=9, num_players=4)
        self.assertEqual(s.pawns, (8 * 9 + 4, 4, 4 * 9, 4 * 9 + 8))
        self.assertEqual(s.walls, (5, 5, 5, 5))
        self.assertEqual(distances(s), (8, 8, 8, 8))
        for expected_turn in (1, 2, 3, 0):
            s = s.play(s.pawn_moves()[0])
            self.assertEqual(s.turn, expected_turn)

    def test_4p_path_rule_all_players(self):
        """A wall that traps Player 3 (West -> East) must be refused."""
        s = State(size=7, num_players=4, walls_per_player=5)
        # Player 3 is at (3, 0); enclose row 3 cols 0..1 with horizontal walls
        s = s.play(('h', 2, 0)).play(('h', 3, 0))
        # Closing the east exit at ('v', 2, 1) or ('v', 3, 1) blocks Player 3
        self.assertTrue(s.wall_fits('v', 3, 1))
        self.assertFalse(s.wall_legal('v', 3, 1))

    def test_4p_jump_blocked_by_third_pawn(self):
        """When a 3rd pawn occupies the straight-jump square, jump diagonally."""
        s = State(size=7, num_players=4)
        s.pawns = (4 * 7 + 3, 3 * 7 + 3, 2 * 7 + 3, 3 * 7 + 6)
        s.turn = 0
        moves = {m[1] for m in s.pawn_moves()}
        self.assertNotIn(2 * 7 + 3, moves)          # blocked by player 2
        self.assertTrue({3 * 7 + 2, 3 * 7 + 4} <= moves)

    def test_4p_and_custom_size_ai_legality(self):
        for s in (State(size=7, num_players=4, walls_per_player=4),
                  State(size=5, num_players=2, walls_per_player=4)):
            legal = set(s.legal_moves())
            for ai in (RandomAI(1), GreedyAI(1), MinimaxAI(2, seed=1),
                       AlphaBetaAI(time_limit=0.4, seed=1)):
                self.assertIn(ai.get_move(s), legal)


if __name__ == '__main__':
    unittest.main()
