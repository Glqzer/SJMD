"""Deck and secret case file operations (SDD §3.5)."""
import random
from game_map import CHARACTERS, ROOM_ROWS

# Suspect IDs match the client dropdown values; weapons and rooms use display names.
WEAPONS = ("Candlestick", "Knife", "Lead Pipe", "Revolver", "Rope", "Wrench")
ROOMS = tuple(room for row in ROOM_ROWS for room in row)


class CardHandler:
    def __init__(self):
        self.deck = []
        self.case_file = []

    def initialize_deck(self):
        self.deck = list(CHARACTERS) + list(WEAPONS) + list(ROOMS)
        self.case_file = []

    def generate_case_file(self):
        if len(self.deck) != 21 or self.case_file:
            raise ValueError("Initialize a fresh deck first")
        self.case_file = [random.choice(CHARACTERS), random.choice(WEAPONS), random.choice(ROOMS)]
        for card in self.case_file:
            self.deck.remove(card)

    def shuffle_cards(self):
        random.shuffle(self.deck)

    def deal_cards(self, players):
        if not 2 <= len(players) <= 6 or len(self.case_file) != 3:
            raise ValueError("Generate the case file and provide two to six players")
        for player in players:
            player.hand_card.clear()
        for index, card in enumerate(self.deck):
            players[index % len(players)].hand_card.append(card)

    def find_matching_cards(self, player, suggestion):
        return [card for card in player.hand_card if card in suggestion]

    def check_accusation(self, suspect, weapon, room):
        return self.case_file == [suspect, weapon, room]

    def get_case_file(self):
        return self.case_file.copy()
