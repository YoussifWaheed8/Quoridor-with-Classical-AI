"""Run: python test_rules.py"""
import random
from quoridor.game import State
from quoridor.ai import hard_ai

s = State()
assert len(s.legal_moves()) == 131
t = s.play(('h', 7, 4))
assert t.walls == (9, 10) and not t.wall_legal('h', 7, 3) and not t.wall_legal('v', 7, 4)
j = State()
j.pawns = (40, 31)                       # adjacent: straight jump
assert ('m', 22) in j.pawn_moves()
j._place('h', 2, 4)                      # wall behind: diagonal moves
assert {('m', 30), ('m', 32)} <= set(j.pawn_moves()) and ('m', 22) not in j.pawn_moves()
for seed in range(20):                   # the path rule always holds
    random.seed(seed)
    s = State()
    for _ in range(40):
        if s.winner() is not None:
            break
        s = s.play(random.choice(s.legal_moves()))
        assert s.distance(0) is not None and s.distance(1) is not None
assert hard_ai(State(), limit=0.5) in State().legal_moves()
print('All tests passed')
