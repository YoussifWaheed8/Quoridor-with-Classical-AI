"""Experiments for the report (Section 3.5 of the project).

Usage (from the repository folder):
    python experiments.py matches  [--games 50] [--workers 7]
    python experiments.py pruning  [--positions 20] [--depth 3]
    python experiments.py weights
    python experiments.py all

Results are written to results/ as JSON, PNG charts and a summary.md.
"""
import argparse
import json
import os
import random
import time
from multiprocessing import Pool

from game import State
from ai import (AlphaBetaAI, GreedyAI, MinimaxAI, RandomAI, DEFAULT_WEIGHTS,
                distances)

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'results')
MAX_PLIES = 200          # a game longer than this is scored as a draw

MATCHUPS = [             # (A, B); Easy = Greedy
    ('easy', 'medium'),
    ('easy', 'hard'),
    ('medium', 'hard'),
    ('random', 'hard'),
]
NAMES = {'random': 'Random', 'easy': 'Easy (Greedy)',
         'medium': 'Medium (Minimax d3)', 'hard': 'Hard (AB+ID 2s)'}


def build(spec, seed):
    return {'random': lambda: RandomAI(seed),
            'easy': lambda: GreedyAI(seed),
            'medium': lambda: MinimaxAI(depth=3, seed=seed),
            'hard': lambda: AlphaBetaAI(time_limit=2.0, seed=seed)}[spec]()


# ----------------------------------------------------------------------
# Matches
# ----------------------------------------------------------------------
def play_game(task):
    """Play one game. task = (spec_a, spec_b, index). A is player 0 (moves
    first) on even indices and player 1 on odd ones, so sides alternate."""
    a, b, i = task
    seed = 1000 * i + 7
    specs = (a, b) if i % 2 == 0 else (b, a)
    players = [build(specs[0], seed), build(specs[1], seed + 1)]
    s = State()
    hard_depths, move_times = [], {a: [], b: []}
    plies = 0
    while s.winner() is None and plies < MAX_PLIES:
        p = players[s.turn]
        t = time.perf_counter()
        m = p.get_move(s)
        move_times[specs[s.turn]].append(time.perf_counter() - t)
        if isinstance(p, AlphaBetaAI):
            hard_depths.append(p.last_depth)
        s = s.play(m)
        plies += 1
    w = s.winner()
    return {'a': a, 'b': b, 'index': i, 'a_side': 0 if i % 2 == 0 else 1,
            'winner': None if w is None else specs[w], 'plies': plies,
            'hard_depths': hard_depths,
            'max_time': {k: max(v) if v else 0 for k, v in move_times.items()},
            'avg_time': {k: sum(v) / len(v) if v else 0
                         for k, v in move_times.items()}}


def run_matches(games, workers):
    tasks = [(a, b, i) for a, b in MATCHUPS for i in range(games)]
    results = []
    start = time.time()
    with Pool(workers) as pool:
        for k, r in enumerate(pool.imap_unordered(play_game, tasks), 1):
            results.append(r)
            print(f'[{k}/{len(tasks)}] {r["a"]} vs {r["b"]} #{r["index"]}: '
                  f'winner={r["winner"]} plies={r["plies"]} '
                  f'({time.time() - start:.0f}s)', flush=True)
            save('matches.json', results)
    summarize_matches(results)


def summarize_matches(results=None):
    if results is None:
        results = load('matches.json')
    rows, all_depths, max_hard = [], [], 0.0
    for a, b in MATCHUPS:
        rs = [r for r in results if r['a'] == a and r['b'] == b]
        if not rs:
            continue
        wa = sum(r['winner'] == a for r in rs)
        wb = sum(r['winner'] == b for r in rs)
        rows.append({'a': a, 'b': b, 'games': len(rs), 'a_wins': wa,
                     'b_wins': wb, 'draws': len(rs) - wa - wb,
                     'avg_plies': sum(r['plies'] for r in rs) / len(rs)})
        for r in rs:
            all_depths += r['hard_depths']
            max_hard = max(max_hard, r['max_time'].get('hard', 0))
    avg_depth = sum(all_depths) / len(all_depths) if all_depths else 0
    hist = {d: all_depths.count(d) for d in sorted(set(all_depths))}
    summary = {'rows': rows, 'hard_avg_depth': avg_depth,
               'hard_depth_histogram': hist, 'hard_max_move_time': max_hard}
    save('matches_summary.json', summary)

    lines = ['## Win rates (sides alternating)', '',
             '| Match (A vs B) | Games | A wins | B wins | Draws | A win % | B win % | Avg plies |',
             '|---|---|---|---|---|---|---|---|']
    for r in rows:
        lines.append(f'| {NAMES[r["a"]]} vs {NAMES[r["b"]]} | {r["games"]} | '
                     f'{r["a_wins"]} | {r["b_wins"]} | {r["draws"]} | '
                     f'{100 * r["a_wins"] / r["games"]:.0f}% | '
                     f'{100 * r["b_wins"] / r["games"]:.0f}% | {r["avg_plies"]:.1f} |')
    lines += ['', '## Iterative deepening', '',
              f'- Average depth reached by Hard: **{avg_depth:.2f}** '
              f'over {len(all_depths)} moves',
              f'- Depth histogram: {hist}',
              f'- Longest Hard move: {max_hard:.3f} s (limit 2.0 s)', '']
    write_md('matches.md', lines)
    chart_matches(rows, hist)
    print('\n'.join(lines))


def chart_matches(rows, hist):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(9, 4.5))
    labels = [f'{NAMES[r["a"]]}\nvs\n{NAMES[r["b"]]}' for r in rows]
    x = range(len(rows))
    pa = [100 * r['a_wins'] / r['games'] for r in rows]
    pb = [100 * r['b_wins'] / r['games'] for r in rows]
    pd = [100 * r['draws'] / r['games'] for r in rows]
    ax.bar(x, pa, label='A wins', color='#4c78a8')
    ax.bar(x, pb, bottom=pa, label='B wins', color='#f58518')
    ax.bar(x, pd, bottom=[i + j for i, j in zip(pa, pb)], label='Draws',
           color='#bab0ac')
    ax.set_xticks(list(x))
    ax.set_xticklabels(labels, fontsize=8)
    ax.set_ylabel('% of games')
    ax.set_title('Win rates (sides alternating)')
    ax.legend()
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, 'win_rates.png'), dpi=150)
    plt.close(fig)

    if hist:
        fig, ax = plt.subplots(figsize=(6, 3.5))
        ax.bar([str(k) for k in hist], list(hist.values()), color='#54a24b')
        ax.set_xlabel('Depth completed within 2 s')
        ax.set_ylabel('Moves')
        ax.set_title('Hard AI: iterative deepening depth')
        fig.tight_layout()
        fig.savefig(os.path.join(OUT, 'id_depth.png'), dpi=150)
        plt.close(fig)


# ----------------------------------------------------------------------
# Test positions (reproducible, mid-game)
# ----------------------------------------------------------------------
def test_positions(n, seed=2026):
    """Mid-game positions: greedy pawn moves mixed with random walls."""
    rng = random.Random(seed)
    out = []
    while len(out) < n:
        s = State()
        for _ in range(rng.randint(6, 24)):
            if rng.random() < 0.4 and s.walls[s.turn]:
                walls = [m for m in s.legal_moves() if m[0] != 'm']
                m = rng.choice(walls)
            else:
                m = GreedyAI(rng.random()).get_move(s)
            s = s.play(m)
            if s.winner() is not None:
                break
        if s.winner() is None and min(distances(s)) > 1:
            out.append(s)
    return out


# ----------------------------------------------------------------------
# Pruning: nodes with and without alpha-beta at the same depth
# ----------------------------------------------------------------------
def run_pruning(n, depth):
    variants = [
        ('Minimax (no pruning)', lambda: MinimaxAI(depth=depth, seed=0)),
        ('Alpha-beta', lambda: AlphaBetaAI(time_limit=None, depth=depth,
                                           ordering=False, use_tt=False, seed=0)),
        ('Alpha-beta + ordering', lambda: AlphaBetaAI(time_limit=None, depth=depth,
                                                      ordering=True, use_tt=False, seed=0)),
        ('Alpha-beta + ordering + TT', lambda: AlphaBetaAI(time_limit=None, depth=depth,
                                                           ordering=True, use_tt=True, seed=0)),
    ]
    data = {name: {'nodes': [], 'time': []} for name, _ in variants}
    for i, s in enumerate(test_positions(n)):
        msg = []
        for name, make in variants:
            ai = make()
            ai.get_move(s)
            data[name]['nodes'].append(ai.nodes)
            data[name]['time'].append(ai.last_time)
            msg.append(f'{ai.nodes}')
        print(f'position {i + 1}: ' + ' / '.join(msg), flush=True)
    save(f'pruning_d{depth}.json', {'depth': depth, 'positions': n, 'data': data})

    base = sum(data[variants[0][0]]['nodes']) / n
    lines = [f'## Pruning (depth {depth}, {n} positions)', '',
             '| Search | Avg nodes / move | Avg time (s) | Nodes vs minimax |',
             '|---|---|---|---|']
    for name, _ in variants:
        avg = sum(data[name]['nodes']) / n
        t = sum(data[name]['time']) / n
        lines.append(f'| {name} | {avg:,.0f} | {t:.3f} | {100 * avg / base:.1f}% |')
    write_md(f'pruning_d{depth}.md', lines)
    print('\n'.join(lines))

    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 4))
    names = [v[0] for v in variants]
    ax.bar(range(len(names)), [sum(data[k]['nodes']) / n for k in names],
           color=['#e45756', '#4c78a8', '#72b7b2', '#54a24b'])
    ax.set_xticks(range(len(names)))
    ax.set_xticklabels([k.replace(' + ', '\n+ ') for k in names], fontsize=8)
    ax.set_ylabel('Average nodes per move')
    ax.set_title(f'Nodes searched at depth {depth} ({n} positions)')
    fig.tight_layout()
    fig.savefig(os.path.join(OUT, f'pruning_d{depth}.png'), dpi=150)
    plt.close(fig)


# ----------------------------------------------------------------------
# Weight sensitivity: a position where changing a weight changes the move
# ----------------------------------------------------------------------
def run_weights():
    alt = dict(DEFAULT_WEIGHTS, walls=15)
    lines = ['## Weight sensitivity', '',
             f'Default weights: {DEFAULT_WEIGHTS}', f'Changed weights: {alt}', '']
    found = 0
    for i, s in enumerate(test_positions(60, seed=7)):
        m1 = MinimaxAI(depth=2, seed=0).get_move(s)
        m2 = MinimaxAI(depth=2, weights=alt, seed=0).get_move(s)
        if m1 != m2 and (m1[0] == 'm') != (m2[0] == 'm'):
            lines += [f'### Position {i}', '', '```', board_text(s), '```', '',
                      f'- Player to move: {s.turn}, walls left {s.walls}, '
                      f'distances {distances(s)}',
                      f'- Default weights choose: `{m1}`',
                      f'- walls=15 chooses: `{m2}`', '']
            found += 1
            if found == 3:
                break
    write_md('weights.md', lines)
    print('\n'.join(lines))


def board_text(s):
    """ASCII drawing: 0/1 pawns, '-' horizontal and '|' vertical walls."""
    rows = []
    for r in range(9):
        line = ''
        for c in range(9):
            cell = r * 9 + c
            line += '0' if s.pawns[0] == cell else '1' if s.pawns[1] == cell else '.'
            if c < 8:
                line += '|' if not s.can_step(cell, 3) else ' '
        rows.append(line)
        if r < 8:
            rows.append(' '.join('-' if not s.can_step(r * 9 + c, 1) else ' '
                                 for c in range(9)))
    return '\n'.join(rows)


# ----------------------------------------------------------------------
def save(name, obj):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), 'w') as f:
        json.dump(obj, f, indent=1)


def load(name):
    with open(os.path.join(OUT, name)) as f:
        return json.load(f)


def write_md(name, lines):
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, name), 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines) + '\n')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('what', choices=['matches', 'summary', 'pruning', 'weights', 'all'])
    ap.add_argument('--games', type=int, default=50)
    ap.add_argument('--workers', type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument('--positions', type=int, default=20)
    ap.add_argument('--depth', type=int, default=3)
    args = ap.parse_args()
    if args.what in ('pruning', 'all'):
        run_pruning(args.positions, args.depth)
    if args.what in ('weights', 'all'):
        run_weights()
    if args.what == 'summary':
        summarize_matches()
    if args.what in ('matches', 'all'):
        run_matches(args.games, args.workers)
