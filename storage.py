"""Saving and loading games (bonus feature) as JSON.

A saved file holds the whole move history (including board size and
player count), so undo/redo keeps working after a game is loaded.
"""
import json

from game import State


def state_to_dict(s):
    return {
        'size': s.size,
        'num_players': s.num_players,
        'pawns': list(s.pawns),
        'walls': list(s.walls),
        'h': s.h,
        'v': s.v,
        'turn': s.turn,
    }


def state_from_dict(d):
    """Rebuild a State: walls are re-placed so the move masks are correct."""
    size = d.get('size', 9)
    num_players = d.get('num_players', len(d['pawns']))
    wg = size - 1
    s = State(size=size, num_players=num_players)
    for i in range(wg * wg):
        if d['h'] >> i & 1:
            s._place('h', *divmod(i, wg))
        if d['v'] >> i & 1:
            s._place('v', *divmod(i, wg))
    s.pawns = tuple(d['pawns'])
    s.walls = tuple(d['walls'])
    s.turn = d['turn']
    return s


def save_game(path, history, index, settings):
    """history: list of States, index: position of the current state."""
    data = {'version': 2, 'settings': settings, 'index': index,
            'history': [state_to_dict(s) for s in history]}
    with open(path, 'w') as f:
        json.dump(data, f, indent=1)


def load_game(path):
    """Return (history, index, settings)."""
    with open(path) as f:
        data = json.load(f)
    history = [state_from_dict(d) for d in data['history']]
    return history, data['index'], data.get('settings', {})
