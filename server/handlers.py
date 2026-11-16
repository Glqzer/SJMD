"""Stub handlers, one per client -> server message (SRS §2.4).

For the skeletal increment each handler only needs to log the message and send
back the SRS-defined responses with canned data -- no game rules yet. Real
logic (board, case file, turn order, rule checks) comes in the minimal increment.

Each handler gets:
    hub      -- the Hub from main.py: hub.send(conn, ...) / hub.broadcast(...)
    conn     -- the sender's connection; hub.players[conn] is their Player record
    payload  -- the decoded payload dict

Working examples: handle_join_game, handle_chat_message.
Everything marked TODO(server) is open for a team member to pick up.
"""

from protocol import *


async def handle_join_game(hub, conn, payload):
    await hub.game_session.add_player(conn, payload.get("playerName", ""))


async def handle_select_character(hub, conn, payload):
    await hub.game_session.select_character(hub.players[conn], payload.get("character"))


async def handle_start_game(hub, conn, payload):
    await hub.game_session.start_game(conn)


async def handle_move_request(hub, conn, payload):
    await hub.game_session.move_player(conn, payload.get("destination"))


async def handle_make_suggestion(hub, conn, payload):
    await hub.game_session.make_suggestion(conn, payload.get("suspect"), payload.get("weapon"))


async def handle_disprove_response(hub, conn, payload):
    await hub.game_session.handle_disprove(conn, payload.get("card"))


async def handle_make_accusation(hub, conn, payload):
    await hub.game_session.make_accusation(conn, payload.get("suspect"),
                                          payload.get("weapon"), payload.get("room"))


async def handle_end_turn(hub, conn, payload):
    await hub.game_session.end_turn(conn)


async def handle_chat_message(hub, conn, payload):
    sender = hub.players[conn].name or "anonymous"
    await hub.broadcast(CHAT_BROADCAST, sender=sender, text=payload.get("text", ""))


HANDLERS = {
    JOIN_GAME: handle_join_game,
    SELECT_CHARACTER: handle_select_character,
    START_GAME: handle_start_game,
    MOVE_REQUEST: handle_move_request,
    MAKE_SUGGESTION: handle_make_suggestion,
    DISPROVE_RESPONSE: handle_disprove_response,
    MAKE_ACCUSATION: handle_make_accusation,
    END_TURN: handle_end_turn,
    CHAT_MESSAGE: handle_chat_message,
}
