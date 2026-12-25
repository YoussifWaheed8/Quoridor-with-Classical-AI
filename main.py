"""Quoridor - graphical interface (Tkinter, no extra packages needed).

Run:  python main.py

Controls
    * Click a highlighted square to move your pawn (jumps included).
    * Hover the groove between squares to preview a wall
      (green = legal, red = illegal) and click to place it.
    * Ctrl+N new game, Ctrl+Z undo, Ctrl+Y redo, Ctrl+S save, Ctrl+O load.

Bonus features included in the GUI:
    * 2-player and 4-player modes
    * Custom board sizes (5x5, 7x7, 9x9, 11x11) and wall counts (0-20)
    * Undo / Redo and Save / Load (JSON)

The window only draws and handles input: the rules live in game.py and
the computer players in ai.py. The AI thinks in a background thread so
the window never freezes.
"""
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from game import State
from ai import AlphaBetaAI, MinimaxAI, make_ai
from storage import load_game, save_game

# ---------------- geometry and colours ----------------
MARGIN = 26
BOARD_TARGET = 582       # keeps 9x9 at CELL=54, GAP=12 (9*54 + 8*12 = 582)
CANVAS_SIZE = BOARD_TARGET + 2 * MARGIN

BG = '#2b2118'
CELL_COLOR = '#d9b98b'
WALL_COLOR = '#f2a541'
PLAYER_COLORS = ('#d1495b', '#2e86ab', '#2a9d8f', '#9b5de5')
GOAL_TINT = ('#e6a3a8', '#9cc7dc', '#9ad5cd', '#cbb2ee')
HIGHLIGHT = '#8fd694'
PREVIEW_OK, PREVIEW_BAD = '#3fa34d', '#c0392b'
PLAYER_NAMES = ('Player 1 (red)', 'Player 2 (blue)',
                'Player 3 (teal)', 'Player 4 (purple)')

MODES = ('Human vs Human', 'Human vs Computer', 'Computer vs Computer')
LEVELS = ('Easy', 'Medium', 'Hard')
BOARD_SIZES = ('5x5', '7x7', '9x9', '11x11')
PLAYER_COUNTS = ('2 Players', '4 Players')


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


class QuoridorApp:
    def __init__(self, root):
        self.root = root
        root.title('Quoridor - CSE472s')
        root.configure(bg=BG)
        root.resizable(False, False)

        self.mode = tk.StringVar(value=MODES[1])
        self.num_players_var = tk.StringVar(value='2 Players')
        self.board_size_var = tk.StringVar(value='9x9')
        self.walls_var = tk.IntVar(value=10)
        self.level = tk.StringVar(value='Hard')
        self.level2 = tk.StringVar(value='Medium')
        self.human_side = tk.StringVar(value='Player 1 (moves first)')

        self.canvas = tk.Canvas(root, width=CANVAS_SIZE, height=CANVAS_SIZE,
                                bg=BG, highlightthickness=0)
        self.canvas.grid(row=0, column=0, padx=10, pady=10)
        self._build_panel()

        self.canvas.bind('<Motion>', self.on_motion)
        self.canvas.bind('<Leave>', lambda e: self.set_preview(None))
        self.canvas.bind('<Button-1>', self.on_click)
        root.bind('<Control-n>', lambda e: self.new_game())
        root.bind('<Control-z>', lambda e: self.undo())
        root.bind('<Control-y>', lambda e: self.redo())
        root.bind('<Control-s>', lambda e: self.save())
        root.bind('<Control-o>', lambda e: self.load())

        self.results = queue.Queue()     # moves coming back from the AI thread
        self.game_id = 0                 # invalidates answers from old games
        self.thinking = False
        self.preview = None
        self.new_game()
        self.root.after(50, self.poll_ai)

    # ------------------------------------------------------------------
    # Dynamic board geometry (adapts to 5x5, 7x7, 9x9, 11x11)
    # ------------------------------------------------------------------
    def _geom(self):
        n = self.state.size
        gap = 12 if n <= 9 else 10
        cell = (BOARD_TARGET - (n - 1) * gap) // n
        pitch = cell + gap
        board = n * cell + (n - 1) * gap
        margin = (CANVAS_SIZE - board) // 2
        return n, cell, gap, pitch, board, margin

    def cell_xy(self, r, c):
        _, _, _, pitch, _, margin = self._geom()
        return margin + c * pitch, margin + r * pitch

    # ------------------------------------------------------------------
    # Side panel
    # ------------------------------------------------------------------
    def _build_panel(self):
        style = ttk.Style()
        style.configure('Panel.TFrame', background=BG)
        style.configure('Panel.TLabel', background=BG, foreground='white',
                        font=('Segoe UI', 9))
        style.configure('Title.TLabel', background=BG, foreground='white',
                        font=('Segoe UI', 16, 'bold'))
        style.configure('Panel.TRadiobutton', background=BG, foreground='white',
                        font=('Segoe UI', 9))

        p = ttk.Frame(self.root, style='Panel.TFrame', padding=10)
        p.grid(row=0, column=1, sticky='ns', pady=6)
        ttk.Label(p, text='QUORIDOR', style='Title.TLabel').pack(anchor='w')

        ttk.Label(p, text='Game mode', style='Panel.TLabel').pack(anchor='w', pady=(6, 0))
        for m in MODES:
            ttk.Radiobutton(p, text=m, value=m, variable=self.mode,
                            style='Panel.TRadiobutton',
                            command=self._update_controls).pack(anchor='w')

        # Bonus controls: Players (2 / 4), Board size, Walls per player
        cfg = ttk.Frame(p, style='Panel.TFrame')
        cfg.pack(fill='x', pady=(6, 0))
        ttk.Label(cfg, text='Players', style='Panel.TLabel').grid(row=0, column=0, sticky='w')
        ttk.Label(cfg, text='Board', style='Panel.TLabel').grid(row=0, column=1, sticky='w', padx=(6, 0))
        ttk.Label(cfg, text='Walls', style='Panel.TLabel').grid(row=0, column=2, sticky='w', padx=(6, 0))

        self.players_box = ttk.Combobox(cfg, values=PLAYER_COUNTS,
                                        textvariable=self.num_players_var,
                                        state='readonly', width=10)
        self.players_box.grid(row=1, column=0, sticky='w')
        self.players_box.bind('<<ComboboxSelected>>', self._on_players_changed)

        self.size_box = ttk.Combobox(cfg, values=BOARD_SIZES,
                                     textvariable=self.board_size_var,
                                     state='readonly', width=6)
        self.size_box.grid(row=1, column=1, sticky='w', padx=(6, 0))

        self.walls_spin = ttk.Spinbox(cfg, from_=0, to=20,
                                      textvariable=self.walls_var, width=4)
        self.walls_spin.grid(row=1, column=2, sticky='w', padx=(6, 0))

        self.level_label = ttk.Label(p, text='AI level', style='Panel.TLabel')
        self.level_label.pack(anchor='w', pady=(6, 0))
        self.level_box = ttk.Combobox(p, values=LEVELS, textvariable=self.level,
                                      state='readonly', width=26)
        self.level_box.pack(anchor='w')

        self.level2_label = ttk.Label(p, text='Other AI level', style='Panel.TLabel')
        self.level2_box = ttk.Combobox(p, values=LEVELS, textvariable=self.level2,
                                       state='readonly', width=26)
        self.side_label = ttk.Label(p, text='Human plays as', style='Panel.TLabel')
        self.side_box = ttk.Combobox(
            p, values=('Player 1 (moves first)', 'Player 2'),
            textvariable=self.human_side, state='readonly', width=26)
        self.level2_label.pack(anchor='w', pady=(4, 0))
        self.level2_box.pack(anchor='w')
        self.side_label.pack(anchor='w', pady=(4, 0))
        self.side_box.pack(anchor='w')

        ttk.Button(p, text='New game / Reset  (Ctrl+N)',
                   command=self.new_game).pack(fill='x', pady=(8, 2))
        row = ttk.Frame(p, style='Panel.TFrame')
        row.pack(fill='x')
        ttk.Button(row, text='Undo', command=self.undo).pack(side='left', expand=True, fill='x')
        ttk.Button(row, text='Redo', command=self.redo).pack(side='left', expand=True, fill='x')
        row = ttk.Frame(p, style='Panel.TFrame')
        row.pack(fill='x', pady=2)
        ttk.Button(row, text='Save', command=self.save).pack(side='left', expand=True, fill='x')
        ttk.Button(row, text='Load', command=self.load).pack(side='left', expand=True, fill='x')

        self.turn_canvas = tk.Canvas(p, width=290, height=140, bg=BG, highlightthickness=0)
        self.turn_canvas.pack(pady=(8, 2))
        self.status = tk.Label(p, text='', bg=BG, fg='#f4d35e', wraplength=290,
                               justify='left', font=('Segoe UI', 10, 'bold'))
        self.status.pack(anchor='w', pady=2)
        self.ai_info = tk.Label(p, text='', bg=BG, fg='#bbbbbb', wraplength=290,
                                justify='left', font=('Consolas', 8))
        self.ai_info.pack(anchor='w', pady=2)
        tk.Label(p, text='Click a green square to move.\n'
                         'Hover a groove to preview a wall, click to place.',
                 bg=BG, fg='#888888', justify='left',
                 font=('Segoe UI', 8)).pack(anchor='w', side='bottom')
        self._update_controls()

    def _on_players_changed(self, _event=None):
        np = 4 if self.num_players_var.get().startswith('4') else 2
        self.walls_var.set(5 if np == 4 else 10)
        self._update_controls()

    def _update_controls(self):
        """Show only the options that matter for the chosen mode."""
        mode = self.mode.get()
        np = 4 if self.num_players_var.get().startswith('4') else 2
        ai = 'readonly' if mode != MODES[0] else 'disabled'
        self.level_box.configure(state=ai)
        self.side_box.configure(state='readonly' if mode == MODES[1] else 'disabled')
        self.level2_box.configure(state='readonly' if mode == MODES[2] else 'disabled')
        self.level_label.configure(
            text='AI level (Player 1)' if mode == MODES[2] else 'AI level')
        self.level2_label.configure(
            text='AI level (Players 2-4)' if np == 4 else 'Second AI level (Player 2)')

    # ------------------------------------------------------------------
    # Game flow
    # ------------------------------------------------------------------
    def _selected_board_params(self):
        size = int(self.board_size_var.get().split('x')[0])
        np = 4 if self.num_players_var.get().startswith('4') else 2
        try:
            walls = clamp(int(self.walls_var.get()), 0, 20)
        except (tk.TclError, ValueError):
            walls = 10 if np == 2 else 5
            self.walls_var.set(walls)
        return size, np, walls

    def new_game(self):
        self.game_id += 1
        self.thinking = False
        size, np, walls = self._selected_board_params()
        self.history, self.index = [State(size=size, num_players=np,
                                          walls_per_player=walls)], 0
        self.configure_players()
        self.message = ''
        self.ai_info.configure(text='')
        self.after_move()

    def configure_players(self):
        """self.players[p] is None for a human or an AI object."""
        mode = self.mode.get()
        np = self.state.num_players
        if mode == MODES[0]:
            self.players = [None] * np
            self.levels = [None] * np
        elif mode == MODES[1]:
            human = 0 if self.human_side.get().startswith('Player 1') else 1
            lvl = self.level.get()
            self.players = [None if i == human else make_ai(lvl) for i in range(np)]
            self.levels = [None if i == human else lvl for i in range(np)]
        else:
            l1, l2 = self.level.get(), self.level2.get()
            self.players = [make_ai(l1)] + [make_ai(l2) for _ in range(np - 1)]
            self.levels = [l1] + [l2] * (np - 1)

    @property
    def state(self):
        return self.history[self.index]

    def human_turn(self):
        return (self.state.winner() is None and not self.thinking
                and self.players[self.state.turn] is None)

    def apply(self, move):
        """Play a legal move and record it (drops the redo branch)."""
        self.history = self.history[:self.index + 1] + [self.state.play(move)]
        self.index += 1
        self.message = ''
        self.after_move()

    def after_move(self):
        self.set_preview(None, redraw=False)
        self.redraw()
        if self.state.winner() is None and self.players[self.state.turn] is not None:
            self.start_ai()

    # ------------------------------------------------------------------
    # AI in a background thread
    # ------------------------------------------------------------------
    def start_ai(self):
        self.thinking = True
        self.redraw()
        ai, state, gid = self.players[self.state.turn], self.state, self.game_id

        def work():
            move = ai.get_move(state)
            self.results.put((gid, state, move, ai))

        threading.Thread(target=work, daemon=True).start()

    def poll_ai(self):
        try:
            while True:
                gid, state, move, ai = self.results.get_nowait()
                # ignore answers for a game that was reset/undone meanwhile
                if gid == self.game_id and state is self.state:
                    self.thinking = False
                    self.show_ai_info(ai)
                    self.apply(move)
        except queue.Empty:
            pass
        self.root.after(50, self.poll_ai)

    def show_ai_info(self, ai):
        if isinstance(ai, AlphaBetaAI):
            txt = (f'Hard AI: depth {ai.last_depth}, {ai.nodes:,} nodes, '
                   f'{ai.last_time:.2f} s, eval {ai.last_value}')
        elif isinstance(ai, MinimaxAI):
            txt = (f'Medium AI: depth {ai.depth}, {ai.nodes:,} nodes, '
                   f'{ai.last_time:.2f} s, eval {ai.last_value}')
        else:
            txt = f'{ai.name} AI moved.'
        self.ai_info.configure(text=txt)

    # ------------------------------------------------------------------
    # Undo / redo / save / load (bonus)
    # ------------------------------------------------------------------
    def _step_back_target(self):
        """In Human vs Computer, undo back to the human's previous turn."""
        i = self.index - 1
        if self.mode.get() == MODES[1]:
            while i > 0 and self.players[self.history[i].turn] is not None:
                i -= 1
        return i

    def undo(self):
        if self.index == 0:
            return
        self.game_id += 1          # cancel a thinking AI
        self.thinking = False
        self.index = max(0, self._step_back_target())
        self.message = 'Move undone.'
        self.after_move()

    def redo(self):
        if self.index >= len(self.history) - 1:
            return
        self.game_id += 1
        self.thinking = False
        self.index += 1
        if self.mode.get() == MODES[1]:
            while (self.index < len(self.history) - 1
                   and self.players[self.state.turn] is not None):
                self.index += 1
        self.message = 'Move redone.'
        self.after_move()

    def save(self):
        path = filedialog.asksaveasfilename(defaultextension='.json',
                                            filetypes=[('Quoridor game', '*.json')])
        if not path:
            return
        settings = {
            'mode': self.mode.get(),
            'num_players': self.num_players_var.get(),
            'board_size': self.board_size_var.get(),
            'walls': self.walls_var.get(),
            'level': self.level.get(),
            'level2': self.level2.get(),
            'human_side': self.human_side.get(),
        }
        save_game(path, self.history, self.index, settings)
        self.message = 'Game saved.'
        self.redraw()

    def load(self):
        path = filedialog.askopenfilename(filetypes=[('Quoridor game', '*.json')])
        if not path:
            return
        try:
            history, index, settings = load_game(path)
        except (OSError, ValueError, KeyError) as e:
            messagebox.showerror('Load failed', str(e))
            return
        s0 = history[0]
        self.mode.set(settings.get('mode', MODES[0]))
        self.num_players_var.set(settings.get('num_players', f'{s0.num_players} Players'))
        self.board_size_var.set(settings.get('board_size', f'{s0.size}x{s0.size}'))
        self.walls_var.set(settings.get('walls', s0.walls[0]))
        self.level.set(settings.get('level', 'Hard'))
        self.level2.set(settings.get('level2', 'Medium'))
        self.human_side.set(settings.get('human_side', 'Player 1 (moves first)'))
        self._update_controls()
        self.game_id += 1
        self.thinking = False
        self.history, self.index = history, index
        self.configure_players()
        self.message = 'Game loaded.'
        self.after_move()

    # ------------------------------------------------------------------
    # Mouse input
    # ------------------------------------------------------------------
    def hit(self, x, y):
        """Translate a pixel into ('cell', index) or a wall slot, or None."""
        n, cell, gap, pitch, board, margin = self._geom()
        wg = n - 1
        xr, yr = x - margin, y - margin
        if not (0 <= xr < board and 0 <= yr < board):
            return None
        c, ox = divmod(xr, pitch)
        r, oy = divmod(yr, pitch)
        in_cell_x, in_cell_y = ox < cell, oy < cell
        if in_cell_x and in_cell_y:
            return ('cell', int(r) * n + int(c))
        if not in_cell_y:          # horizontal groove below row r
            wc = clamp(round((xr + gap / 2) / pitch) - 1, 0, wg - 1)
            return ('h', int(r), int(wc))
        wr = clamp(round((yr + gap / 2) / pitch) - 1, 0, wg - 1)   # vertical groove
        return ('v', int(wr), int(c))

    def on_motion(self, event):
        h = self.hit(event.x, event.y)
        self.set_preview(h if h and h[0] != 'cell' and self.human_turn() else None)

    def set_preview(self, slot, redraw=True):
        if slot != self.preview:
            self.preview = slot
            if redraw:
                self.redraw()

    def on_click(self, event):
        if self.state.winner() is not None:
            self.message = 'Game over - press New game.'
            return self.redraw()
        if not self.human_turn():
            self.message = 'Please wait, the computer is thinking.'
            return self.redraw()
        h = self.hit(event.x, event.y)
        if h is None:
            return
        s = self.state
        if h[0] == 'cell':
            move = ('m', h[1])
            if move in s.pawn_moves():
                self.apply(move)
            else:
                self.message = 'Invalid move: choose a highlighted square.'
                self.redraw()
            return
        if s.wall_legal(*h):
            self.apply(h)
        else:
            self.message = 'Invalid wall: ' + self.wall_problem(h)
            self.redraw()

    def wall_problem(self, slot):
        s = self.state
        if not s.walls[s.turn]:
            return 'you have no walls left.'
        if not s.wall_fits(*slot):
            return 'it overlaps or crosses another wall.'
        return 'it would block a player from reaching the goal.'

    # ------------------------------------------------------------------
    # Drawing
    # ------------------------------------------------------------------
    def redraw(self):
        cv, s = self.canvas, self.state
        n, cell, gap, pitch, board, margin = self._geom()
        wg = n - 1
        cv.delete('all')
        cv.create_rectangle(margin - 8, margin - 8, margin + board + 8,
                            margin + board + 8, fill='#4a3526', outline='')

        # Coloured outer edge strips indicate each player's goal side
        cv.create_rectangle(margin, margin - 8, margin + board, margin - 3,
                            fill=PLAYER_COLORS[0], outline='')
        cv.create_rectangle(margin, margin + board + 3, margin + board,
                            margin + board + 8, fill=PLAYER_COLORS[1], outline='')
        if s.num_players == 4:
            cv.create_rectangle(margin + board + 3, margin, margin + board + 8,
                                margin + board, fill=PLAYER_COLORS[2], outline='')
            cv.create_rectangle(margin - 8, margin, margin - 3, margin + board,
                                fill=PLAYER_COLORS[3], outline='')

        targets = ({m[1] for m in s.pawn_moves()} if self.human_turn() else set())
        for r in range(n):
            for c in range(n):
                x, y = self.cell_xy(r, c)
                color = CELL_COLOR
                if s.num_players == 2:
                    if r == 0:
                        color = GOAL_TINT[0]
                    elif r == n - 1:
                        color = GOAL_TINT[1]
                if r * n + c in targets:
                    color = HIGHLIGHT
                cv.create_rectangle(x, y, x + cell, y + cell, fill=color, outline='')

        # coordinates
        for i in range(n):
            x, _ = self.cell_xy(0, i)
            cv.create_text(x + cell / 2, margin - 16, text=chr(ord('a') + i),
                           fill='#bbbbbb', font=('Segoe UI', 8))
            _, y = self.cell_xy(i, 0)
            cv.create_text(margin - 16, y + cell / 2, text=str(n - i),
                           fill='#bbbbbb', font=('Segoe UI', 8))

        # walls
        for i in range(wg * wg):
            if s.h >> i & 1:
                self.draw_wall('h', *divmod(i, wg), WALL_COLOR)
            if s.v >> i & 1:
                self.draw_wall('v', *divmod(i, wg), WALL_COLOR)
        if self.preview and self.human_turn():
            ok = s.wall_legal(*self.preview)
            self.draw_wall(*self.preview, PREVIEW_OK if ok else PREVIEW_BAD)

        # pawns
        pad = max(5, cell // 7)
        font_sz = max(9, min(14, cell // 4))
        for p in range(s.num_players):
            r, c = divmod(s.pawns[p], n)
            x, y = self.cell_xy(r, c)
            cv.create_oval(x + pad, y + pad, x + cell - pad, y + cell - pad,
                           fill=PLAYER_COLORS[p], outline='white',
                           width=3 if s.turn == p and s.winner() is None else 1)
            cv.create_text(x + cell / 2, y + cell / 2, text=str(p + 1),
                           fill='white', font=('Segoe UI', font_sz, 'bold'))

        # winner banner
        w = s.winner()
        if w is not None:
            cv.create_rectangle(margin, CANVAS_SIZE / 2 - 40,
                                margin + board, CANVAS_SIZE / 2 + 40,
                                fill='#1d1d1d', outline=PLAYER_COLORS[w], width=4)
            cv.create_text(CANVAS_SIZE / 2, CANVAS_SIZE / 2,
                           text=f'{PLAYER_NAMES[w]} wins!',
                           fill='white', font=('Segoe UI', 24, 'bold'))
        self.draw_panel()

    def draw_wall(self, kind, r, c, color):
        _, cell, gap, _, _, _ = self._geom()
        x, y = self.cell_xy(r, c)
        if kind == 'h':
            box = (x, y + cell + 2, x + 2 * cell + gap, y + cell + gap - 2)
        else:
            box = (x + cell + 2, y, x + cell + gap - 2, y + 2 * cell + gap)
        self.canvas.create_rectangle(*box, fill=color, outline='')

    def draw_panel(self):
        s, tc = self.state, self.turn_canvas
        tc.delete('all')
        step = 34 if s.num_players == 4 else 42
        rad = 20 if s.num_players == 4 else 24
        for p in range(s.num_players):
            y = 4 + p * step
            who = 'Human' if self.players[p] is None else f'AI {self.levels[p]}'
            active = s.turn == p and s.winner() is None
            tc.create_oval(4, y, 4 + rad, y + rad, fill=PLAYER_COLORS[p],
                           outline='white', width=3 if active else 1)
            tc.create_text(34, y, anchor='nw', fill='white',
                           font=('Segoe UI', 9, 'bold' if active else 'normal'),
                           text=f'{PLAYER_NAMES[p]} - {who}')
            bars = '|' * min(s.walls[p], 15) + ('+' if s.walls[p] > 15 else '')
            tc.create_text(34, y + 15, anchor='nw', fill='#cccccc',
                           font=('Segoe UI', 8),
                           text=f'Walls: {s.walls[p]}  {bars}')
        w = s.winner()
        if w is not None:
            text = f'{PLAYER_NAMES[w]} wins!'
        elif self.thinking:
            text = f'{PLAYER_NAMES[s.turn]}: computer is thinking...'
        else:
            text = f"{PLAYER_NAMES[s.turn]}'s turn"
        if self.message:
            text += '\n' + self.message
        self.status.configure(text=text)


def main():
    root = tk.Tk()
    QuoridorApp(root)
    root.mainloop()


if __name__ == '__main__':
    main()
