# Quoridor with Classical AI

A complete two-player implementation of the board game **Quoridor** for **CSE472s: Artificial Intelligence (Fall 2026)**, featuring a Tkinter graphical interface, BFS-based path-rule enforcement, and a classical-search computer opponent with three difficulty levels (**Easy**, **Medium**, and **Hard**).

## Demo Video

- **Demo Video Link:** https://youtu.be/rDgGsz50t7s

## Features

### Core Game & GUI
- Standard **9x9 board**, **2 players**, **10 walls** each, starting at the center of opposite base lines.
- Full movement rules: orthogonal steps, straight jumps over an adjacent opponent, and diagonal jumps when a wall or board edge blocks the straight jump.
- Wall placement rules: 2-square walls on grid grooves, no overlapping/crossing, and **BFS path-rule validation** ensuring both players always have a valid path to their goal row.
- Game modes: **Human vs Human**, **Human vs Computer** (with selectable side and AI level), and **Computer vs Computer**.
- Visual aids: valid pawn-move highlighting, live wall hover preview (green = legal, red = illegal), turn indicator, remaining wall counter, invalid move messages, winner banner, and game reset.

### Classical AI Levels
- **Easy (`GreedyAI`)**: Moves along its shortest BFS path to the goal (with `RandomAI` also included for strength benchmarking).
- **Medium (`MinimaxAI`)**: Plain Minimax search to a fixed depth of **3** using the hand-designed evaluation function.
- **Hard (`AlphaBetaAI`)**: Minimax with **Alpha-Beta Pruning**, **Iterative Deepening** (2-second time limit per move), **static evaluation move ordering**, and a **Transposition Table**.

### Bonus Features (All 5 Implemented)
- **Undo / Redo** (`Ctrl+Z` / `Ctrl+Y`) with full move history.
- **Save / Load** (`Ctrl+S` / `Ctrl+O`) to/from JSON files preserving full history, board size, player count, and mode settings.
- **4-Player Mode**: 4 pawns starting on the South, North, West, and East edges (default 5 walls each), full 4-player jumping rules and 4-player BFS path-rule validation, playable with any mix of Humans and AI levels.
- **Custom Board Sizes & Wall Counts**: Selectable directly in the GUI (`5x5`, `7x7`, `9x9`, `11x11` and `0–20` walls per player) with dynamic board scaling.
- **AI Innovations**: Transposition Table + static-evaluation move ordering benchmarked against plain Alpha-Beta and plain Minimax.

## Screenshots

### Human vs Computer (Hard)

![Human vs Computer (Hard)](screenshots/hvc_hard.png)

### Human vs Human

![Human vs Human](screenshots/hvh.png)

### Legal wall preview

![Legal wall preview](screenshots/legal_wall.png)

### Illegal wall prevention

![Illegal wall prevention](screenshots/invalid_wall.png)

### Jumping

![Jumping](screenshots/jump.png)

### Winner announcement

![Winner announcement](screenshots/winner.png)

### 4-player mode on 7x7

![4-player mode on 7x7](screenshots/four_player_7x7.png)

## Installation and Running

### Requirements
- **Python 3.10+** (standard library `tkinter` is included with Python on Windows/macOS; on Linux install `python3-tk`).
- Optional (only needed to regenerate experiment charts): `matplotlib` and `markdown` for rebuilding the PDF report.

```bash
pip install -r requirements.txt
```

### Run the Game
```bash
python main.py
```

### Run Unit Tests
```bash
python -m unittest -v
```

### Run Experiments
```bash
python experiments.py pruning --depth 3
python experiments.py pruning --depth 4
python experiments.py weights
python experiments.py matches --games 50
```

## Controls

| Action | Control |
|---|---|
| Move pawn | Click any highlighted green square |
| Preview wall | Hover the mouse over the groove between squares (green = legal, red = illegal) |
| Place wall | Left-click while hovering over a legal groove |
| New game / Reset | Click **New game / Reset** or press `Ctrl+N` |
| Undo / Redo | Click **Undo** / **Redo** or press `Ctrl+Z` / `Ctrl+Y` |
| Save / Load | Click **Save** / **Load** or press `Ctrl+S` / `Ctrl+O` |

## Project Structure

```text
Quoridor-with-Classical-AI/
├── game.py             # Bitboard game state, rules, jumps, wall legality & BFS pathfinding
├── ai.py               # Random, Greedy (Easy), Minimax (Medium), AlphaBeta+ID+TT (Hard)
├── main.py             # Tkinter GUI with background AI thread and controls
├── storage.py          # JSON save/load with full move history
├── test_quoridor.py    # 26 unit tests covering rules, AI, bonus modes, and storage
├── experiments.py      # Win-rate matches, pruning benchmarks, and weight sensitivity
├── docs/
│   ├── report.md       # Project report source
│   ├── build_report.py # Script to render report.pdf
│   └── report.pdf      # Final project report
├── results/            # Experiment JSON outputs, markdown summaries, and PNG charts
└── screenshots/        # GUI screenshots
```
