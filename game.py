"""Quoridor rules. The board is 81 cells stored as bits (cell = row*9 + col).
Player 0 starts on row 8 and aims for row 0; player 1 does the opposite."""
ALL = (1 << 81) - 1
GOAL = (0x1FF, 0x1FF << 72)
DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))   # N, S, W, E


def bits(*cells):
    return sum(1 << (r * 9 + c) for r, c in cells)


class State:
    """Position. open = 4 masks: cells that may step N, S, W, E."""

    def __init__(self):
        self.pawns = (76, 4)
        self.walls = (10, 10)
        self.h = self.v = 0              # 8x8 wall slots as bit sets
        self.turn = 0
        self.open = (
            ALL & ~0x1FF, ALL >> 9,
            ALL & ~bits(*[(r, 0) for r in range(9)]),
            ALL & ~bits(*[(r, 8) for r in range(9)]))

    def copy(self):
        s = State.__new__(State)
        s.__dict__.update(self.__dict__)
        return s

    # ---------- path finding (BFS, expanded as a whole frontier) ----------
    def distance(self, player, start=None):
        """Shortest number of steps to the goal row, or None if blocked."""
        n, s, w, e = self.open
        front = seen = 1 << (self.pawns[player] if start is None else start)
        goal, d = GOAL[player], 0
        while front:
            if front & goal:
                return d
            front = (((front & n) >> 9) | ((front & s) << 9) |
                     ((front & w) >> 1) | ((front & e) << 1)) & ~seen
            seen |= front
            d += 1
        return None

    def can_step(self, cell, d):
        return self.open[d] >> cell & 1

    def path_edges(self, player):
        """Edges (cell, direction) of one shortest path."""
        n, s, w, e = self.open
        cell, edges = self.pawns[player], []
        layers, seen = [GOAL[player]], GOAL[player]
        while not seen >> cell & 1:          # one BFS backwards from the goal
            f = layers[-1]
            f = (((f << 9) & n) | ((f >> 9) & s) |
                 ((f << 1) & w) | ((f >> 1) & e)) & ALL & ~seen
            if not f:
                return []
            layers.append(f)
            seen |= f
        for layer in reversed(layers[:-1]):
            for d, (dr, dc) in enumerate(DIRS):
                nxt = cell + dr * 9 + dc
                if self.can_step(cell, d) and layer >> nxt & 1:
                    edges.append((cell, d))
                    cell = nxt
                    break
        return edges

    # ---------- moves: ('m', cell) or ('h'|'v', row, col) ----------
    def pawn_moves(self):
        me, opp = self.pawns[self.turn], self.pawns[1 - self.turn]
        out = []
        for d, (dr, dc) in enumerate(DIRS):
            if not self.can_step(me, d):
                continue
            nxt = me + dr * 9 + dc
            if nxt != opp:
                out.append(('m', nxt))
            elif self.can_step(opp, d):              # straight jump
                out.append(('m', opp + dr * 9 + dc))
            else:                                    # diagonal around opponent
                for p in ((2, 3) if d < 2 else (0, 1)):
                    if self.can_step(opp, p):
                        out.append(('m', opp + DIRS[p][0] * 9 + DIRS[p][1]))
        return out

    def _place(self, kind, r, c):
        n, s, w, e = self.open
        if kind == 'h':
            top = bits((r, c), (r, c + 1))
            s &= ~top
            n &= ~(top << 9)
            self.h |= 1 << (r * 8 + c)
        else:
            left = bits((r, c), (r + 1, c))
            e &= ~left
            w &= ~(left << 1)
            self.v |= 1 << (r * 8 + c)
        self.open = (n, s, w, e)

    def wall_fits(self, kind, r, c):
        """Walls left, inside the board, no overlap and no crossing."""
        if not (self.walls[self.turn] and 0 <= r < 8 and 0 <= c < 8):
            return False
        i = r * 8 + c
        if (self.h | self.v) >> i & 1:
            return False
        if kind == 'h':
            return not ((c > 0 and self.h >> (i - 1) & 1) or
                        (c < 7 and self.h >> (i + 1) & 1))
        return not ((r > 0 and self.v >> (i - 8) & 1) or
                    (r < 7 and self.v >> (i + 8) & 1))

    def wall_legal(self, kind, r, c):
        """wall_fits plus the path rule for both players."""
        if not self.wall_fits(kind, r, c):
            return False
        t = self.copy()
        t._place(kind, r, c)
        return t.distance(0) is not None and t.distance(1) is not None

    def legal_moves(self):
        return self.pawn_moves() + [(k, r, c) for k in 'hv' for r in range(8)
                                    for c in range(8) if self.wall_legal(k, r, c)]

    def play(self, move):
        """Return the new state; the move must be legal."""
        t = self.copy()
        p = self.turn
        if move[0] == 'm':
            t.pawns = tuple(move[1] if i == p else x for i, x in enumerate(self.pawns))
        else:
            t._place(*move)
            t.walls = tuple(x - (i == p) for i, x in enumerate(self.walls))
        t.turn = 1 - p
        return t

    def winner(self):
        for p in (0, 1):
            if GOAL[p] >> self.pawns[p] & 1:
                return p
        return None
