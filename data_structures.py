"""
Strukture podataka za Junački Megdan.
"""

class Stack:
    """Stek za Undo sistem posto je LIFO"""
    def __init__(self):
        self._data = []

    def push(self, item):
        self._data.append(item)

    def pop(self):
        if self.is_empty():
            raise IndexError("Stek je prazan.")
        return self._data.pop()

    def peek(self):
        if self.is_empty():
            raise IndexError("Stek je prazan.")
        return self._data[-1]

    def is_empty(self):
        return len(self._data) == 0

    def size(self):
        return len(self._data)

    def clear(self):
        self._data.clear()


class Deque:
    """
    Dvostruki red kapaciteta 5 elemenata — Carev drum.
    Nova relikvija ulazi na front; stara rear ispadne ako je pun.
    """
    CAPACITY = 5

    def __init__(self):
        self._data = []  # index 0 = front

    def add_front(self, item):
        if len(self._data) >= self.CAPACITY:
            self._data.pop()  # rear ispada
        self._data.insert(0, item)

    def remove_front(self):
        if self.is_empty():
            raise IndexError("Dek je prazan.")
        return self._data.pop(0)

    def remove_rear(self):
        if self.is_empty():
            raise IndexError("Dek je prazan.")
        return self._data.pop()

    def peek_front(self):
        return self._data[0] if self._data else None

    def peek_rear(self):
        return self._data[-1] if self._data else None

    def is_empty(self):
        return len(self._data) == 0

    def size(self):
        return len(self._data)

    def to_list(self):
        return list(self._data)


class MoveTreeNode:
    """Čvor N-arnog stabla istorije poteza."""
    def __init__(self, move, state_snapshot, parent=None, relic_choice=None, was_undo=False):
        self.move           = move            # Move objekat (ili None za koren)
        self.state_snapshot = state_snapshot  # GameState posle ovog poteza
        self.parent         = parent
        self.children       = []
        self.relic_choice   = relic_choice    # True=front, False=rear, None=nije brazda
        self.was_undo       = was_undo        # Da li je ovaj cvor nastao posle undo-a

    def add_child(self, move, state_snapshot, relic_choice=None, was_undo=False):
        child = MoveTreeNode(move, state_snapshot, parent=self,
                             relic_choice=relic_choice, was_undo=was_undo)
        self.children.append(child)
        return child


class MoveTree:
    """N-arno stablo kompletne istorije partije."""
    def __init__(self):
        self.root    = MoveTreeNode(None, None)
        self.current = self.root

    def record_move(self, move, state_snapshot, relic_choice=None):
        self.current = self.current.add_child(move, state_snapshot,
                                              relic_choice=relic_choice)

    def undo(self):
        if self.current.parent is not None:
            self.current = self.current.parent

    def get_main_line(self):
        """Trenutna aktivna linija od korena do current cvora."""
        path, node = [], self.current
        while node.parent is not None:
            path.append(node)
            node = node.parent
        path.reverse()
        return path

    def get_all_nodes_bfs(self):
        """
        BFS obilazak celog stabla — vraca sve cvorove u redosledu
        otkrivanja (puna hronologija ukljucujuci undo grane).
        """
        result = []
        queue  = [self.root]
        while queue:
            node = queue.pop(0)
            result.append(node)
            for child in node.children:
                queue.append(child)
        return result