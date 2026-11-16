"""Player state and operations (SDD §3.2)."""
from dataclasses import dataclass, field


@dataclass(eq=False)
class Player:
    name: str = ""
    character: str | None = None
    hand_card: list[str] = field(default_factory=list)
    status: str = "Active"
    turn_order: int | None = None
    move_by_suggestion: bool = False
    has_moved: bool = False
    has_suggested: bool = False
    connected: bool = True

    def has_matching_cards(self, suggestion):
        return any(card in suggestion for card in self.hand_card)

    def eliminate(self):
        self.status = "Eliminated"

    def reset_suggestion_flag(self):
        self.move_by_suggestion = False

    def reset_turn_state(self):
        self.has_moved = False
        self.has_suggested = False
