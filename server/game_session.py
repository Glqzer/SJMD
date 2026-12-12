"""Game initialization, private card dealing, turns, and movement (SDD §3.3)."""
import protocol
from game_map import GameMap, CHARACTERS
from card_handler import CardHandler, WEAPONS


class GameSession:
    def __init__(self, hub):
        self.hub = hub
        self.game_map = GameMap()
        self.game_status = "Waiting"
        self.players = []  # Participant Player objects in character order
        self.card_handler = CardHandler()
        self.pending_suggestion = None
        self.current_turn = 0
        self.winner = None

    def get_player_by_character(self, character):
        return next((p for p in self.players if p.character == character), None)

    def current_connection(self):
        return self.hub.get_connection(self.players[self.current_turn]) if self.players else None

    async def reject(self, conn, reason):
        await self.hub.send(conn, protocol.INVALID_ACTION, reason=reason)
        return False

    async def add_player(self, conn, name):
        """Register a participant in the waiting session, or reattach a
        disconnected participant with the same name (SDD addPlayer)."""
        if not isinstance(name, str) or not name.strip():
            await self.reject(conn, "playerName is required")
            return None
        name = name.strip()
        existing = next((p for p in self.players if p.name == name and not p.connected), None)
        if existing is not None and not self.hub.players[conn].name:
            return await self.reconnect_player(conn, existing)
        if self.game_status != "Waiting":
            await self.reject(conn, "Game already started")
            return None
        player = self.hub.players[conn]
        if any(p is not player and p.name == name for p in self.players):
            await self.reject(conn, "Player name already taken")
            return None
        if player not in self.players and len(self.players) >= 6:
            await self.reject(conn, "Game is full")
            return None
        if player.name and player.name != name:
            await self.reject(conn, "You already joined with another name")
            return None
        player.name = name
        if player not in self.players:
            self.players.append(player)
        await self.hub.broadcast(protocol.PLAYER_JOINED,
                                 playerName=player.name, character=player.character)
        return player

    async def reconnect_player(self, conn, player):
        """Attach a new connection to a disconnected player's seat (SRS Availability)."""
        self.hub.players[conn] = player
        player.connected = True
        await self.hub.send(conn, protocol.GAME_STATE, **self.game_state_for(player))
        await self.hub.broadcast(protocol.PLAYER_REJOINED, playerName=player.name)
        return player

    async def handle_disconnect(self, player):
        """Called by the Hub when a connection closes.

        In the lobby the player is removed. Once the game has started they keep
        their seat, cards and position so they can rejoin by name; the game
        waits for them if it is their turn or they must disprove.
        """
        player.connected = False
        if player not in self.players:
            return
        if self.game_status == "Waiting":
            self.players.remove(player)
        if player.name:
            await self.hub.broadcast(protocol.PLAYER_LEFT, playerName=player.name)

    def game_state_for(self, player):
        """Everything a rejoining client needs to redraw the game. Only this
        player's private information (hand, pending disprove) is included."""
        current = self.players[self.current_turn] if self.players else None
        pending = self.pending_suggestion
        state = {
            "gameStatus": self.game_status,
            "playerName": player.name,
            "character": player.character,
            "turnOrder": [dict(name=p.name, character=p.character, turn_order=p.turn_order,
                               status=p.status, connected=p.connected) for p in self.players],
            "positions": dict(self.game_map.character_positions),
            "weaponPositions": dict(self.game_map.weapon_positions),
            "hand": list(player.hand_card),
            "currentPlayer": current.name if current else None,
            "hasMoved": player.has_moved,
            "hasSuggested": player.has_suggested,
            "moveBySuggestion": player.move_by_suggestion,
            "validMoves": [],
            "waitingOnDisprove": pending["disprover"].name if pending else None,
            "requestDisprove": None,
            "winner": self.winner.name if self.winner else None,
            "caseFile": self.card_handler.get_case_file() if self.game_status == "Finished" else None,
        }
        if self.game_status == "In Progress" and current is player and not player.has_moved:
            state["validMoves"] = self.game_map.get_valid_moves(player.character)
        if pending and pending["disprover"] is player:
            state["requestDisprove"] = {"suggestion": pending["suggestion"],
                                        "matchingCards": pending["matching_cards"]}
        return state

    async def select_character(self, player, character):
        """Assign a unique available character (SDD selectCharacter)."""
        conn = self.hub.get_connection(player)
        if self.game_status != "Waiting" or player not in self.players:
            return await self.reject(conn, "Character selection not allowed")
        if character not in CHARACTERS:
            return await self.reject(conn, "Invalid character")
        if any(p is not player and p.character == character for p in self.players):
            return await self.reject(conn, f"{character} is already taken")
        player.character = character
        await self.hub.broadcast(protocol.CHARACTER_SELECTED,
                                 playerName=player.name, character=character)
        return True

    async def start_game(self, conn):
        if self.game_status != "Waiting":
            return await self.reject(conn, "Game already started")
        if self.hub.players.get(conn) not in self.players:
            return await self.reject(conn, "Join the game first")
        if not 2 <= len(self.players) <= 6:
            return await self.reject(conn, "Two to six players must join")
        # Preserve the existing lobby rule: all registered players must be ready.
        if any(p.character not in CHARACTERS for p in self.players):
            return await self.reject(conn, "All players must select a character")

        self.game_map.initialize_positions()
        self.game_map.place_weapons(WEAPONS)
        self.players.sort(key=lambda p: CHARACTERS.index(p.character))
        order = []
        for index, player in enumerate(self.players, start=1):
            player.turn_order = index
            player.reset_turn_state()
            order.append(dict(name=player.name, character=player.character, turn_order=index))

        # SDD §4.1: build the secret case file and deal before announcing the game.
        self.card_handler.initialize_deck()
        self.card_handler.generate_case_file()
        self.card_handler.shuffle_cards()
        self.card_handler.deal_cards(self.players)
        self.game_status = "In Progress"
        self.current_turn = 0
        await self.hub.broadcast(protocol.GAME_STARTED, turnOrder=order,
                                 weaponPositions=dict(self.game_map.weapon_positions))
        for player in self.players:
            await self.hub.send_to_player(player, protocol.DEALT_HAND,
                                          cards=player.hand_card)
        await self.announce_turn()
        return True

    async def announce_turn(self):
        conn = self.current_connection()
        player = self.hub.players[conn]
        await self.hub.broadcast(protocol.TURN_CHANGED, player=player.name)
        await self.hub.send_to_player(player, protocol.YOUR_TURN,
                            validMoves=self.game_map.get_valid_moves(player.character))

    async def move_player(self, conn, destination):
        if self.game_status != "In Progress" or conn != self.current_connection():
            return await self.reject(conn, "It is not your turn")
        player = self.hub.players[conn]
        if player.status != "Active" or self.pending_suggestion is not None:
            return await self.reject(conn, "Move not allowed")
        if player.has_moved:
            return await self.reject(conn, "You already moved this turn")
        if not self.game_map.is_valid_move(player.character, destination):
            return await self.reject(conn, "Illegal move")
        self.game_map.move_character(player.character, destination)
        player.has_moved = True
        player.reset_suggestion_flag()
        await self.hub.broadcast(protocol.CHARACTER_MOVED,
                                 character=player.character, location=destination)
        return True

    async def end_turn(self, conn):
        if self.game_status != "In Progress" or conn != self.current_connection():
            return await self.reject(conn, "It is not your turn")
        player = self.hub.players[conn]
        if player.status != "Active" or self.pending_suggestion is not None:
            return await self.reject(conn, "Cannot end turn now")
        location = self.game_map.get_character_location(player.character)
        if not player.has_moved and not self.game_map.is_room(location):
            return await self.reject(conn, "You must move from the hallway into a room")
        player.reset_suggestion_flag()
        return await self.next_turn()

    async def next_turn(self):
        """Advance to the next active player (SDD §3.3.4)."""
        if self.game_status != "In Progress" or not self.players:
            return False
        for offset in range(1, len(self.players) + 1):
            index = (self.current_turn + offset) % len(self.players)
            if self.players[index].status == "Active":
                self.current_turn = index
                self.players[index].reset_turn_state()
                await self.announce_turn()
                return True
        return False  # Unreachable in practice: check_game_over() ends the game first.

    def can_suggest(self, player):
        """SDD §3.3.4: enter a room or be moved there by a suggestion."""
        return (not player.has_suggested
                and self.game_map.is_room(self.game_map.get_character_location(player.character))
                and (player.has_moved or player.move_by_suggestion))

    async def make_suggestion(self, conn, suspect, weapon):
        player = self.hub.players.get(conn)
        if (self.game_status != "In Progress" or player is None
                or conn != self.current_connection() or player.status != "Active"
                or self.pending_suggestion is not None or not self.can_suggest(player)
                or suspect not in CHARACTERS or weapon not in WEAPONS):
            return await self.reject(conn, "Suggestion not allowed")
        room = self.game_map.get_character_location(player.character)
        self.game_map.move_character(suspect, room)
        self.game_map.move_weapon(weapon, room)  # clients mirror this from suggestionMade
        owner = self.get_player_by_character(suspect)
        if owner is not None and owner is not player:
            owner.move_by_suggestion = True
        player.has_suggested = True
        await self.hub.broadcast(protocol.SUGGESTION_MADE, player=player.name,
                                 suspect=suspect, weapon=weapon, room=room)
        await self.hub.broadcast(protocol.CHARACTER_MOVED, character=suspect, location=room)
        suggestion = [suspect, weapon, room]
        for offset in range(1, len(self.players)):
            other = self.players[(self.current_turn + offset) % len(self.players)]
            matching = self.card_handler.find_matching_cards(other, suggestion)
            if not matching:
                await self.hub.broadcast(protocol.CANNOT_DISPROVE, player=other.name)
                continue
            self.pending_suggestion = {"suggester": player, "disprover": other,
                                       "suggestion": suggestion, "matching_cards": matching}
            await self.hub.send_to_player(other, protocol.REQUEST_DISPROVE,
                                          suggestion=suggestion, matchingCards=matching)
            return True
        return True

    async def handle_disprove(self, conn, card):
        pending = self.pending_suggestion
        player = self.hub.players.get(conn)
        if (self.game_status != "In Progress" or pending is None or player is None
                or player is not pending["disprover"] or card not in pending["matching_cards"]):
            return await self.reject(conn, "Invalid card or disprove response")
        await self.hub.send_to_player(pending["suggester"], protocol.CARD_SHOWN,
                                      card=card, shownBy=player.name)
        await self.hub.broadcast(protocol.SUGGESTION_DISPROVED, disprovingPlayer=player.name)
        self.pending_suggestion = None
        return True

    async def make_accusation(self, conn, suspect, weapon, room):
        """UC-03: validate, compare with case file, and finish or eliminate."""
        player = self.hub.players.get(conn)
        if (self.game_status != "In Progress" or player is None
                or conn != self.current_connection() or player.status != "Active"
                or self.pending_suggestion is not None
                or suspect not in CHARACTERS or weapon not in WEAPONS
                or not self.game_map.is_room(room)):
            return await self.reject(conn, "Accusation not allowed")
        await self.hub.broadcast(protocol.ACCUSATION_MADE, player=player.name,
                                 suspect=suspect, weapon=weapon, room=room)
        correct = self.card_handler.check_accusation(suspect, weapon, room)
        if correct:
            self.game_status = "Finished"
            self.winner = player
            case_file = self.card_handler.get_case_file()
            await self.hub.send_to_player(player, protocol.ACCUSATION_RESULT,
                                          correct=True, caseFile=case_file)
            await self.hub.broadcast(protocol.GAME_WON, player=player.name,
                                     caseFile=case_file)
        else:
            player.eliminate()
            # Do not disclose the solution until the game ends.
            await self.hub.send_to_player(player, protocol.ACCUSATION_RESULT,
                                          correct=False, caseFile=None)
            await self.hub.broadcast(protocol.PLAYER_ELIMINATED, player=player.name)
            if not await self.check_game_over():
                await self.next_turn()
        return correct

    async def check_game_over(self):
        """The last active player wins, even without a correct accusation."""
        active = [p for p in self.players if p.status == "Active"]
        if self.game_status != "In Progress" or len(active) != 1:
            return False
        self.game_status = "Finished"
        self.winner = active[0]
        await self.hub.broadcast(protocol.GAME_WON, player=active[0].name,
                                 caseFile=self.card_handler.get_case_file())
        return True
