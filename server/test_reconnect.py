"""Reconnection (SRS Availability) and safe static file serving.

Run with python server/test_reconnect.py from the project root.
"""
import asyncio
import json
import unittest
from types import SimpleNamespace
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from hub import Hub
from main import serve_static


async def send(client, kind, **payload):
    await client.send(json.dumps({'type': kind, 'payload': payload}))


async def receive(client, kind):
    while True:
        msg = json.loads(await asyncio.wait_for(client.recv(), 2))
        if msg['type'] == kind:
            return msg['payload']


async def receive_for(client, kind, name):
    """Skip broadcasts about other players (e.g. an earlier playerJoined)."""
    while (payload := await receive(client, kind))['playerName'] != name:
        pass
    return payload


async def join(client, name, character):
    await send(client, 'joinGame', playerName=name)
    await receive_for(client, 'playerJoined', name)
    await send(client, 'selectCharacter', character=character)
    await receive_for(client, 'characterSelected', name)


class ReconnectTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hub = Hub()
        self.server = await serve(self.hub.handle, '127.0.0.1', 0).__aenter__()
        self.url = f'ws://127.0.0.1:{self.server.sockets[0].getsockname()[1]}/ws'

    async def asyncTearDown(self):
        self.server.close()
        await self.server.wait_closed()

    async def start_two_player_game(self):
        a, b = await connect(self.url), await connect(self.url)
        await join(a, 'A', 'scarlet')   # Scarlet goes first
        await join(b, 'B', 'mustard')
        await send(a, 'startGame')
        hand = (await receive(a, 'dealtHand'))['cards']
        await receive(a, 'yourTurn')
        return a, b, hand

    async def test_disconnect_keeps_game_and_rejoin_restores_state(self):
        a, b, hand = await self.start_two_player_game()
        session = self.hub.game_session
        await a.close()
        self.assertEqual((await receive(b, 'playerLeft'))['playerName'], 'A')
        self.assertEqual(session.game_status, 'In Progress')

        # Someone else cannot take A's seat while the game runs...
        async with connect(self.url) as stranger:
            await send(stranger, 'joinGame', playerName='Z')
            self.assertIn('already started', (await receive(stranger, 'invalidAction'))['reason'])

        # ...but A can rejoin by name and gets the full private state back.
        a2 = await connect(self.url)
        await send(a2, 'joinGame', playerName='A')
        state = await receive(a2, 'gameState')
        self.assertEqual(state['playerName'], 'A')
        self.assertEqual(state['character'], 'scarlet')
        self.assertEqual(state['hand'], hand)
        self.assertEqual(state['currentPlayer'], 'A')
        self.assertEqual(state['positions']['scarlet'], 'Hall–Lounge')
        self.assertCountEqual(state['validMoves'], ['Hall', 'Lounge'])
        self.assertIsNone(state['caseFile'])
        self.assertEqual((await receive(b, 'playerRejoined'))['playerName'], 'A')

        # The rejoined connection controls A's seat.
        await send(a2, 'moveRequest', destination='Hall')
        moved = await receive(b, 'characterMoved')
        self.assertEqual(moved, {'character': 'scarlet', 'location': 'Hall'})
        await a2.close(); await b.close()

    async def test_rejoin_restores_pending_disprove(self):
        a, b, _ = await self.start_two_player_game()
        session = self.hub.game_session
        p_a, p_b = session.players
        p_b.hand_card = ['Rope']; p_a.hand_card = []
        await send(a, 'moveRequest', destination='Lounge')
        await receive(a, 'characterMoved')
        await b.close()
        await receive(a, 'playerLeft')
        await send(a, 'makeSuggestion', suspect='white', weapon='Rope')
        await receive(a, 'suggestionMade')

        b2 = await connect(self.url)
        await send(b2, 'joinGame', playerName='B')
        state = await receive(b2, 'gameState')
        self.assertEqual(state['requestDisprove'],
                         {'suggestion': ['white', 'Rope', 'Lounge'], 'matchingCards': ['Rope']})
        await send(b2, 'disproveResponse', card='Rope')
        self.assertEqual(await receive(a, 'cardShown'), {'card': 'Rope', 'shownBy': 'B'})
        await a.close(); await b2.close()

    async def test_lobby_disconnect_frees_seat(self):
        a, b = await connect(self.url), await connect(self.url)
        await join(a, 'A', 'scarlet')
        await join(b, 'B', 'mustard')
        await a.close()
        await receive(b, 'playerLeft')
        self.assertEqual([p.name for p in self.hub.game_session.players], ['B'])
        await b.close()


class StaticFileTests(unittest.TestCase):
    def get(self, path):
        return serve_static(None, SimpleNamespace(path=path))

    def test_serves_client_files(self):
        for path in ['/', '/client.js', '/style.css', '/images/rooms/hall.webp']:
            self.assertEqual(self.get(path).status_code, 200, path)
        self.assertIsNone(self.get('/ws'))

    def test_blocks_traversal_and_missing_files(self):
        for path in ['/../server/hub.py', '/%2e%2e/server/hub.py', '/images/../../server/main.py',
                     '/nope.js', '/images', '/../../../../etc/passwd', '/%00',
                     '/index.html%00.js', '/' + 'a' * 5000, '//etc/passwd']:
            self.assertEqual(self.get(path).status_code, 404, path)


if __name__ == '__main__':
    unittest.main()
