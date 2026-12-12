"""Board layout and movement rules (SDD section 3.4)."""
import random

ROOM_ROWS = (
    ("Study", "Hall", "Lounge"),
    ("Library", "Billiard Room", "Dining Room"),
    ("Conservatory", "Ballroom", "Kitchen"),
)
CHARACTERS = ("scarlet", "mustard", "white", "green", "peacock", "plum")
STARTING_POSITIONS = {
    "scarlet": "Hall–Lounge", "mustard": "Lounge–Dining Room",
    "white": "Ballroom–Kitchen", "green": "Conservatory–Ballroom",
    "peacock": "Library–Conservatory", "plum": "Study–Library",
}


class GameMap:
    def __init__(self):
        self.rooms = [room for row in ROOM_ROWS for room in row]
        self.hallways = []
        self.connections = {room: [] for room in self.rooms}
        self.secret_passages = {
            "Study": "Kitchen", "Kitchen": "Study",
            "Lounge": "Conservatory", "Conservatory": "Lounge",
        }
        for r, row in enumerate(ROOM_ROWS):
            for c, room in enumerate(row):
                if c < 2:
                    self._add_hallway(room, row[c + 1])
                if r < 2:
                    self._add_hallway(room, ROOM_ROWS[r + 1][c])
        self.starting_positions = STARTING_POSITIONS.copy()
        self.initialize_positions()

    def _add_hallway(self, a, b):
        hallway = f"{a}–{b}"
        self.hallways.append(hallway)
        self.connections[hallway] = [a, b]
        self.connections[a].append(hallway)
        self.connections[b].append(hallway)

    def initialize_positions(self):
        self.character_positions = self.starting_positions.copy()
        self.weapon_positions = {}

    def place_weapons(self, weapons, rng=random):
        """Put each weapon in a different random room at game start (optional
        feature from the Clue-Less spec: show weapons on the board)."""
        self.weapon_positions = dict(zip(weapons, rng.sample(self.rooms, len(weapons))))

    def move_weapon(self, weapon, room):
        """A suggestion brings the named weapon into the suggester's room."""
        self.weapon_positions[weapon] = room

    def get_character_location(self, character):
        return self.character_positions.get(character)

    def is_room(self, location):
        return location in self.rooms

    def is_valid_move(self, character, destination):
        if not isinstance(destination, str):
            return False
        current = self.get_character_location(character)
        if current is None or destination not in self.connections:
            return False
        if destination in self.hallways and any(
            other != character and location == destination
            for other, location in self.character_positions.items()
        ):
            return False
        return (destination in self.connections[current]
                or self.secret_passages.get(current) == destination)

    def get_valid_moves(self, character):
        current = self.get_character_location(character)
        candidates = list(self.connections.get(current, []))
        if current in self.secret_passages:
            candidates.append(self.secret_passages[current])
        return [dest for dest in candidates if self.is_valid_move(character, dest)]

    def move_character(self, character, destination):
        """Update a position after GameSession validates the action."""
        self.character_positions[character] = destination
