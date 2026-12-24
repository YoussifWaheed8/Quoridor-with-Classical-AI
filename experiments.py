"""Run all experiments: python experiments.py [games] [hard_seconds]"""
import json
import os
import random
import sys
import time
from functools import partial

from quoridor import ai
from quoridor.game import State


def game(args):
    a, b, i, limit = args
    random.seed(i)
    players = {'Random': ai.random_ai, 'Easy': ai.greedy_ai,
               'Medium': ai.medium_ai, 'Hard': partial(ai.hard_ai, limit=limit)}
    order = (a, b) if i % 2 == 0 else (b, a)       # alternate sides
    s = State()
    for _ in range(300):
        if s.winner() is not None:
            return order[s.winner()]
        s = s.play(players[order[s.turn]](s))
    return 'Draw'


def positions(n=20):
    rng, out = random.Random(7), []
    while len(out) < n:
        s = State()
        for _ in range(rng.randrange(4, 24)):
            if rng.random() < 0.7:
                s = s.play(rng.choice(s.pawn_moves()))
            else:
                walls = [m for m in ai.candidate_moves(s) if m[0] != 'm']
                s = s.play(rng.choice(walls or s.pawn_moves()))
            if s.winner() is not None:
                break
        if s.winner() is None:
            out.append(s)
    return out


def main(games=50, limit=0.1):
    res = {'games': games, 'limit': limit, 'matches': []}
    log = 'docs/games.csv'          # finished games are kept, so a run resumes
    done = {}
    if os.path.exists(log):
        with open(log) as f:
            for line in f:
                a, b, i, winner = line.strip().split(',')
                done[a, b, int(i)] = winner
    for a, b in (('Medium', 'Easy'), ('Hard', 'Easy'), ('Hard', 'Medium'),
                 ('Hard', 'Random')):
        t = 5 * limit if b == 'Medium' else limit
        for i in range(games):
            if (a, b, i) not in done:
                done[a, b, i] = game((a, b, i, t))
                with open(log, 'a') as f:
                    f.write(f'{a},{b},{i},{done[a, b, i]}\n')
        out = [done[a, b, i] for i in range(games)]
        res['matches'].append([a, b, out.count(a), out.count(b),
                               out.count('Draw'), t])
        print(res['matches'][-1], flush=True)
    pos = positions()
    for name, prune in (('minimax', False), ('alphabeta', True)):
        total, start = 0, time.perf_counter()
        for s in pos:
            sr = ai.Searcher(prune)
            sr.root(s, 3, ai.candidate_moves(s))
            total += sr.nodes
        res[name] = [total / len(pos), (time.perf_counter() - start) / len(pos)]
    depths, times = [], []
    for s in pos:
        info, start = {}, time.perf_counter()
        ai.hard_ai(s, info=info)
        times.append(time.perf_counter() - start)
        depths.append(info['depth'])
    res['depth'] = [sum(depths) / len(depths), min(depths), max(depths), max(times)]
    for i, s in enumerate(positions(200)):           # weight sensitivity
        moves = ai.candidate_moves(s)
        low = ai.Searcher(weights=(1, 0.1, 0.5)).root(s, 2, moves)[0]
        high = ai.Searcher(weights=(1, 2.0, 0.5)).root(s, 2, moves)[0]
        if low != high:
            res['weights'] = {'position': i, 'pawns': s.pawns, 'walls': s.walls,
                              'turn': s.turn, 'h': s.h, 'v': s.v,
                              'low': low, 'high': high}
            break
    with open('docs/results.json', 'w') as f:
        json.dump(res, f, indent=1)
    print(json.dumps(res))


if __name__ == '__main__':
    args = sys.argv[1:]
    main(int(args[0]) if args else 50, float(args[1]) if len(args) > 1 else 0.1)
