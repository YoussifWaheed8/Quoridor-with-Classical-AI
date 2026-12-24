"""Quoridor rules. The board is size x size cells stored as bits (cell = row*size + col).

Standard 2-player game: size=9, 10 walls each.
  * Player 0 starts on the bottom row (row N-1) and aims for row 0.
  * Player 1 starts on the top row (row 0) and aims for row N-1.
4-player mode (bonus): default 5 walls each.
  * Player 2 starts on the left column (col 0) and aims for col N-1.
  * Player 3 starts on the right column (col N-1) and aims for col 0.
Custom board sizes (e.g. 5, 7, 9, 11) and wall counts are also supported.
"""
DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))   # N, S, W, E


def _board_constants(size):
    """Precomputed bitmasks for a size x size board."""
    all_mask = (1 << (size * size)) - 1
    row0 = (1 << size) - 1
    row_last = row0 << ((size - 1) * size)
    col0 = sum(1 << (r * size) for r in range(size))
    col_last = col0 << (size - 1)
    goals = (row0, row_last, col_last, col0)
    open_init = (
        all_mask & ~row0,
        all_mask >> size,
        all_mask & ~col0,
        all_mask & ~col_last,
    )
    return all_mask, goals, open_init


# Keep 9x9 module-level constants for backwards compatibility.
ALL, _GOALS9, _OPEN9 = _board_constants(9)
GOAL = (_GOALS9[0], _GOALS9[1])


def bits(*cells, size=9):
    return sum(1 << (r * size + c) for r, c in cells)


class State:
    """Position. open = 4 masks: cells that may step N, S, W, E."""

    def __init__(self, size=9, num_players=2, walls_per_player=None):
        if size < 3 or size % 2 == 0:
            raise ValueError('board size must be an odd integer >= 3')
        if num_players not in (2, 4):
            raise ValueError('num_players must be 2 or 4')
        if walls_per_player is None:
            walls_per_player = 10 if num_players == 2 else 5

        self.size = size
        self.num_players = num_players
        self.all_mask, all_goals, self.open = _board_constants(size)
        self.goals = all_goals[:num_players]

        mid = size // 2
        starts = (
            (size - 1) * size + mid,   # Player 0: South -> North
            mid,                       # Player 1: North -> South
            mid * size,                # Player 2: West  -> East
            mid * size + (size - 1),   # Player 3: East  -> West
        )
        self.pawns = starts[:num_players]
        self.walls = (walls_per_player,) * num_players
        self.h = self.v = 0            # (size-1)x(size-1) wall slots as bit sets
        self.turn = 0

    def copy(self):
        s = State.__new__(State)
        s.__dict__.update(self.__dict__)
        return s

    # ---------- path finding (BFS, expanded as a whole frontier) ----------
    def distance(self, player, start=None):
        """Shortest number of steps to the goal edge, or None if blocked."""
        n, s, w, e = self.open
        sz = self.size
        front = seen = 1 << (self.pawns[player] if start is None else start)
        goal, d = self.goals[player], 0
        while front:
            if front & goal:
                return d
            front = (((front & n) >> sz) | ((front & s) << sz) |
                     ((front & w) >> 1) | ((front & e) << 1)) & ~seen
            seen |= front
            d += 1
        return None

    def can_step(self, cell, d):
        return self.open[d] >> cell & 1

    def path_edges(self, player):
        """Edges (cell, direction) of one shortest path."""
        n, s, w, e = self.open
        sz, all_m = self.size, self.all_mask
        cell, edges = self.pawns[player], []
        layers, seen = [self.goals[player]], self.goals[player]
        while not seen >> cell & 1:          # one BFS backwards from the goal
            f = layers[-1]
            f = (((f << sz) & n) | ((f >> sz) & s) |
                 ((f << 1) & w) | ((f >> 1) & e)) & all_m & ~seen
            if not f:
                return []
            layers.append(f)
            seen |= f
        for layer in reversed(layers[:-1]):
            for d, (dr, dc) in enumerate(DIRS):
                nxt = cell + dr * sz + dc
                if self.can_step(cell, d) and layer >> nxt & 1:
                    edges.append((cell, d))
                    cell = nxt
                    break
        return edges

    # ---------- moves: ('m', cell) or ('h'|'v', row, col) ----------
    def pawn_moves(self):
        sz = self.size
        me = self.pawns[self.turn]
        others = set(self.pawns)
        others.remove(me)
        out = []
        for d, (dr, dc) in enumerate(DIRS):
            if not self.can_step(me, d):
                continue
            nxt = me + dr * sz + dc
            if nxt not in others:
                out.append(('m', nxt))
            else:
                jump = nxt + dr * sz + dc
                if self.can_step(nxt, d) and jump not in others:   # straight jump
                    out.append(('m', jump))
                else:                                              # diagonal around pawn
                    for p in ((2, 3) if d < 2 else (0, 1)):
                        if self.can_step(nxt, p):
                            diag = nxt + DIRS[p][0] * sz + DIRS[p][1]
                            if diag not in others:
                                out.append(('m', diag))
        return out

    def _place(self, kind, r, c):
        n, s, w, e = self.open
        sz, wg = self.size, self.size - 1
        if kind == 'h':
            top = (1 << (r * sz + c)) | (1 << (r * sz + c + 1))
            s &= ~top
            n &= ~(top << sz)
            self.h |= 1 << (r * wg + c)
        else:
            left = (1 << (r * sz + c)) | (1 << ((r + 1) * sz + c))
            e &= ~left
            w &= ~(left << 1)
            self.v |= 1 << (r * wg + c)
        self.open = (n, s, w, e)

    def wall_fits(self, kind, r, c):
        """Walls left, inside the board, no overlap and no crossing."""
        wg = self.size - 1
        if not (self.walls[self.turn] and 0 <= r < wg and 0 <= c < wg):
            return False
        i = r * wg + c
        if (self.h | self.v) >> i & 1:
            return False
        if kind == 'h':
            return not ((c > 0 and self.h >> (i - 1) & 1) or
                        (c < wg - 1 and self.h >> (i + 1) & 1))
        return not ((r > 0 and self.v >> (i - wg) & 1) or
                    (r < wg - 1 and self.v >> (i + wg) & 1))

    def wall_legal(self, kind, r, c):
        """wall_fits plus the path rule for all players."""
        if not self.wall_fits(kind, r, c):
            return False
        t = self.copy()
        t._place(kind, r, c)
        return all(t.distance(p) is not None for p in range(t.num_players))

    def legal_moves(self):
        wg = self.size - 1
        return self.pawn_moves() + [(k, r, c) for k in 'hv' for r in range(wg)
                                    for c in range(wg) if self.wall_legal(k, r, c)]

    def play(self, move):
        """Return the new state; the move must be legal."""
        t = self.copy()
        p = self.turn
        if move[0] == 'm':
            t.pawns = tuple(move[1] if i == p else x for i, x in enumerate(self.pawns))
        else:
            t._place(*move)
            t.walls = tuple(x - (i == p) for i, x in enumerate(self.walls))
        t.turn = (p + 1) % self.num_players
        return t

    def winner(self):
        for p in range(self.num_players):
            if self.goals[p] >> self.pawns[p] & 1:
                return p
        return None
