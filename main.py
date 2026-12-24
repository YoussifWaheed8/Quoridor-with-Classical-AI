"""Tkinter GUI. Run: python main.py"""
import pickle
import threading
import tkinter as tk
from tkinter import filedialog, messagebox

from quoridor.ai import LEVELS
from quoridor.game import State

CELL, GAP, PAD = 52, 12, 14
STEP = CELL + GAP
SIZE = PAD * 2 + 9 * CELL + 8 * GAP
COLORS = ('#d94841', '#2b6cb0')
NAMES = ('Red', 'Blue')


class App:
    def __init__(self, root):
        self.root = root
        root.title('Quoridor')
        bar = tk.Frame(root)
        bar.pack(pady=4)
        self.mode = tk.StringVar(value='Hard')
        tk.OptionMenu(bar, self.mode, 'Human', *LEVELS,
                      command=lambda _: self.reset()).pack(side='left')
        for text, cmd in (('New game', self.reset), ('Undo', self.undo),
                          ('Save', self.save), ('Load', self.load)):
            tk.Button(bar, text=text, command=cmd).pack(side='left', padx=3)
        self.status = tk.Label(root, font=('Arial', 12, 'bold'))
        self.status.pack()
        self.canvas = tk.Canvas(root, width=SIZE, height=SIZE, bg='#5b3a29')
        self.canvas.pack(padx=8, pady=8)
        self.canvas.bind('<Button-1>', self.click)
        self.canvas.bind('<Motion>', self.hover)
        self.game_id = 0
        self.reset()

    # ---------- game control ----------
    def reset(self):
        self.load_history([State()])

    def load_history(self, history):
        self.game_id += 1          # ignore AI results from the old position
        self.history = history
        self.busy = False
        self.refresh()
        self.maybe_ai()

    @property
    def state(self):
        return self.history[-1]

    def apply(self, move):
        self.history.append(self.state.play(move))
        self.refresh()
        winner = self.state.winner()
        if winner is not None:
            messagebox.showinfo('Game over', f'{NAMES[winner]} wins!')
        else:
            self.maybe_ai()

    def undo(self):
        """Against the computer, go back to the human's previous turn."""
        h = self.history[:-1]
        while h and self.mode.get() != 'Human' and h[-1].turn != 0:
            h.pop()
        if h:
            self.load_history(h)

    def save(self):
        path = filedialog.asksaveasfilename(defaultextension='.qdr')
        if path:
            with open(path, 'wb') as f:
                pickle.dump((self.mode.get(), self.history), f)

    def load(self):
        """Only load save files that you created yourself (pickle)."""
        path = filedialog.askopenfilename(filetypes=[('Quoridor', '*.qdr')])
        if path:
            with open(path, 'rb') as f:
                mode, history = pickle.load(f)
            self.mode.set(mode)
            self.load_history(history)

    def ai_turn(self):
        return self.mode.get() != 'Human' and self.state.turn == 1

    def maybe_ai(self):
        if not self.ai_turn() or self.state.winner() is not None:
            return
        self.busy, gid, result = True, self.game_id, []
        state, player = self.state, LEVELS[self.mode.get()]
        worker = threading.Thread(target=lambda: result.append(player(state)),
                                  daemon=True)
        worker.start()

        def poll():
            if gid != self.game_id:
                return
            if worker.is_alive():
                self.root.after(50, poll)
            else:
                self.busy = False
                self.apply(result[0])
        self.root.after(150, poll)

    # ---------- input ----------
    def target(self, event):
        """Cell under the mouse, or the wall slot if the mouse is in a gap."""
        x, y = event.x - PAD, event.y - PAD
        c, r = x // STEP, y // STEP
        if not (0 <= r < 9 and 0 <= c < 9):
            return None
        in_v, in_h = x % STEP >= CELL, y % STEP >= CELL
        if in_h:
            col = c if x % STEP >= CELL / 2 else c - 1
            return ('h', r, max(0, min(col, 7)))
        if in_v:
            row = r if y % STEP >= CELL / 2 else r - 1
            return ('v', max(0, min(row, 7)), c)
        return ('m', r * 9 + c)

    def active(self):
        return not self.busy and self.state.winner() is None

    def hover(self, event):
        self.canvas.delete('preview')
        t = self.target(event)
        if t and t[0] != 'm' and self.active():
            legal = self.state.wall_legal(*t)
            self.draw_wall(*t, '#8fd175' if legal else '#777777', 'preview')

    def click(self, event):
        t = self.target(event)
        if not t or not self.active():
            return
        s = self.state
        legal = t in s.pawn_moves() if t[0] == 'm' else s.wall_legal(*t)
        if legal:
            self.apply(t)
        else:
            self.status.config(text=f'Invalid move. {NAMES[s.turn]} to play.')

    # ---------- drawing ----------
    def draw_wall(self, kind, r, c, color, tag=''):
        x, y = PAD + c * STEP, PAD + r * STEP
        if kind == 'h':
            box = (x, y + CELL, x + CELL * 2 + GAP, y + STEP)
        else:
            box = (x + CELL, y, x + STEP, y + CELL * 2 + GAP)
        self.canvas.create_rectangle(*box, fill=color, width=0, tags=tag)

    def refresh(self):
        s, cv = self.state, self.canvas
        cv.delete('all')
        valid = [m[1] for m in s.pawn_moves()] if s.winner() is None else []
        for cell in range(81):
            r, c = divmod(cell, 9)
            x, y = PAD + c * STEP, PAD + r * STEP
            cv.create_rectangle(x, y, x + CELL, y + CELL, width=0,
                                fill='#b9e3a0' if cell in valid else '#e8cfa6')
        for kind, mask in (('h', s.h), ('v', s.v)):
            for i in range(64):
                if mask >> i & 1:
                    self.draw_wall(kind, i // 8, i % 8, '#f6a623')
        for p, cell in enumerate(s.pawns):
            r, c = divmod(cell, 9)
            x, y = PAD + c * STEP, PAD + r * STEP
            cv.create_oval(x + 8, y + 8, x + CELL - 8, y + CELL - 8, fill=COLORS[p])
        w = s.winner()
        head = f'{NAMES[w]} wins!' if w is not None else f"{NAMES[s.turn]}'s turn"
        self.status.config(text=f'{head}   |   Walls  Red: {s.walls[0]}  '
                                f'Blue: {s.walls[1]}', fg=COLORS[s.turn if w is None else w])


if __name__ == '__main__':
    window = tk.Tk()
    App(window)
    window.mainloop()
