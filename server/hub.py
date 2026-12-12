"""WebSocket connections and message delivery (SDD §3.1)."""
import asyncio
import logging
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
                 "[private cards]" if msg_type == protocol.DEALT_HAND else payload)
        await conn.send(protocol.encode(msg_type, **payload))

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
                await self.send(conn, "lobbyState", players=[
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
        finally:
            log.info("DISCONNECT %s", self.label(conn))
            async with self.action_lock:
                player = self.players.pop(conn)
                # This movement-only milestone does not implement reconnection.
                # End the session safely if a participant disconnects mid-game.
                player.connected = False
                if player in self.game_session.players and self.game_session.game_status == "In Progress":
                    self.game_session.game_status = "Finished"
                if self.game_session.game_status == "Waiting" and player in self.game_session.players:
                    self.game_session.players.remove(player)
                if player.name:
                    await self.broadcast("playerLeft", playerName=player.name)
                if not any(p.name for p in self.players.values()):
                    self.game_session = GameSession(self)

