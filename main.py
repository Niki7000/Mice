"""
Junački Megdan — GUI tabla sa Carevim drumom.
"""

import tkinter as tk
from tkinter import messagebox
import threading

from game_logic import (
    GameState, AIEngine,
    get_all_moves, apply_move, apply_relic_choice, ai_pick_relic, is_game_over,
    idx_to_rc, rc_to_idx, is_dark,
    WHITE, BLACK, EMPTY, W_MAN, W_KING, B_MAN, B_KING, W_MARKO, B_MARKO,
    BRAZDA_IDXS, Relic, FigureEffect,
)
from data_structures import Stack, MoveTree

SQ      = 70
PANEL_W = 210

LIGHT    = "#F0D9B5"
DARK     = "#B58863"
SEL      = "#F6F669"
MOVE     = "#CDD16E"
CAP      = "#E06060"
BRAZDA_C = "#7B4FBF"   # ljubičasta — brazda polja

RELIC_ICON = {
    Relic.TOKA:       "🛡",
    Relic.MESINA:     "🍷",
    Relic.TOPUZ:      "🔨",
    Relic.SARAC:      "🐴",
    Relic.TRI_TOVARA: "👑",
}

EFFECT_COLOR = {
    Relic.TOKA:       "#4488FF",
    Relic.MESINA:     "#AA44AA",
    Relic.TOPUZ:      "#FF6600",
    Relic.SARAC:      "#44AA44",
    Relic.TRI_TOVARA: "#FFD700",
}


class App:
    def __init__(self, root, two_player=False):
        self.root = root
        self.root.title("Junački Megdan")
        self.root.resizable(False, False)

        self.two_player = two_player   # True = dva igraca, False = vs AI

        self.state     = GameState()
        self.state.setup_initial()
        self.ai        = AIEngine(time_limit=3.0)
        self.undo_stack = Stack()
        self.move_tree  = MoveTree()

        self.human  = WHITE   # u dva igraca: ko je trenutno "human" (beli uvek krece)
        self.ai_col = BLACK

        self.selected     = None
        self.valid        = []
        self.all_moves    = []
        self.ai_busy      = False
        self.over         = False
        self._pending_relic = None
        self._brazda_move   = None   # potez koji je doveo do brazde

        self._build_ui()
        self._refresh()
        self._calc_moves()
        self._update_info()

    # ─── UI ─────────────────────────────────────
    def _build_ui(self):
        self.root.configure(bg="#2B2B2B")

        left = tk.Frame(self.root, bg="#2B2B2B")
        left.pack(side=tk.LEFT)

        self.canvas = tk.Canvas(left, width=SQ*8, height=SQ*8, highlightthickness=0)
        self.canvas.pack(padx=10, pady=10)
        self.canvas.bind("<Button-1>", self._click)

        self.status = tk.StringVar(value="Tvoj potez.")
        tk.Label(left, textvariable=self.status,
                 font=("Arial", 11), bg="#2B2B2B", fg="white", pady=4).pack()

        right = tk.Frame(self.root, bg="#3C3C3C", width=PANEL_W)
        right.pack(side=tk.RIGHT, fill=tk.Y, padx=(0,10), pady=10)
        right.pack_propagate(False)
        self._build_panel(right)

    def _build_panel(self, p):
        pad = dict(padx=12, pady=3, fill=tk.X)

        tk.Label(p, text="Junački Megdan", font=("Arial",12,"bold"),
                 bg="#3C3C3C", fg="white").pack(pady=(14,4))
        self._sep(p)

        # Stanje figura
        self.info_white = tk.StringVar(value="Beli:  12")
        self.info_black = tk.StringVar(value="Crni:  12")
        self.info_turn  = tk.StringVar(value="Na potezu: BELI")
        tk.Label(p, textvariable=self.info_white, font=("Arial",10),
                 bg="#3C3C3C", fg="#DDD", anchor="w").pack(**pad)
        tk.Label(p, textvariable=self.info_black, font=("Arial",10),
                 bg="#3C3C3C", fg="#DDD", anchor="w").pack(**pad)
        tk.Label(p, textvariable=self.info_turn, font=("Arial",10,"bold"),
                 bg="#3C3C3C", fg="#FFD700", anchor="w").pack(**pad)

        self._sep(p)

        # ── Carev drum ──
        tk.Label(p, text="⚔ Carev drum", font=("Arial",10,"bold"),
                 bg="#3C3C3C", fg="#BB88FF", anchor="w").pack(padx=12, pady=(4,2), fill=tk.X)
        tk.Label(p, text="← front         rear →", font=("Arial",8),
                 bg="#3C3C3C", fg="#888", anchor="w").pack(padx=12, fill=tk.X)

        self.drum_frame = tk.Frame(p, bg="#2A2A2A", relief=tk.SUNKEN, bd=1)
        self.drum_frame.pack(padx=12, pady=4, fill=tk.X)

        self._sep(p)

        # ── Dugmad ──
        tk.Label(p, text="Kontrole", font=("Arial",9,"bold"),
                 bg="#3C3C3C", fg="#AAA", anchor="w").pack(padx=12, pady=(2,2), fill=tk.X)
        self._btn(p, "↩  Undo (poništi potez)", self._undo)
        self._btn(p, "⟳  Nova partija",         self._new_game)
        self._btn(p, "▶  Reprodukcija partije", self._replay)

        self._sep(p)

        # Legenda
        tk.Label(p, text="Legenda", font=("Arial",9,"bold"),
                 bg="#3C3C3C", fg="#AAA", anchor="w").pack(padx=12, pady=(2,4), fill=tk.X)
        for color, label in [(SEL,"Odabrana figura"),(MOVE,"Dostupan potez"),
                             (CAP,"Jedenje"),(BRAZDA_C,"Brazda (Carev drum)")]:
            row = tk.Frame(p, bg="#3C3C3C")
            row.pack(fill=tk.X, padx=12, pady=1)
            tk.Label(row, bg=color, width=2).pack(side=tk.LEFT, padx=(0,6))
            tk.Label(row, text=label, bg="#3C3C3C", fg="#CCC",
                     font=("Arial",9)).pack(side=tk.LEFT)

        self.undo_info = tk.StringVar(value="Undo: 0 poteza")
        tk.Label(p, textvariable=self.undo_info, font=("Arial",9),
                 bg="#3C3C3C", fg="#888").pack(side=tk.BOTTOM, pady=8)

    def _sep(self, p):
        tk.Frame(p, bg="#555", height=1).pack(fill=tk.X, padx=8, pady=5)

    def _btn(self, parent, text, cmd, disabled=False):
        b = tk.Button(parent, text=text, command=cmd,
                      font=("Arial",10), bg="#4A4A4A",
                      fg="#666" if disabled else "#EEE",
                      relief=tk.FLAT, bd=0, pady=6,
                      activebackground="#5A5A5A", activeforeground="white",
                      state=tk.DISABLED if disabled else tk.NORMAL,
                      cursor="arrow" if disabled else "hand2")
        b.pack(padx=12, pady=3, fill=tk.X)
        return b

    # ─── Crtanje ────────────────────────────────
    def _refresh(self):
        c = self.canvas
        c.delete("all")
        dest_idxs = [m.to_idx() for m in self.valid]

        for row in range(8):
            for col in range(8):
                x1, y1 = col*SQ, row*SQ
                x2, y2 = x1+SQ, y1+SQ

                if not is_dark(row, col):
                    color = LIGHT
                else:
                    idx = rc_to_idx(row, col)
                    if idx == self.selected:
                        color = SEL
                    elif idx in dest_idxs:
                        caps = [m for m in self.valid if m.to_idx()==idx and m.captures]
                        color = CAP if caps else MOVE
                    elif idx in BRAZDA_IDXS:
                        color = BRAZDA_C
                    else:
                        color = DARK

                c.create_rectangle(x1, y1, x2, y2, fill=color, outline="")

        # Koordinate
        for i in range(8):
            c.create_text(i*SQ+SQ//2, SQ*8-6, text="ABCDEFGH"[i],
                          font=("Arial",8), fill="#555")
            c.create_text(6, i*SQ+SQ//2, text=str(8-i),
                          font=("Arial",8), fill="#555")

        # Figure
        for idx in range(32):
            p = self.state.board[idx]
            if p == EMPTY: continue
            row, col = idx_to_rc(idx)
            cx = col*SQ + SQ//2
            cy = row*SQ + SQ//2
            r  = SQ//2 - 6

            white_p = p in (W_MAN, W_KING, W_MARKO)
            king    = p in (W_KING, B_KING, W_MARKO, B_MARKO)
            is_marko = p in (W_MARKO, B_MARKO)
            fill    = "#EEEEEE" if white_p else "#222222"
            outline = "#333333" if white_p else "#888888"

            # Zlatni prsten za Marka
            if is_marko:
                c.create_oval(cx-r-5, cy-r-5, cx+r+5, cy+r+5,
                              fill="", outline="#FFD700", width=4)
                c.create_oval(cx-r-2, cy-r-2, cx+r+2, cy+r+2,
                              fill="", outline="#FF8C00", width=2)

            # Obojen prsten za ostale efekte
            effs = self.state.effects.get(idx, [])
            for eff in effs:
                ring_color = EFFECT_COLOR.get(eff.relic, "#FFFFFF")
                c.create_oval(cx-r-3, cy-r-3, cx+r+3, cy+r+3,
                              fill="", outline=ring_color, width=2)

            # Wobble
            if self.state.is_wobbling(idx):
                c.create_oval(cx-r-3, cy-r-3, cx+r+3, cy+r+3,
                              fill="", outline="#AA44AA", width=2, dash=(4,3))

            c.create_oval(cx-r, cy-r, cx+r, cy+r,
                          fill=fill, outline=outline, width=2)

            if is_marko:
                # Marko ima poseban simbol
                c.create_text(cx, cy, text="M",
                              font=("Arial", int(r*0.9), "bold"),
                              fill="#FFD700" if white_p else "#FF8C00")
            elif king:
                c.create_text(cx, cy, text="K",
                              font=("Arial", int(r*0.9), "bold"),
                              fill="#333" if white_p else "#CCC")

        self._update_drum_display()

    def _update_drum_display(self):
        for w in self.drum_frame.winfo_children():
            w.destroy()
        relics = self.state.drum.to_list()
        if not relics:
            tk.Label(self.drum_frame, text="(prazan)", font=("Arial",9),
                     bg="#2A2A2A", fg="#666").pack(pady=4)
            return
        row = tk.Frame(self.drum_frame, bg="#2A2A2A")
        row.pack(fill=tk.X, padx=4, pady=4)
        for relic in relics:
            icon = RELIC_ICON.get(relic, "?")
            name = relic.value.split()[0]  # samo prva rec
            cell = tk.Frame(row, bg="#3A3A3A", relief=tk.RAISED, bd=1)
            cell.pack(side=tk.LEFT, padx=2)
            tk.Label(cell, text=icon, font=("Arial",14),
                     bg="#3A3A3A").pack()
            tk.Label(cell, text=name, font=("Arial",7),
                     bg="#3A3A3A", fg="#AAA", wraplength=38).pack()

    # ─── Klik ───────────────────────────────────
    def _click(self, event):
        if self.ai_busy or self.over:
            return
        # U jednom igracu blokiraj klik kad je AI na redu
        if not self.two_player and self.state.turn != self.human:
            return
        if self._pending_relic is not None:
            return
        col = event.x // SQ
        row = event.y // SQ
        if not (0<=row<8 and 0<=col<8) or not is_dark(row, col):
            return
        idx = rc_to_idx(row, col)
        p   = self.state.board[idx]
        # U dva igraca, "my" zavisi od toga ciji je trenutno red
        current = self.state.turn
        my  = (W_MAN, W_KING, W_MARKO) if current == WHITE else (B_MAN, B_KING, B_MARKO)
        must = {m.from_idx() for m in self.all_moves if m.captures}

        if self.selected is None:
            if p not in my: return
            if must and idx not in must:
                self.status.set("Moraš jesti!")
                return
            self.selected = idx
            self.valid    = [m for m in self.all_moves if m.from_idx()==idx]
        else:
            hit = [m for m in self.valid if m.to_idx()==idx]
            if hit:
                self._do_move(hit[0])
                return
            elif p in my and idx != self.selected:
                if must and idx not in must:
                    self.status.set("Moraš jesti!")
                    return
                self.selected = idx
                self.valid    = [m for m in self.all_moves if m.from_idx()==idx]
            else:
                self.selected = None
                self.valid    = []
        self._refresh()

    # ─── Potez ──────────────────────────────────
    def _do_move(self, move):
        self.undo_stack.push(self.state.clone())
        ns, needs = apply_move(self.state, move)
        self.selected = None
        self.valid    = []

        if needs:
            # ns.turn je jos state.turn (igrac koji je igrao) -- brazda ceka izbor
            self.state = ns
            self._brazda_move = move   # pamtimo za record_move u pick()
            self._refresh()
            self._pending_relic = move.to_idx()
            self._show_relic_popup(move.to_idx())
        else:
            self.move_tree.record_move(move, ns.clone())
            self.state = ns
            self._post_move()

    def _show_relic_popup(self, fig_idx: int):
        """Popup prozor za izbor relikvia (front ili rear)."""
        front = self.state.drum.peek_front()
        rear  = self.state.drum.peek_rear()

        popup = tk.Toplevel(self.root)
        popup.title("Brazda — izaberi relikvia!")
        popup.configure(bg="#2B2B2B")
        popup.resizable(False, False)
        popup.grab_set()

        # Centriraj
        self.root.update_idletasks()
        x = self.root.winfo_x() + SQ*4 - 120
        y = self.root.winfo_y() + SQ*4 - 80
        popup.geometry(f"300x200+{x}+{y}")

        tk.Label(popup, text="🌾 Stao si na Brazdu!", font=("Arial",12,"bold"),
                 bg="#2B2B2B", fg="#BB88FF").pack(pady=(14,4))
        tk.Label(popup, text="Izaberi relikvia iz Carevog drums:",
                 font=("Arial",10), bg="#2B2B2B", fg="#CCC").pack()

        btn_frame = tk.Frame(popup, bg="#2B2B2B")
        btn_frame.pack(pady=12)

        def pick(from_front):
            popup.destroy()
            self._pending_relic = None
            ns2 = apply_relic_choice(self.state, fig_idx, from_front)
            # Sacuvaj potez koji je doveo do brazde + izbor relikvia zajedno
            self.move_tree.record_move(self._brazda_move, ns2.clone(),
                                       relic_choice=from_front)
            self.state = ns2
            self._post_move()

        front_icon = RELIC_ICON.get(front, "?") if front else "–"
        rear_icon  = RELIC_ICON.get(rear,  "?") if rear  else "–"
        front_name = front.value if front else "prazno"
        rear_name  = rear.value  if rear  else "prazno"

        tk.Button(btn_frame,
                  text=f"◀ Front\n{front_icon} {front_name}",
                  command=lambda: pick(True),
                  font=("Arial",10), bg="#4A4A4A", fg="white",
                  relief=tk.FLAT, padx=10, pady=8, cursor="hand2",
                  width=14).pack(side=tk.LEFT, padx=6)

        tk.Button(btn_frame,
                  text=f"Rear ▶\n{rear_icon} {rear_name}",
                  command=lambda: pick(False),
                  font=("Arial",10), bg="#4A4A4A", fg="white",
                  relief=tk.FLAT, padx=10, pady=8, cursor="hand2",
                  width=14).pack(side=tk.LEFT, padx=6)

    def _post_move(self):
        self._calc_moves()
        self._refresh()
        self._update_info()
        over, w = is_game_over(self.state)
        if over:
            self._end(w); return
        if not self.two_player and self.state.turn == self.ai_col:
            self.status.set("AI razmišlja...")
            self.root.after(100, self._ai_start)

    # ─── AI ─────────────────────────────────────
    def _ai_start(self):
        self.ai_busy = True
        threading.Thread(target=self._ai_worker, daemon=True).start()

    def _ai_worker(self):
        move = self.ai.best_move(self.state, self.ai_col)
        self.root.after(0, self._ai_done, move)

    def _ai_done(self, move):
        self.ai_busy = False
        if move is None:
            self._end(self.human); return
        self.undo_stack.push(self.state.clone())
        ns, needs = apply_move(self.state, move)
        if needs:
            choice = ai_pick_relic(ns, move.to_idx(), self.ai_col)
            ns = apply_relic_choice(ns, move.to_idx(), choice)
        self.move_tree.record_move(move, ns.clone())
        self.state = ns
        self._calc_moves()
        self._refresh()
        self._update_info()
        over, w = is_game_over(self.state)
        if over:
            self._end(w); return
        self.status.set("Tvoj potez.")

    # ─── Undo / Redo ─────────────────────────────
    def _undo(self):
        if self.ai_busy:
            self.status.set("Sačekaj da AI završi potez.")
            return
        # Dva igraca: undo 1 potez; jedan igrac: undo 2 (tvoj + AI)
        needed = 1 if self.two_player else 2
        if self.undo_stack.size() < needed:
            self.status.set("Nema poteza za poništavanje.")
            return
        self._pending_relic = None
        for _ in range(needed):
            self.state = self.undo_stack.pop()
            self.move_tree.undo()
        self.over = False; self.selected = None; self.valid = []
        self._calc_moves(); self._refresh(); self._update_info()
        self.undo_info.set(f"Undo: {self.undo_stack.size()} poteza u steku")
        self.status.set("Potez poništen.")

    # ─── Nova partija ─────────────────────────────
    def _new_game(self):
        if self.ai_busy:
            self.status.set("Sačekaj da AI završi potez.")
            return
        # Otvori ekran za izbor moda
        self.root.destroy()
        _show_menu()

    def _replay(self):
        """Reprodukcija cele partije sa svim granama (spec §7)."""
        if self.ai_busy:
            return
        all_nodes = self.move_tree.get_all_nodes_bfs()
        # Preskoci koren (nema poteza) i cvorove bez snapshot-a
        nodes = [n for n in all_nodes if n.state_snapshot is not None]
        if not nodes:
            messagebox.showinfo("Reprodukcija", "Nema zabеlеzenih poteza.")
            return

        win = tk.Toplevel(self.root)
        win.title("Reprodukcija partije")
        win.configure(bg="#2B2B2B")
        win.resizable(False, False)

        canvas = tk.Canvas(win, width=SQ*8, height=SQ*8,
                           highlightthickness=0)
        canvas.pack(padx=8, pady=8)

        info_var = tk.StringVar(value="Priprema...")
        tk.Label(win, textvariable=info_var, font=("Arial", 10),
                 bg="#2B2B2B", fg="white").pack(pady=(0, 6))

        # Kontrole
        ctrl = tk.Frame(win, bg="#2B2B2B")
        ctrl.pack(pady=(0, 8))
        paused   = [False]
        stopped  = [False]

        def toggle_pause():
            paused[0] = not paused[0]
            pause_btn.config(text="▶  Nastavi" if paused[0] else "⏸  Pauza")

        def stop_replay():
            stopped[0] = True
            win.destroy()

        pause_btn = tk.Button(ctrl, text="⏸  Pauza", command=toggle_pause,
                              font=("Arial", 10), bg="#4A4A4A", fg="white",
                              relief=tk.FLAT, padx=10, pady=4, cursor="hand2")
        pause_btn.pack(side=tk.LEFT, padx=4)

        tk.Button(ctrl, text="⏹  Zaustavi", command=stop_replay,
                  font=("Arial", 10), bg="#4A4A4A", fg="white",
                  relief=tk.FLAT, padx=10, pady=4, cursor="hand2").pack(side=tk.LEFT, padx=4)

        def draw_state(state, label):
            """Crta jedno stanje na canvas reprodukcije."""
            def _draw():
                canvas.delete("all")
                # Polja
                for row in range(8):
                    for col in range(8):
                        x1, y1 = col*SQ, row*SQ
                        if not is_dark(row, col):
                            color = LIGHT
                        elif rc_to_idx(row, col) in BRAZDA_IDXS:
                            color = BRAZDA_C
                        else:
                            color = DARK
                        canvas.create_rectangle(x1, y1, x1+SQ, y1+SQ,
                                                fill=color, outline="")
                # Koordinate
                for i in range(8):
                    canvas.create_text(i*SQ+SQ//2, SQ*8-6,
                                       text="ABCDEFGH"[i], font=("Arial",8), fill="#555")
                    canvas.create_text(6, i*SQ+SQ//2,
                                       text=str(8-i), font=("Arial",8), fill="#555")
                # Figure
                for idx in range(32):
                    p = state.board[idx]
                    if p == EMPTY: continue
                    r, c = idx_to_rc(idx)
                    cx, cy = c*SQ+SQ//2, r*SQ+SQ//2
                    rad = SQ//2 - 6
                    white_p  = p in (W_MAN, W_KING, W_MARKO)
                    is_marko = p in (W_MARKO, B_MARKO)
                    fill    = "#EEEEEE" if white_p else "#222222"
                    outline = "#333333" if white_p else "#888888"
                    if is_marko:
                        canvas.create_oval(cx-rad-5, cy-rad-5, cx+rad+5, cy+rad+5,
                                           fill="", outline="#FFD700", width=4)
                    for eff in state.effects.get(idx, []):
                        ring = EFFECT_COLOR.get(eff.relic, "#FFF")
                        canvas.create_oval(cx-rad-3, cy-rad-3, cx+rad+3, cy+rad+3,
                                           fill="", outline=ring, width=2)
                    canvas.create_oval(cx-rad, cy-rad, cx+rad, cy+rad,
                                       fill=fill, outline=outline, width=2)
                    if is_marko:
                        canvas.create_text(cx, cy, text="M",
                                           font=("Arial", int(rad*0.9), "bold"),
                                           fill="#FFD700" if white_p else "#FF8C00")
                    elif p in (W_KING, B_KING):
                        canvas.create_text(cx, cy, text="K",
                                           font=("Arial", int(rad*0.9), "bold"),
                                           fill="#333" if white_p else "#CCC")
                info_var.set(label)
            canvas.after(0, _draw)

        def run():
            import time

            def make_label(node, move_num, prefix=""):
                """Pravi tekstualni opis poteza za prikaz ispod table."""
                move = node.move
                if move is None:
                    return f"{prefix}Potez {move_num}"
                fr = idx_to_rc(move.from_idx())
                to = idx_to_rc(move.to_idx())
                cf = "ABCDEFGH"[fr[1]]; cn = 8 - fr[0]
                ct = "ABCDEFGH"[to[1]]; tn = 8 - to[0]
                label = f"{prefix}Potez {move_num}: {cf}{cn} → {ct}{tn}"
                if move.captures:
                    label += "  ⚔ jedenje"
                if node.relic_choice is not None:
                    label += f"  🎁 {'Front' if node.relic_choice else 'Rear'}"
                return label

            def collect_path(node):
                """
                Skuplja sve cvorove od datog cvora do korena (bez korena).
                Koristi se za animaciju unazad pri undo-u.
                """
                path = []
                cur = node
                while cur.parent and cur.parent.state_snapshot is not None:
                    path.append(cur.parent)
                    cur = cur.parent
                return path  # od lista prema korenu

            def play_branch(node, move_num):
                """
                Rekurzivno prolazi DFS-om kroz jednu granu.
                Kad nadje vise dece (undo grananje):
                  1. Zavrsi prvu granu do lista
                  2. Animira unazad do tacke grananja (postepeno!)
                  3. Nastavlja sledece grane
                """
                if stopped[0]: return
                while paused[0]:
                    if stopped[0]: return
                    time.sleep(0.1)

                draw_state(node.state_snapshot, make_label(node, move_num))
                time.sleep(1)

                children = node.children
                if not children or stopped[0]:
                    return

                if len(children) == 1:
                    play_branch(children[0], move_num + 1)
                else:
                    # Grananje (undo grane) -- za svaku granu posle prve:
                    # animiraj unazad do tacke grananja, pa napred kroz novu granu
                    for branch_idx, child in enumerate(children):
                        if stopped[0]: return

                        if branch_idx > 0:
                            # Nadji list (kraj) prethodne grane
                            tip = children[branch_idx - 1]
                            while tip.children:
                                tip = tip.children[-1]

                            # Skupi sve cvorove od lista do tacke grananja (node)
                            # rewind[0] = list, rewind[-1] = direktno dete tacke grananja
                            rewind = []
                            cur = tip
                            while cur is not None and cur != node:
                                rewind.append(cur)
                                cur = cur.parent

                            # Animiraj unazad -- svaki potez koji je bio undo-ovan
                            for rw_node in rewind:
                                if stopped[0]: return
                                while paused[0]:
                                    if stopped[0]: return
                                    time.sleep(0.1)
                                draw_state(
                                    rw_node.state_snapshot,
                                    f"↩ Undo: {make_label(rw_node, move_num)}"
                                )
                                time.sleep(0.7)

                            # Vrati se na tacku grananja i najavi novu granu
                            draw_state(
                                node.state_snapshot,
                                f"↪ Grana {branch_idx + 1}/{len(children)} od poteza {move_num}"
                            )
                            time.sleep(1)

                        play_branch(child, move_num + 1)

            # Pocetno stanje
            init = GameState()
            init.setup_initial()
            draw_state(init, "▶ Početno stanje")
            time.sleep(1)

            root = win_tree_root[0]
            for child in root.children:
                if stopped[0]: return
                play_branch(child, 1)

            if not stopped[0]:
                info_var.set("✓ Reprodukcija završena.")

        # Prosledjujemo koren stabla kroz listu (closure trick)
        win_tree_root = [self.move_tree.root]
        t = threading.Thread(target=run, daemon=True)
        t.start()

    def _not_yet(self):
        messagebox.showinfo("Uskoro", "Ova funkcija još nije implementirana.")

    # ─── Pomocne ────────────────────────────────
    def _calc_moves(self):
        self.all_moves = get_all_moves(self.state)

    def _update_info(self):
        wm,wk,bm,bk = self.state.count_pieces()
        self.info_white.set(f"Beli:  {wm+wk}  ({wk} kralj.)")
        self.info_black.set(f"Crni:  {bm+bk}  ({bk} kralj.)")
        if self.state.turn == WHITE:
            turn = "BELI"
        else:
            turn = "CRNI" if self.two_player else "CRNI (AI)"
        self.info_turn.set(f"Na potezu: {turn}")
        self.undo_info.set(f"Undo: {self.undo_stack.size()} poteza u steku")

    def _end(self, winner):
        self.over = True; self._refresh()
        if winner == "draw":
            msg = "Remi! (40 poteza bez promene)"
        elif self.two_player:
            msg = "Beli pobedio!" if winner == WHITE else "Crni pobedio!"
        elif winner == self.human:
            msg = "Pobedio si!"
        else:
            msg = "AI je pobedio."
        self.status.set(msg)
        messagebox.showinfo("Kraj igre", msg)


def _show_menu():
    """Pocetni ekran za izbor moda igre."""
    menu = tk.Tk()
    menu.title("Junački Megdan")
    menu.resizable(False, False)
    menu.configure(bg="#2B2B2B")

    w, h = 340, 240
    menu.geometry(f"{w}x{h}")
    # Centriraj prozor
    menu.update_idletasks()
    sx = (menu.winfo_screenwidth()  - w) // 2
    sy = (menu.winfo_screenheight() - h) // 2
    menu.geometry(f"{w}x{h}+{sx}+{sy}")

    tk.Label(menu, text="JUNAČKI MEGDAN",
             font=("Arial", 18, "bold"),
             bg="#2B2B2B", fg="white").pack(pady=(30, 6))
    tk.Label(menu, text="Izaberi mod igre:",
             font=("Arial", 11),
             bg="#2B2B2B", fg="#AAAAAA").pack(pady=(0, 20))

    btn_cfg = dict(font=("Arial", 12), relief=tk.FLAT, bd=0,
                   pady=10, cursor="hand2", width=22,
                   activeforeground="white")

    def start_one():
        menu.destroy()
        root = tk.Tk()
        App(root, two_player=False)
        root.mainloop()

    def start_two():
        menu.destroy()
        root = tk.Tk()
        App(root, two_player=True)
        root.mainloop()

    tk.Button(menu, text="👤  Jedan igrač  (vs AI)",
              command=start_one,
              bg="#4A6FA5", fg="white",
              activebackground="#5A7FB5",
              **btn_cfg).pack(pady=5)

    tk.Button(menu, text="👥  Dva igrača",
              command=start_two,
              bg="#4A7A4A", fg="white",
              activebackground="#5A8A5A",
              **btn_cfg).pack(pady=5)

    menu.mainloop()


if __name__ == "__main__":
    _show_menu()