"""Computer players for Quoridor (classical search).

Levels required by the project:
    Easy   -> GreedyAI  (follows its shortest path; RandomAI is also provided)
    Medium -> MinimaxAI (plain minimax, fixed depth 3)
    Hard   -> AlphaBetaAI (alpha-beta + iterative deepening, 2 s per move,
                           move ordering and a transposition table)

Every player exposes the same interface:
    move = player.get_move(state)        # state is a game.State
A move is ('m', cell) or ('h'|'v', row, col), exactly as in game.py.

Search nodes carry the pair d = (distance of player 0, distance of player 1)
so a distance is never computed twice: the BFS that proves a wall legal
(path rule) is the same BFS that gives the evaluation its main feature.
"""
import random
import time

from game import GOAL

WIN = 100_000          # score of a won position (bigger than any heuristic)
INF = 10 ** 9

# Hand-designed evaluation weights (see evaluate() and the report).
DEFAULT_WEIGHTS = {
    'path': 10,      # per step of shortest-path difference
    'walls': 4,      # per wall left in hand (difference)
    'tempo': 5,      # bonus for being the side to move (= half a step)
    'progress': 1,   # per row advanced towards the goal (tie-breaker)
}


# ----------------------------------------------------------------------
# Helpers shared by all players
# ----------------------------------------------------------------------
def distances(state):
    """Shortest path length to the goal for every player."""
    return tuple(state.distance(p) for p in range(state.num_players))


def rows_advanced(state, player):
    """How many rows/columns the pawn has moved towards its goal edge."""
    sz = state.size
    r, c = divmod(state.pawns[player], sz)
    if player == 0:
        return (sz - 1) - r
    if player == 1:
        return r
    if player == 2:
        return c
    return (sz - 1) - c


def walls_cutting(edges, size=9):
    """Wall slots that would block at least one of the given path edges.

    An edge is (cell, direction) with direction 0..3 = N, S, W, E.
    A horizontal wall ('h', r, c) blocks the south side of cells (r, c) and
    (r, c+1); a vertical wall ('v', r, c) blocks the east side of cells
    (r, c) and (r+1, c). Every edge is therefore covered by two slots.
    """
    wg = size - 1
    slots = set()
    for cell, d in edges:
        r, c = divmod(cell, size)
        if d == 0:      # N: edge between (r-1, c) and (r, c)
            cand = (('h', r - 1, c - 1), ('h', r - 1, c))
        elif d == 1:    # S: edge between (r, c) and (r+1, c)
            cand = (('h', r, c - 1), ('h', r, c))
        elif d == 2:    # W: edge between (r, c-1) and (r, c)
            cand = (('v', r - 1, c - 1), ('v', r, c - 1))
        else:           # E: edge between (r, c) and (r, c+1)
            cand = (('v', r - 1, c), ('v', r, c))
        for k, wr, wc in cand:
            if 0 <= wr < wg and 0 <= wc < wg:
                slots.add((k, wr, wc))
    return slots


def children(state, d):
    """Candidate moves of the side to move as a list of (move, child, child_d).

    * All legal pawn moves (including jumps) are generated.
    * Only walls that cut the leading opponent's current shortest path are
      generated. A wall that misses that path cannot lengthen it, so for a
      distance-based evaluation it is never better than these candidates.
      This cuts the branching factor from ~130 to ~30-45.
    * Each child gets its exact distances. A wall can only change a
      player's distance if it cuts that player's shortest path, so we reuse
      the parent distance for any player whose path is untouched.
    Wall children where any player's distance is None break the path rule
    and are dropped, so every returned move is legal.
    """
    p = state.turn
    sz = state.size
    np = state.num_players
    out = []

    for move in state.pawn_moves():
        child = state.play(move)
        dp = child.distance(p)
        if np == 2:
            cd = (dp, d[1]) if p == 0 else (d[0], dp)
        else:
            cd = d[:p] + (dp,) + d[p + 1:]
        out.append((move, child, cd))

    if state.walls[p]:
        if np == 2:
            q = 1 - p
            my_path = walls_cutting(state.path_edges(p), sz)
            for wall in sorted(walls_cutting(state.path_edges(q), sz)):
                if not state.wall_fits(*wall):
                    continue
                child = state.play(wall)
                dq = child.distance(q)
                if dq is None:
                    continue
                dp = child.distance(p) if wall in my_path else d[p]
                if dp is None:
                    continue
                out.append((wall, child, (dp, dq) if p == 0 else (dq, dp)))
        else:
            # 4-player: target walls that cut the closest opponent(s) to goal.
            paths = [walls_cutting(state.path_edges(k), sz) for k in range(np)]
            best_opp_d = min(d[k] for k in range(np) if k != p)
            targets = set()
            for k in range(np):
                if k != p and d[k] == best_opp_d:
                    targets |= paths[k]
            for wall in sorted(targets):
                if not state.wall_fits(*wall):
                    continue
                child = state.play(wall)
                cd = list(d)
                ok = True
                for k in range(np):
                    if wall in paths[k]:
                        dk = child.distance(k)
                        if dk is None:
                            ok = False
                            break
                        cd[k] = dk
                if ok:
                    out.append((wall, child, tuple(cd)))
    return out


def evaluate(state, d, me, w=DEFAULT_WEIGHTS):
    """Static score of a position from the point of view of player `me`.

    In 4-player mode, `opp` is the opponent closest to their goal (paranoid
    evaluation: the most urgent threat).

    Features (positive = good for `me`):
      path     : opponent distance - my distance. The race to the goal is
                 the essence of Quoridor, so this is the dominant term.
      walls    : my walls - opponent walls. A wall in hand is future
                 potential to slow the opponent down; spending one must gain
                 at least walls/path (~0.4) steps to be worth it.
      tempo    : +1 if it is my turn, -1 otherwise. With equal distances the
                 side to move arrives first, worth about half a step; this
                 also smooths the odd/even depth effect of minimax.
      progress : rows advanced by me - rows advanced by opponent. A small
                 tie-breaker that prefers forward moves over sideways ones.
    """
    if state.num_players == 2:
        opp = 1 - me
    else:
        opp = min((k for k in range(state.num_players) if k != me),
                  key=lambda k: d[k])
    if d[me] == 0:
        return WIN
    if d[opp] == 0:
        return -WIN
    return (w['path'] * (d[opp] - d[me])
            + w['walls'] * (state.walls[me] - state.walls[opp])
            + w['tempo'] * (1 if state.turn == me else -1)
            + w['progress'] * (rows_advanced(state, me) - rows_advanced(state, opp)))


def terminal_score(d, me, depth_left):
    """Win/loss score, preferring quick wins and slow losses; else None."""
    if d[me] == 0:
        return WIN + depth_left
    if any(d[k] == 0 for k in range(len(d)) if k != me):
        return -WIN - depth_left
    return None


# ----------------------------------------------------------------------
# Easy level
# ----------------------------------------------------------------------
class RandomAI:
    """Plays a uniformly random legal move (pawn move or wall)."""
    name = 'Random'

    def __init__(self, seed=None):
        self.rng = random.Random(seed)

    def get_move(self, state):
        return self.rng.choice(state.legal_moves())


class GreedyAI:
    """Always moves the pawn to the neighbour closest to the goal.

    Never places walls. Ties are broken randomly so games vary.
    """
    name = 'Greedy'

    def __init__(self, seed=None):
        self.rng = random.Random(seed)

    def get_move(self, state):
        p = state.turn
        scored = [(state.play(m).distance(p), m) for m in state.pawn_moves()]
        best = min(s for s, _ in scored)
        return self.rng.choice([m for s, m in scored if s == best])


# ----------------------------------------------------------------------
# Medium level: plain minimax
# ----------------------------------------------------------------------
class MinimaxAI:
    """Minimax with a fixed depth and no pruning."""
    name = 'Minimax'

    def __init__(self, depth=3, weights=None, seed=None):
        self.depth = depth
        self.w = weights or DEFAULT_WEIGHTS
        self.rng = random.Random(seed)
        self.nodes = 0          # statistics of the last get_move call
        self.last_time = 0.0
        self.last_value = 0

    def get_move(self, state):
        start = time.perf_counter()
        self.nodes = 0
        self.me = state.turn
        d = distances(state)
        best_val, best_moves = -INF, []
        for move, child, cd in children(state, d):
            val = self._minimax(child, cd, self.depth - 1)
            if val > best_val:
                best_val, best_moves = val, [move]
            elif val == best_val:
                best_moves.append(move)
        self.last_time = time.perf_counter() - start
        self.last_value = best_val
        return self.rng.choice(best_moves)

    def _minimax(self, state, d, depth):
        self.nodes += 1
        t = terminal_score(d, self.me, depth)
        if t is not None:
            return t
        if depth == 0:
            return evaluate(state, d, self.me, self.w)
        values = [self._minimax(c, cd, depth - 1) for _, c, cd in children(state, d)]
        return max(values) if state.turn == self.me else min(values)


# ----------------------------------------------------------------------
# Hard level: alpha-beta + iterative deepening + move ordering + TT
# ----------------------------------------------------------------------
class SearchTimeout(Exception):
    """Raised inside the search when the time budget is used up."""


EXACT, LOWER, UPPER = 0, 1, 2      # transposition-table bound types


class AlphaBetaAI:
    """Minimax with alpha-beta pruning.

    With time_limit set it runs iterative deepening (depth 1, 2, 3, ...)
    and returns the best move of the deepest completed iteration, so a
    legal move is always ready before the deadline. With time_limit=None
    and a fixed `depth` it is a plain fixed-depth alpha-beta (used in the
    pruning experiment).
    """
    name = 'AlphaBeta'

    def __init__(self, time_limit=2.0, depth=None, weights=None,
                 ordering=True, use_tt=True, seed=None, safety=0.15):
        self.time_limit = time_limit
        self.max_depth = depth or 64
        self.w = weights or DEFAULT_WEIGHTS
        self.ordering = ordering
        self.use_tt = use_tt
        self.safety = safety          # seconds kept free for overhead
        self.rng = random.Random(seed)
        self.nodes = 0                # statistics of the last get_move call
        self.last_depth = 0
        self.last_time = 0.0
        self.last_value = 0

    # ---------------- public ----------------
    def get_move(self, state):
        start = time.perf_counter()
        self.deadline = (start + self.time_limit - self.safety
                         if self.time_limit else None)
        self.me = state.turn
        self.nodes = 0
        self.tt = {}
        d = distances(state)

        root = children(state, d)
        self.rng.shuffle(root)                 # random tie-breaking
        best_move = self._order(root, True)[0][0]   # fallback: best by eval
        self.last_depth = 0
        self.last_value = 0

        # Iterative deepening only when there is a clock; a fixed-depth
        # search goes straight to max_depth.
        first = 1 if self.deadline else self.max_depth
        if len(root) > 1:
            for depth in range(first, self.max_depth + 1):
                try:
                    value, move = self._root(root, depth, best_move)
                except SearchTimeout:
                    # The previous best is searched first, so a move that
                    # beat it before the timeout is still trustworthy.
                    if self.partial is not None:
                        best_move = self.partial
                    break
                best_move, self.last_value, self.last_depth = move, value, depth
                if abs(value) >= WIN:          # forced win/loss found
                    break
        self.last_time = time.perf_counter() - start
        return best_move

    # ---------------- search ----------------
    def _root(self, root, depth, prev_best):
        """Search every root move to `depth`; previous best goes first."""
        if self.ordering:
            root = self._order(root, True)
            root.sort(key=lambda x: x[0] != prev_best)   # stable: PV first
        alpha, best_move = -INF, root[0][0]
        self.partial = None
        for move, child, cd in root:
            val = self._alphabeta(child, cd, depth - 1, alpha, INF)
            if val > alpha:
                alpha, best_move = val, move
                self.partial = move
        return alpha, best_move

    def _alphabeta(self, state, d, depth, alpha, beta):
        self.nodes += 1
        if self.deadline and time.perf_counter() > self.deadline:
            raise SearchTimeout
        t = terminal_score(d, self.me, depth)
        if t is not None:
            return t
        if depth == 0:
            return evaluate(state, d, self.me, self.w)

        # Transposition table: reuse results of positions already searched
        # (the same position is reached by many move orders).
        key = tt_move = None
        if self.use_tt:
            key = (state.pawns, state.h, state.v, state.walls, state.turn)
            hit = self.tt.get(key)
            if hit:
                h_depth, h_val, h_flag, tt_move = hit
                if h_depth >= depth:
                    if h_flag == EXACT:
                        return h_val
                    if h_flag == LOWER:
                        alpha = max(alpha, h_val)
                    else:
                        beta = min(beta, h_val)
                    if alpha >= beta:
                        return h_val

        maximizing = state.turn == self.me
        kids = children(state, d)
        if self.ordering:
            kids = self._order(kids, maximizing, tt_move)

        a0, b0 = alpha, beta
        best_move = None
        if maximizing:
            value = -INF
            for move, child, cd in kids:
                v = self._alphabeta(child, cd, depth - 1, alpha, beta)
                if v > value:
                    value, best_move = v, move
                alpha = max(alpha, value)
                if alpha >= beta:
                    break                       # beta cut-off
        else:
            value = INF
            for move, child, cd in kids:
                v = self._alphabeta(child, cd, depth - 1, alpha, beta)
                if v < value:
                    value, best_move = v, move
                beta = min(beta, value)
                if alpha >= beta:
                    break                       # alpha cut-off

        if self.use_tt:
            flag = UPPER if value <= a0 else LOWER if value >= b0 else EXACT
            self.tt[key] = (depth, value, flag, best_move)
        return value

    def _order(self, kids, maximizing, first=None):
        """Move ordering: TT move first, then by static evaluation.

        The children's distances are already known, so scoring them costs
        almost nothing and makes cut-offs happen much earlier.
        """
        kids = sorted(kids, key=lambda x: evaluate(x[1], x[2], self.me, self.w),
                      reverse=maximizing)
        if first is not None:
            kids.sort(key=lambda x: x[0] != first)
        return kids


# ----------------------------------------------------------------------
# Factory used by the GUI / main program
# ----------------------------------------------------------------------
LEVELS = ('easy', 'medium', 'hard')


def make_ai(level, seed=None):
    """Return the computer player for 'easy', 'medium' or 'hard'."""
    level = level.lower()
    if level == 'easy':
        return GreedyAI(seed=seed)
    if level == 'medium':
        return MinimaxAI(depth=3, seed=seed)
    if level == 'hard':
        return AlphaBetaAI(time_limit=2.0, seed=seed)
    if level == 'random':
        return RandomAI(seed=seed)
    raise ValueError(f'unknown AI level: {level}')
