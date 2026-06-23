"""
Logika igre Junački Megdan — varijanta Dama.
Tabla: 8x8, aktivna 32 tamna polja, 1D niz od 32 elementa (spec §6).
"""

import time
import random
from enum import Enum

# ── Konstante ────────────────────────────────
EMPTY   = 0
W_MAN   = 1   # beli Junak
W_KING  = 2   # beli Kraljevic
B_MAN   = 3   # crni Junak
B_KING  = 4   # crni Kraljevic
W_MARKO = 5   # beli Marko Kraljevic
B_MARKO = 6   # crni Marko Kraljevic

WHITE = "white"
BLACK = "black"

# Zobrist hashing
random.seed(42)
ZOBRIST = {p: [random.getrandbits(64) for _ in range(32)]
           for p in [W_MAN, W_KING, B_MAN, B_KING, W_MARKO, B_MARKO]}
ZOBRIST_TURN = random.getrandbits(64)

# ── Brazde ─────────────────────────
# Polja na kojima figura aktivira relikvia iz deka
BRAZDE = {
    rc_to_idx := (lambda r, c: r * 4 + c // 2),
}
# definišemo posle rc_to_idx funkcije


# ── Koordinate ───────────────────────────────
def rc_to_idx(row, col):
    return row * 4 + col // 2

def idx_to_rc(idx):
    row = idx // 4
    col = (idx % 4) * 2 + (1 if row % 2 == 0 else 0)
    return row, col

def is_dark(row, col):
    return (row + col) % 2 == 1

# Brazde na (3,0) i (4,7) — spec §3
BRAZDA_IDXS = {rc_to_idx(3, 0), rc_to_idx(4, 7)}


# ── Relikvije ─────────────────────────────────
class Relic(Enum):
    TOKA        = "Toka od čelika"       # Oklop — sprečava jedno jedenje
    MESINA      = "Mešina rujnog vina"   # Pogled ispod obrva — gubi skok 2 poteza
    TOPUZ       = "Topuz"                # Razorni udarac — direktan ulaz na polje
    SARAC       = "Šarac"                # Šarčev skok — preskače svoju figuru
    TRI_TOVARA  = "Tri tovara blaga"     # Krunisanje — trenutna promocija

# Kružni niz relikvia koji ulazi u dek
RELIC_CYCLE = [
    Relic.TOKA,
    Relic.MESINA,
    Relic.TOPUZ,
    Relic.SARAC,
    Relic.TRI_TOVARA,
    Relic.TOKA,
    Relic.SARAC,
    Relic.MESINA,
    Relic.TRI_TOVARA,
    Relic.TOPUZ
]


# ── Efekti na figuri ─────────────────────────
class FigureEffect:
    """Jedan aktivni efekat koji figura nosi."""
    def __init__(self, relic: Relic, turns_left: int):
        self.relic      = relic
        self.turns_left = turns_left

    def clone(self):
        return FigureEffect(self.relic, self.turns_left)


# Konstante za Marka
MARKO_RELICS = {Relic.TRI_TOVARA, Relic.SARAC, Relic.TOPUZ, Relic.MESINA}
W_MARKO = 5   # posebna vrednost za Marka Kraljevica (beli)
B_MARKO = 6   # posebna vrednost za Marka Kraljevica (crni)


# ── GameState ────────────────────────────────
class GameState:
    def __init__(self):
        self.board       = [EMPTY] * 32
        self.turn        = WHITE
        self.no_progress = 0

        # Carev drum — Deque (uvozimo lokalno da izbegnemo cirkularni import)
        from data_structures import Deque
        self.drum        = Deque()
        self.cycle_idx   = 0            # koji element RELIC_CYCLE sledeći ulazi

        # Efekti po figuri: {board_idx: [FigureEffect, ...]}
        # Figura moze nositi vise relikvia istovremeno
        self.effects: dict = {}

        # Skup relikvia koje je svaka figura primila (za Marka): {board_idx: set(Relic)}
        self.relic_set: dict = {}

        # Indeks figure koja je "kolebljiva" (Mesina efekat): {idx: potezi_preostalo}
        self.wobble: dict = {}

    def clone(self):
        from data_structures import Deque
        s = GameState()
        s.board[:]     = self.board
        s.turn         = self.turn
        s.no_progress  = self.no_progress
        s.cycle_idx    = self.cycle_idx
        # kloniraj drum — to_list() vraća front→rear, punimo obrnutim redom
        s.drum = Deque()
        for item in reversed(self.drum.to_list()):
            s.drum.add_front(item)
        # kloniraj efekte (lista po figuri)
        s.effects   = {k: [e.clone() for e in lst] for k, lst in self.effects.items()}
        s.relic_set = {k: set(v) for k, v in self.relic_set.items()}
        s.wobble    = dict(self.wobble)
        return s

    def setup_initial(self):
        for i in range(12):      self.board[i] = B_MAN
        for i in range(20, 32): self.board[i] = W_MAN
        # Napuni drum sa prve 5 relikvia.
        # Punimo unazad jer add_front obrce redosled --
        # zelimo da RELIC_CYCLE[0] bude na frontu.
        first_five = [RELIC_CYCLE[i] for i in range(4, -1, -1)]
        for relic in first_five:
            self.drum.add_front(relic)
        self.cycle_idx = 5

    def _add_next_relic(self):
        """Dodaje sledeću relikvia iz kružnog niza na front deka."""
        relic = RELIC_CYCLE[self.cycle_idx % len(RELIC_CYCLE)]
        self.drum.add_front(relic)
        self.cycle_idx += 1

    def push_new_relic(self):
        """Poziva se na početku svakog poteza."""
        self._add_next_relic()

    def pick_relic(self, from_front: bool) -> Relic:
        """Igrač/AI uzima relikvia sa fronta ili reara."""
        if from_front:
            return self.drum.remove_front()
        else:
            return self.drum.remove_rear()

    def apply_relic(self, relic: Relic, fig_idx: int):
        """Primenjuje efekat relikvia na figuru."""
        piece    = self.board[fig_idx]
        is_marko = self._is_marko(fig_idx)

        # Prati skup primljenih relikvia za Marka
        if fig_idx not in self.relic_set:
            self.relic_set[fig_idx] = set()
        self.relic_set[fig_idx].add(relic)

        if relic == Relic.TOKA:
            turns = 2 if is_marko else 1
            self._add_effect(fig_idx, FigureEffect(Relic.TOKA, turns))

        elif relic == Relic.MESINA:
            # Efekt ide na najblizeg protivnika, ne na ovu figuru
            enemy_idxs = self._nearest_enemies(fig_idx)
            for eidx in enemy_idxs:
                if not self._is_marko(eidx):
                    self.wobble[eidx] = 2

        elif relic == Relic.TOPUZ:
            self._add_effect(fig_idx, FigureEffect(Relic.TOPUZ, 1))

        elif relic == Relic.SARAC:
            self._add_effect(fig_idx, FigureEffect(Relic.SARAC, 1))

        elif relic == Relic.TRI_TOVARA:
            # Promocija (samo ako je Junak)
            if piece == W_MAN:
                self.board[fig_idx] = W_KING
            elif piece == B_MAN:
                self.board[fig_idx] = B_KING

        # Nakon svake relikvia provjeri da li je figura postala Marko
        self._check_marko(fig_idx)

    def _add_effect(self, fig_idx: int, eff: FigureEffect):
        """Dodaje efekat u listu za figuru (ne prepisuje ostale)."""
        if fig_idx not in self.effects:
            self.effects[fig_idx] = []
        # Isti tip relikvia -- zameni (ne gomilaj isti efekat)
        self.effects[fig_idx] = [e for e in self.effects[fig_idx]
                                  if e.relic != eff.relic]
        self.effects[fig_idx].append(eff)

    def has_effect(self, fig_idx: int, relic: Relic) -> bool:
        return any(e.relic == relic for e in self.effects.get(fig_idx, []))

    def get_effect(self, fig_idx: int, relic: Relic):
        for e in self.effects.get(fig_idx, []):
            if e.relic == relic: return e
        return None

    def remove_effect(self, fig_idx: int, relic: Relic = None):
        if relic is None:
            self.effects.pop(fig_idx, None)
        else:
            lst = self.effects.get(fig_idx, [])
            self.effects[fig_idx] = [e for e in lst if e.relic != relic]
            if not self.effects[fig_idx]:
                self.effects.pop(fig_idx, None)

    def tick_effects(self, color: str):
        """
        Smanjuje trajanje Toke za figure protivnika koji upravo igra.
        Poziva se kad color dobija red.
        """
        for idx, lst in list(self.effects.items()):
            piece = self.board[idx]
            owner = WHITE if piece in (W_MAN, W_KING, W_MARKO) else BLACK
            new_lst = []
            for eff in lst:
                if eff.relic == Relic.TOKA and owner != color:
                    eff.turns_left -= 1
                    if eff.turns_left > 0:
                        new_lst.append(eff)
                else:
                    new_lst.append(eff)
            if new_lst:
                self.effects[idx] = new_lst
            else:
                self.effects.pop(idx, None)

        # Tick wobble
        to_remove_w = []
        for idx, turns in list(self.wobble.items()):
            piece = self.board[idx]
            owner = WHITE if piece in (W_MAN, W_KING, W_MARKO) else BLACK
            if owner == color:
                self.wobble[idx] = turns - 1
                if self.wobble[idx] <= 0:
                    to_remove_w.append(idx)
        for idx in to_remove_w:
            self.wobble.pop(idx)

    def is_wobbling(self, fig_idx: int) -> bool:
        return self.wobble.get(fig_idx, 0) > 0

    def _nearest_enemies(self, fig_idx: int) -> list:
        """Vraća indeks najbližeg protivnika."""
        piece = self.board[fig_idx]
        my_color = WHITE if piece in (W_MAN, W_KING, W_MARKO) else BLACK
        enemy = (B_MAN, B_KING, B_MARKO) if my_color == WHITE else (W_MAN, W_KING, W_MARKO)
        r0, c0 = idx_to_rc(fig_idx)
        best_dist = 999
        result = []
        for idx, p in enumerate(self.board):
            if p in enemy:
                r, c = idx_to_rc(idx)
                dist = abs(r - r0) + abs(c - c0)
                if dist < best_dist:
                    best_dist = dist
                    result = [idx]
                elif dist == best_dist:
                    result.append(idx)
        return result

    def _is_marko(self, fig_idx: int) -> bool:
        """Figura je Marko Kraljevic ako je oznacena W_MARKO/B_MARKO."""
        return self.board[fig_idx] in (W_MARKO, B_MARKO)

    def _check_marko(self, fig_idx: int):
        """
        Ako figura ima sve 4 relikvia i vec je Kraljevic -> postaje Marko.
        """
        piece = self.board[fig_idx]
        if piece not in (W_KING, B_KING, W_MARKO, B_MARKO):
            return
        received = self.relic_set.get(fig_idx, set())
        if MARKO_RELICS.issubset(received):
            if piece in (W_KING, W_MARKO):
                self.board[fig_idx] = W_MARKO
            else:
                self.board[fig_idx] = B_MARKO


    def zobrist_hash(self):
        h = 0
        for i, p in enumerate(self.board):
            if p and p in ZOBRIST: h ^= ZOBRIST[p][i]
        if self.turn == BLACK: h ^= ZOBRIST_TURN
        return h

    def count_pieces(self):
        wm = sum(1 for p in self.board if p == W_MAN)
        wk = sum(1 for p in self.board if p in (W_KING, W_MARKO))
        bm = sum(1 for p in self.board if p == B_MAN)
        bk = sum(1 for p in self.board if p in (B_KING, B_MARKO))
        return wm, wk, bm, bk


# ── Potezi ───────────────────────────────────
class Move:
    def __init__(self, path, captures=None):
        self.path     = path
        self.captures = captures or []

    def from_idx(self): return self.path[0]
    def to_idx(self):   return self.path[-1]

    def __repr__(self):
        return f"{idx_to_rc(self.path[0])}→{idx_to_rc(self.path[-1])}"


def _get_captures(board, idx, turn, visited=None, effects=None, wobble=None):
    """Rekurzivno generiše sve lance jedenja sa pozicije idx."""
    if visited  is None: visited  = set()
    if effects  is None: effects  = {}
    if wobble   is None: wobble   = {}

    piece   = board[idx]
    is_king = piece in (W_KING, B_KING, W_MARKO, B_MARKO)
    enemy   = (B_MAN, B_KING, B_MARKO) if turn == WHITE else (W_MAN, W_KING, W_MARKO)
    row, col = idx_to_rc(idx)
    result  = []

    if is_king:
        dirs = [(-1,-1),(-1,1),(1,-1),(1,1)]
    elif turn == WHITE:
        dirs = [(-1,-1),(-1,1)]
    else:
        dirs = [(1,-1),(1,1)]

    for dr, dc in dirs:
        if is_king:
            mr, mc = row+dr, col+dc
            while 0 <= mr < 8 and 0 <= mc < 8:
                if not is_dark(mr, mc): break
                midx = rc_to_idx(mr, mc)
                if board[midx] in enemy and midx not in visited:
                    if _has_effect(effects, midx, Relic.TOKA):
                        break  # Toka zastita
                    lr, lc = mr+dr, mc+dc
                    while 0 <= lr < 8 and 0 <= lc < 8 and is_dark(lr, lc):
                        lidx = rc_to_idx(lr, lc)
                        if board[lidx] != EMPTY: break
                        nb = board[:]
                        nb[lidx] = nb[idx]; nb[idx] = EMPTY; nb[midx] = EMPTY
                        cont = _get_captures(nb, lidx, turn, visited | {midx}, effects, wobble)
                        if cont:
                            for m in cont:
                                result.append(Move([idx]+m.path, [midx]+m.captures))
                        else:
                            result.append(Move([idx, lidx], [midx]))
                        lr += dr; lc += dc
                    break
                elif board[midx] != EMPTY:
                    break
                mr += dr; mc += dc
        else:
            if wobble.get(idx, 0) > 0:
                continue  # Mesina -- kolebanje

            mr, mc = row+dr, col+dc
            jr, jc = row+2*dr, col+2*dc
            if not (0<=mr<8 and 0<=mc<8): continue
            midx = rc_to_idx(mr, mc)
            if board[midx] in enemy and midx not in visited:
                if _has_effect(effects, midx, Relic.TOKA):
                    continue  # Toka zastita

                if 0<=jr<8 and 0<=jc<8 and is_dark(jr,jc):
                    jidx = rc_to_idx(jr, jc)
                    if board[jidx] == EMPTY:
                        nb = board[:]
                        nb[jidx] = nb[idx]; nb[idx] = EMPTY; nb[midx] = EMPTY
                        cont = _get_captures(nb, jidx, turn, visited | {midx}, effects, wobble)
                        if cont:
                            for m in cont:
                                result.append(Move([idx]+m.path, [midx]+m.captures))
                        else:
                            result.append(Move([idx, jidx], [midx]))
    return result



def _has_effect(effects, idx, relic):
    """Helper: da li figura na idx ima dati efekat."""
    return any(e.relic == relic for e in effects.get(idx, []))


def _get_topuz_captures(board, idx, turn, effects=None):
    """
    Topuz relikvia (spec §4): figura ulazi direktno na neprijateljsko polje.
    Vraca listu Move objekata gdje je to_idx = polje neprijatelja.
    Primenjuje se samo na figuru koja ima Topuz efekat.
    """
    if effects is None: effects = {}
    if not _has_effect(effects, idx, Relic.TOPUZ):
        return []

    piece   = board[idx]
    is_king = piece in (W_KING, B_KING, W_MARKO, B_MARKO)
    enemy   = (B_MAN, B_KING, B_MARKO) if turn == WHITE else (W_MAN, W_KING, W_MARKO)
    row, col = idx_to_rc(idx)
    result  = []

    if is_king:
        dirs = [(-1,-1),(-1,1),(1,-1),(1,1)]
    elif turn == WHITE:
        dirs = [(-1,-1),(-1,1)]
    else:
        dirs = [(1,-1),(1,1)]

    for dr, dc in dirs:
        if is_king:
            # Kralj gleda duz dijagonale do prvog zauzetog polja
            nr, nc = row+dr, col+dc
            while 0<=nr<8 and 0<=nc<8 and is_dark(nr,nc):
                nidx = rc_to_idx(nr, nc)
                if board[nidx] in enemy:
                    if not _has_effect(effects, nidx, Relic.TOKA):
                        result.append(Move([idx, nidx], [nidx]))
                    break
                elif board[nidx] != EMPTY:
                    break
                nr += dr; nc += dc
        else:
            nr, nc = row+dr, col+dc
            if not (0<=nr<8 and 0<=nc<8 and is_dark(nr,nc)):
                continue
            nidx = rc_to_idx(nr, nc)
            if board[nidx] in enemy:
                if not _has_effect(effects, nidx, Relic.TOKA):
                    result.append(Move([idx, nidx], [nidx]))

    return result



def _get_sarac_moves(board, idx, turn, effects=None):
    """
    Sarac relikvia (spec §4): figura moze jednom preskociti sopstvenu figuru
    radi pozicioniranja (bez jedenja).
    Vraca listu Move objekata gdje figura prelazi preko svoje figure.
    """
    if effects is None: effects = {}
    if not _has_effect(effects, idx, Relic.SARAC):
        return []

    piece   = board[idx]
    is_king = piece in (W_KING, B_KING, W_MARKO, B_MARKO)
    my      = (W_MAN, W_KING, W_MARKO) if turn == WHITE else (B_MAN, B_KING, B_MARKO)
    enemy   = (B_MAN, B_KING, B_MARKO) if turn == WHITE else (W_MAN, W_KING, W_MARKO)
    row, col = idx_to_rc(idx)
    result  = []

    if is_king:
        dirs = [(-1,-1),(-1,1),(1,-1),(1,1)]
    elif turn == WHITE:
        dirs = [(-1,-1),(-1,1)]
    else:
        dirs = [(1,-1),(1,1)]

    for dr, dc in dirs:
        # Trazi sopstvenu figuru u ovom pravcu
        nr, nc = row+dr, col+dc
        while 0<=nr<8 and 0<=nc<8 and is_dark(nr,nc):
            nidx = rc_to_idx(nr, nc)
            if board[nidx] in my:
                # Pronadjena sopstvena figura -- preskoci je
                jr, jc = nr+dr, nc+dc
                if 0<=jr<8 and 0<=jc<8 and is_dark(jr,jc):
                    jidx = rc_to_idx(jr, jc)
                    if board[jidx] == EMPTY:
                        result.append(Move([idx, jidx]))
                break  # bez obzira da li mozemo preskociti, dalje ne gledamo
            elif board[nidx] in enemy:
                break  # protivnik blokira
            elif not is_king:
                break  # Junak gleda samo jedno polje
            nr += dr; nc += dc

    return result


def _get_simple_moves(board, idx, turn, wobble=None):
    if wobble is None: wobble = {}
    piece   = board[idx]
    is_king = piece in (W_KING, B_KING, W_MARKO, B_MARKO)
    my      = (W_MAN, W_KING, W_MARKO) if turn == WHITE else (B_MAN, B_KING, B_MARKO)
    row, col = idx_to_rc(idx)
    dirs = [(-1,-1),(-1,1),(1,-1),(1,1)]
    if not is_king:
        dirs = dirs[2:] if turn == BLACK else dirs[:2]
    result = []
    for dr, dc in dirs:
        if is_king:
            nr, nc = row+dr, col+dc
            while 0<=nr<8 and 0<=nc<8 and is_dark(nr,nc):
                nidx = rc_to_idx(nr, nc)
                if board[nidx] != EMPTY:
                    break  # blokiran -- sopstvena ILI protivnicka figura, stani
                result.append(Move([idx, nidx]))
                nr += dr; nc += dc
        else:
            nr, nc = row+dr, col+dc
            if 0<=nr<8 and 0<=nc<8 and is_dark(nr,nc):
                nidx = rc_to_idx(nr, nc)
                if board[nidx] == EMPTY:
                    result.append(Move([idx, nidx]))
    return result


def get_all_moves(state):
    """
    Svi legalni potezi; jedenje je obavezno.
    Figura sa Topuzom dobija I obicna I direktna jedenja.
    Figura sa Sarcem dobija dodatne pozicione skokove preko sopstvenih.
    """
    my = (W_MAN, W_KING, W_MARKO) if state.turn == WHITE else (B_MAN, B_KING, B_MARKO)
    caps, simples = [], []
    for idx, p in enumerate(state.board):
        if p in my:
            # Regularno jedenje (preskakanje)
            c = _get_captures(state.board, idx, state.turn,
                              effects=state.effects, wobble=state.wobble)
            # Topuz direktno jedenje
            t = _get_topuz_captures(state.board, idx, state.turn,
                                    effects=state.effects)
            combined = c + t
            if combined:
                caps.extend(combined)
            else:
                # Obicni potezi + Sarac skok (nije jedenje, ide u simples)
                s = _get_simple_moves(state.board, idx, state.turn,
                                      wobble=state.wobble)
                sr = _get_sarac_moves(state.board, idx, state.turn,
                                      effects=state.effects)
                simples.extend(s + sr)
    return caps if caps else simples


def apply_move(state, move):
    """
    Primenjuje potez na kopiju stanja.
    Vraca (new_state, needs_relic_choice).
    needs_relic_choice=True znaci figura je stala na brazdu --
    drum se NE puni jos, to se radi tek u apply_relic_choice.
    ns.turn JOS NIJE promenjen kad needs=True.
    """
    ns = state.clone()
    piece = ns.board[move.from_idx()]

    # Ukloni pojedene figure i njihove efekte
    for c in move.captures:
        ns.board[c] = EMPTY
        ns.effects.pop(c, None)
        ns.wobble.pop(c, None)

    # Pomeri efekte i relic_set zajedno sa figurom
    if move.from_idx() in ns.effects:
        ns.effects[move.to_idx()] = ns.effects.pop(move.from_idx())
    if move.from_idx() in ns.wobble:
        ns.wobble[move.to_idx()] = ns.wobble.pop(move.from_idx())
    if move.from_idx() in ns.relic_set:
        ns.relic_set[move.to_idx()] = ns.relic_set.pop(move.from_idx())

    # Topuz: direktno jedenje (to_idx u captures) -- utrosi efekat
    if move.to_idx() in move.captures:
        ns.remove_effect(move.to_idx(), Relic.TOPUZ)

    # Sarac: ako potez nema captures ali preskace polje -- utrosi efekat
    if not move.captures and len(move.path) == 2:
        ns.remove_effect(move.to_idx(), Relic.SARAC)

    ns.board[move.to_idx()]   = piece
    ns.board[move.from_idx()] = EMPTY

    # Promocija redovnim putem
    r, _ = idx_to_rc(move.to_idx())
    promoted = False
    if piece == W_MAN and r == 0: ns.board[move.to_idx()] = W_KING; promoted = True
    if piece == B_MAN and r == 7: ns.board[move.to_idx()] = B_KING; promoted = True
    # Nakon promocije provjeri Marka
    if promoted: ns._check_marko(move.to_idx())

    ns.no_progress = 0 if (move.captures or promoted) else state.no_progress + 1

    # Brazda -- drum se puni i igrač bira TEK u apply_relic_choice
    if move.to_idx() in BRAZDA_IDXS:
        return ns, True  # ns.turn je jos state.turn

    # Normalan potez -- ubaci novu relikvia, promeni red, tick efekte
    ns.push_new_relic()
    next_turn = BLACK if state.turn == WHITE else WHITE
    ns.turn = next_turn
    ns.tick_effects(next_turn)
    return ns, False


def apply_relic_choice(state, fig_idx: int, from_front: bool):
    """
    Poziva se nakon sto igrac/AI izabere relikvia na brazdi.
    VAZNO: prvo uzimamo relikvia iz postojeceg deka (koji je prikazan
    u popupu), a tek onda ubacujemo novu -- da bi igrač dobio ono što vidi.
    """
    ns = state.clone()
    # Uzmi iz deka koji je prikazan u popupu (pre push!)
    relic = ns.pick_relic(from_front=from_front)
    # Sad ubaci novu relikvia u drum
    ns.push_new_relic()
    ns.apply_relic(relic, fig_idx)
    next_turn = BLACK if state.turn == WHITE else WHITE
    ns.turn = next_turn
    ns.tick_effects(next_turn)
    return ns


def is_game_over(state):
    wm,wk,bm,bk = state.count_pieces()
    if wm+wk == 0: return True, BLACK
    if bm+bk == 0: return True, WHITE
    if not get_all_moves(state):
        return True, BLACK if state.turn == WHITE else WHITE
    if state.no_progress >= 40: return True, "draw"
    return False, None


# ── Heuristika ───────────────────────────────
RELIC_VALUE = {
    Relic.TOKA:       0.3,
    Relic.TRI_TOVARA: 1.5,   # promocija je vredna
    Relic.TOPUZ:      0.4,
    Relic.SARAC:      0.2,
    Relic.MESINA:     0.3,
}

def evaluate(state):
    wm,wk,bm,bk = state.count_pieces()
    score = (wm + wk*2.5) - (bm + bk*2.5)
    for idx, p in enumerate(state.board):
        r, _ = idx_to_rc(idx)
        if   p == W_MAN:    score += (7-r)*0.04
        elif p == B_MAN:    score -= r*0.04
        elif p == W_MARKO:  score += 4.0   # Marko je jako vredan
        elif p == B_MARKO:  score -= 4.0
        _, c = idx_to_rc(idx)


        # Ovaj zakomentarisani deo mi je bio zadatak na odbrani projekta u vidu izmene uzivo
        # if (c == 0 or c == 7):
        #     if p == W_MAN or p == W_KING or p == W_MARKO:
        #         score += 2.0
        #     if p == B_MAN or p == B_KING or p == B_MARKO:
        #         score -= 2.0

    # Bonus za aktivne efekte
    for idx, effs in state.effects.items():
        p = state.board[idx]
        for eff in effs:
            val = RELIC_VALUE.get(eff.relic, 0.2)  # eff je FigureEffect objekat ovde
            if p in (W_MAN, W_KING, W_MARKO): score += val
            else:                              score -= val

    # Kazna za kolebanje
    for idx in state.wobble:
        p = state.board[idx]
        if p in (W_MAN, W_KING, W_MARKO): score -= 0.4
        else:                     score += 0.4

    return score


def ai_pick_relic(state, fig_idx: int, ai_color: str) -> bool:
    """
    AI bira front ili rear na osnovu heuristike.
    Vraća True=front, False=rear.
    """
    front_relic = state.drum.peek_front()
    rear_relic  = state.drum.peek_rear()
    if front_relic is None: return True
    if rear_relic  is None: return True

    # Simuliraj oba izbora i uzmi bolji
    ns_front = state.clone()
    ns_front.apply_relic(front_relic, fig_idx)
    score_front = evaluate(ns_front) if ai_color == WHITE else -evaluate(ns_front)

    ns_rear = state.clone()
    ns_rear.apply_relic(rear_relic, fig_idx)
    score_rear = evaluate(ns_rear) if ai_color == WHITE else -evaluate(ns_rear)

    return score_front >= score_rear


# ── Minimax + Alpha-Beta + Iterative Deepening ──
# Alpha je za MAX, Beta je za MIN
# Beli (ja) je MAX a AI je MIN igrac
class AIEngine:
    def __init__(self, time_limit=3.0):
        self.time_limit  = time_limit
        self.tt          = {}          # transpozciona tabela
        self._t0         = 0.0
        self.last_depth  = 0           # poslednja potpuno pretrazena dubina
        self.nodes_searched = 0        # broj pretrazenih cvorova u poslednjem potezu

    def _out_of_time(self):
        return time.time() - self._t0 >= self.time_limit

    def best_move(self, state, ai_color):
        self._t0          = time.time()
        self.tt.clear()
        self.last_depth   = 0
        self.nodes_searched = 0
        moves = get_all_moves(state)
        if not moves: return None
        best = moves[0]
        maxi = (ai_color == WHITE)
        for depth in range(1, 30):
            if self._out_of_time(): break
            try:
                _, mv = self._root(state, depth, maxi, ai_color)
                if mv:
                    best = mv
                    self.last_depth = depth   # ova dubina je potpuno pretrazena
            except TimeoutError:
                break
        return best

    def hint(self, state, ai_color):
        """
        Vraca najbolji potez bez izvrsavanja (hint za igraca).
        Koristi isti Minimax ali sa skracenim vremenom.
        """
        saved_limit = self.time_limit
        self.time_limit = min(1.0, self.time_limit)
        move = self.best_move(state, ai_color)
        self.time_limit = saved_limit
        return move

    def _root(self, state, depth, maxi, ai_color):
        moves = get_all_moves(state)
        bv = float('-inf') if maxi else float('inf')
        bm = moves[0] if moves else None
        a, b = float('-inf'), float('inf')
        for m in moves:
            if self._out_of_time(): raise TimeoutError()
            ns, needs = apply_move(state, m)
            if needs:
                # AI automatski bira
                choice = ai_pick_relic(ns, m.to_idx(), ai_color)
                ns = apply_relic_choice(ns, m.to_idx(), choice)
            v = self._ab(ns, depth-1, a, b, not maxi, ai_color)
            if maxi and v > bv: bv, bm = v, m; a = max(a, v)
            elif not maxi and v < bv: bv, bm = v, m; b = min(b, v)
        return bv, bm

    def _ab(self, state, depth, a, b, maxi, ai_color):
        if self._out_of_time(): raise TimeoutError()
        self.nodes_searched += 1
        zh = state.zobrist_hash()
        if zh in self.tt:
            td, tv, flag = self.tt[zh]
            if td >= depth:
                if flag == 'e': return tv
                if flag == 'l': a = max(a, tv)
                if flag == 'u': b = min(b, tv)
                if a >= b: return tv
        over, winner = is_game_over(state)
        if over:
            if winner == WHITE: return 10000
            if winner == BLACK: return -10000
            return 0
        if depth == 0: return evaluate(state)
        moves = get_all_moves(state)
        oa = a
        if maxi:
            v = float('-inf')
            for m in moves:
                ns, needs = apply_move(state, m)
                if needs:
                    choice = ai_pick_relic(ns, m.to_idx(), ai_color)
                    ns = apply_relic_choice(ns, m.to_idx(), choice)
                v = max(v, self._ab(ns, depth-1, a, b, False, ai_color))
                a = max(a, v)
                if a >= b: break
        else:
            v = float('inf')
            for m in moves:
                ns, needs = apply_move(state, m)
                if needs:
                    choice = ai_pick_relic(ns, m.to_idx(), ai_color)
                    ns = apply_relic_choice(ns, m.to_idx(), choice)
                v = min(v, self._ab(ns, depth-1, a, b, True, ai_color))
                b = min(b, v)
                if a >= b: break
        flag = 'e' if oa < v < b else ('l' if v >= b else 'u')
        self.tt[zh] = (depth, v, flag)
        return v