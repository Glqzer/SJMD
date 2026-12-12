"""WebSocket connections and message delivery (SDD §3.1)."""
import asyncio
import logging
from websockets.exceptions import ConnectionClosed

import protocol
from handlers import HANDLERS
from game_session import GameSession
from player import Player

log = logging.getLogger("clueless")

class Hub:
    """Tracks connected players and implements the two delivery paths in the SRS:
    server -> specific client (send) and server -> all clients (broadcast)."""

    def __init__(self):
        self.players = {}  # connection -> Player
        self.game_session = GameSession(self)
        self.action_lock = asyncio.Lock()

    def label(self, conn):
        player = self.players.get(conn)
        return (player.name if player and player.name else f"conn-{id(conn) % 10000}")

    def get_connection(self, player):
        return next((conn for conn, p in self.players.items() if p is player), None)

    async def send_to_player(self, player, msg_type, **payload):
        conn = self.get_connection(player)
        if conn is not None:
            await self.send(conn, msg_type, **payload)

    async def send(self, conn, msg_type, **payload):
        log.info("SEND  -> %-12s %s %s", self.label(conn), msg_type,
                 "[private cards]" if msg_type in (protocol.DEALT_HAND, protocol.GAME_STATE) else payload)
        try:
            await conn.send(protocol.encode(msg_type, **payload))
        except ConnectionClosed:
            # The recipient just dropped; their own handler cleans up. Never let
            # this abort the action of the player whose message we are handling.
            log.info("SEND  -> %-12s failed: connection closed", self.label(conn))

    async def broadcast(self, msg_type, **payload):
        log.info("BCAST -> ALL(%d)      %s %s", len(self.players), msg_type, payload)
        raw = protocol.encode(msg_type, **payload)
        await asyncio.gather(*(c.send(raw) for c in self.players), return_exceptions=True)

    async def handle(self, conn):
        self.players[conn] = Player()
        log.info("CONNECT %s", self.label(conn))
        try:
            # A new browser needs the players who joined before it connected.
            async with self.action_lock:
                await self.send(conn, protocol.LOBBY_STATE, players=[
                    {"playerName": p.name, "character": p.character}
                    for p in self.players.values() if p.name
                ])
            async for raw in conn:
                try:
                    msg_type, payload = protocol.decode(raw)
                except ValueError as e:
                    await self.send(conn, protocol.INVALID_ACTION, reason=f"bad message: {e}")
                    continue
                log.info("RECV  <- %-12s %s %s", self.label(conn), msg_type, payload)
                handler = HANDLERS.get(msg_type)
                if handler is None:
                    await self.send(conn, protocol.INVALID_ACTION, reason=f"unknown type {msg_type}")
                else:
                    async with self.action_lock:
                        await handler(self, conn, payload)
        except ConnectionClosed:
            # A browser closed without a clean goodbye (tab killed, network
            # dropped). Normal for a game; cleanup happens below.
            pass
        finally:
            log.info("DISCONNECT %s", self.label(conn))
            async with self.action_lock:
                player = self.players.pop(conn)
                if player in self.game_session.players:
                    # Mid-game the player keeps their seat and can rejoin by name.
                    await self.game_session.handle_disconnect(player)
                elif player.name:
                    await self.broadcast(protocol.PLAYER_LEFT, playerName=player.name)
                if not any(p.name for p in self.players.values()):
                    # Everyone has left: start a fresh game for the next visitors.
                    self.game_session = GameSession(self)

