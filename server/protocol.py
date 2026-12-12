"""Clue-Less message protocol (SRS §2.4).

Transport: JSON over a WebSocket at ws://<host>:<port>/ws
Every message, in both directions, uses the same envelope:

    {"type": "<messageName>", "payload": {...}}

The constants below are the single source of truth for message names.
The client mirrors them in client/client.js -- keep the two in sync.

TODO(docs): Add the transport + envelope description above to the SRS §2.4.
TODO(docs): These messages are implemented but not yet in the SRS:
    - lobbyState (specific client): players already in the lobby, sent on connect
    - characterSelected (all clients): a character was taken, so others' pickers update
    - playerLeft (all clients): a player disconnected (mid-game they keep their seat)
    - playerRejoined (all clients): a disconnected player reconnected by name
    - gameState (specific client): full state sync for a rejoining player (Availability NFR)
  (stayInRoom is not needed: a player moved by a suggestion simply suggests without moving.)
"""

import json

# --- Client -> Server -------------------------------------------------------
JOIN_GAME = "joinGame"                    # {playerName}
SELECT_CHARACTER = "selectCharacter"      # {character}
START_GAME = "startGame"                  # {}
MOVE_REQUEST = "moveRequest"              # {destination}
MAKE_SUGGESTION = "makeSuggestion"        # {suspect, weapon}
DISPROVE_RESPONSE = "disproveResponse"    # {card}
MAKE_ACCUSATION = "makeAccusation"        # {suspect, weapon, room}
END_TURN = "endTurn"                      # {}
CHAT_MESSAGE = "chatMessage"              # {text}

# --- Server -> Specific Client ---------------------------------------------
DEALT_HAND = "dealtHand"                  # {cards}
YOUR_TURN = "yourTurn"                    # {validMoves}
REQUEST_DISPROVE = "requestDisprove"      # {suggestion, matchingCards}
CARD_SHOWN = "cardShown"                  # {card, shownBy}
ACCUSATION_RESULT = "accusationResult"    # {correct, caseFile}
INVALID_ACTION = "invalidAction"          # {reason}
LOBBY_STATE = "lobbyState"                # {players: [{playerName, character}]} -- sent on connect
GAME_STATE = "gameState"                  # full state for a player who rejoins mid-game (see GameSession.game_state_for)

# --- Server -> All Clients --------------------------------------------------
PLAYER_JOINED = "playerJoined"            # {playerName, character}
CHARACTER_SELECTED = "characterSelected"  # {playerName, character}
GAME_STARTED = "gameStarted"              # {turnOrder: [{name, character, turn_order}], weaponPositions: {weapon: room}}
CHARACTER_MOVED = "characterMoved"        # {character, location}
SUGGESTION_MADE = "suggestionMade"        # {player, suspect, weapon, room}
SUGGESTION_DISPROVED = "suggestionDisproved"  # {disprovingPlayer}
CANNOT_DISPROVE = "cannotDisprove"        # {player}
ACCUSATION_MADE = "accusationMade"        # {player, suspect, weapon, room}
PLAYER_ELIMINATED = "playerEliminated"    # {player}
GAME_WON = "gameWon"                      # {player, caseFile}
TURN_CHANGED = "turnChanged"              # {player}
CHAT_BROADCAST = "chatBroadcast"          # {sender, text}
PLAYER_LEFT = "playerLeft"                # {playerName} -- a player disconnected
PLAYER_REJOINED = "playerRejoined"        # {playerName} -- a disconnected player came back mid-game


def encode(msg_type, **payload):
    return json.dumps({"type": msg_type, "payload": payload})


def decode(raw):
    """Return (type, payload). Raises ValueError on a malformed message."""
    msg = json.loads(raw)
    if not isinstance(msg, dict) or "type" not in msg:
        raise ValueError("message must be an object with a 'type' field")
    return msg["type"], msg.get("payload") or {}
