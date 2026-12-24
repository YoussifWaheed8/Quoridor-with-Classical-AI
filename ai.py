"""AI players: Random, Greedy (Easy), Minimax (Medium), Alpha-beta + ID (Hard)."""
import random
import time

from .game import DIRS

WIN = 10000
# path difference, wall difference, tempo (side to move)
WEIGHTS = (1.0, 0.4, 0.5)


def evaluate(s, weights=WEIGHTS):
    """Score from the point of view of the player to move."""
    me, opp = s.turn, 1 - s.turn
    wp, ww, wt = weights
    return (wp * (s.distance(opp) - s.distance(me))
            + ww * (s.walls[me] - s.walls[opp]) + wt)


def candidate_moves(s, check=True):
    """Pawn moves + legal walls that cut a shortest path of either player
    (opponent first). This keeps the branching factor small."""
    moves = s.pawn_moves()
    moves.sort(key=lambda m: s.distance(s.turn, m[1]))
    seen = set()
    if s.walls[s.turn]:
        for player in (1 - s.turn, s.turn):
            for cell, d in s.path_edges(player):
                r, c = divmod(cell, 9)
                dr, dc = DIRS[d]
                if dr:
                    slots = [('h', min(r, r + dr), x) for x in (c, c - 1)]
                else:
                    slots = [('v', x, min(c, c + dc)) for x in (r, r - 1)]
                for w in slots:
                    if w not in seen:
                        seen.add(w)
                        if s.wall_fits(*w) and (not check or s.wall_legal(*w)):
                            moves.append(w)
    return moves


class Timeout(Exception):
    pass


class Searcher:
    """Negamax form of minimax, with optional alpha-beta pruning."""

    def __init__(self, prune=True, weights=WEIGHTS):
        self.prune, self.weights = prune, weights
        self.nodes, self.deadline = 0, None
        self.killers = {}              # ply -> move that caused a cutoff

    def search(self, s, depth, alpha, beta, ply=1):
        self.nodes += 1
        if self.deadline and time.perf_counter() > self.deadline:
            raise Timeout
        if s.winner() is not None:          # the previous player just won
            return -(WIN - ply)
        if depth == 0:
            return evaluate(s, self.weights)
        best = -float('inf')
        moves = candidate_moves(s, check=False)
        killer = self.killers.get(ply)
        if self.prune and killer in moves:
            moves.remove(killer)
            moves.insert(0, killer)
        for m in moves:
            child = s.play(m)
            # walls are validated lazily: pruned ones are never checked
            if m[0] != 'm' and (child.distance(0) is None or
                                child.distance(1) is None):
                continue
            score = -self.search(child, depth - 1, -beta, -alpha, ply + 1)
            best = max(best, score)
            if self.prune:
                alpha = max(alpha, score)
                if alpha >= beta:
                    self.killers[ply] = m
                    break
        return best

    def root(self, s, depth, moves):
        """Best move at a fixed depth (first of equal moves wins)."""
        best, best_move = -float('inf'), moves[0]
        for m in moves:
            alpha = best if self.prune else -float('inf')
            score = -self.search(s.play(m), depth - 1, -float('inf'), -alpha)
            if score > best:
                best, best_move = score, m
        return best_move, best


def shuffled_candidates(s):
    """Random order among walls so that equal games do not repeat."""
    moves = candidate_moves(s)
    walls = [m for m in moves if m[0] != 'm']
    random.shuffle(walls)
    pawns = [m for m in moves if m[0] == 'm']
    random.shuffle(pawns)
    pawns.sort(key=lambda m: s.distance(s.turn, m[1]))
    return pawns + walls


def random_ai(s):
    return random.choice(s.legal_moves())


def greedy_ai(s):
    moves = s.pawn_moves()
    if not moves:
        return random_ai(s)
    best = min(s.distance(s.turn, m[1]) for m in moves)
    return random.choice([m for m in moves if s.distance(s.turn, m[1]) == best])


def medium_ai(s, depth=3):
    return Searcher(prune=False).root(s, depth, shuffled_candidates(s))[0]


def hard_ai(s, limit=1.8, info=None):
    """Iterative deepening; keeps the best move of the last finished depth."""
    moves = shuffled_candidates(s) or s.legal_moves()
    searcher = Searcher()
    searcher.deadline = time.perf_counter() + limit
    best, reached = moves[0], 0
    try:
        for depth in range(1, 30):
            best, score = searcher.root(s, depth, moves)
            reached = depth
            moves.remove(best)            # move ordering for the next depth
            moves.insert(0, best)
            if abs(score) > WIN - 100:
                break
    except Timeout:
        pass
    if info is not None:
        info.update(depth=reached, nodes=searcher.nodes)
    return best


LEVELS = {'Easy': greedy_ai, 'Medium': medium_ai, 'Hard': hard_ai}
