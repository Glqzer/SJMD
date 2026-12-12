"""One handler per client -> server message (SRS §2.4).

Each handler unpacks the payload and forwards it to GameSession, which enforces
the rules and sends the responses (SDD §1.4). Chat is relayed directly.

Each handler gets:
    hub      -- the Hub: hub.send(conn, ...) / hub.broadcast(...) / hub.game_session
    conn     -- the sender's connection; hub.players[conn] is their Player record
    payload  -- the decoded payload dict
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
