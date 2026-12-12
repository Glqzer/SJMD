"""Run with python server/test_movement.py from the project root."""
import asyncio
import json
import unittest
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from game_map import GameMap
from main import Hub


class MovementTests(unittest.TestCase):
    def test_map(self):
        board = GameMap()
        self.assertEqual(len(board.rooms), 9)
        self.assertEqual(len(board.hallways), 12)
        self.assertEqual(set(board.get_valid_moves('scarlet')), {'Hall', 'Lounge'})
        self.assertFalse(board.is_valid_move('scarlet', 'Kitchen'))
        board.move_character('scarlet', 'Lounge')
        self.assertFalse(board.is_valid_move('scarlet', 'Lounge–Dining Room'))
        self.assertTrue(board.is_valid_move('scarlet', 'Conservatory'))
        self.assertTrue(board.is_valid_move('plum', 'Study'))


class MultiplayerTests(unittest.IsolatedAsyncioTestCase):
    async def test_two_clients(self):
        hub = Hub()
        async with serve(hub.handle, '127.0.0.1', 0) as server:
            port = server.sockets[0].getsockname()[1]
            url = f'ws://127.0.0.1:{port}/ws'
            async with connect(url) as a:
                async def send(client, kind, **payload):
                    await client.send(json.dumps({'type': kind, 'payload': payload}))
                async def receive(client, kind):
                    while True:
                        msg = json.loads(await asyncio.wait_for(client.recv(), 2))
                        if msg['type'] == kind:
                            return msg['payload']
                await receive(a, 'lobbyState')
                await send(a, 'joinGame', playerName='A')
                await receive(a, 'playerJoined')
                await send(a, 'selectCharacter', character='scarlet')
                await receive(a, 'characterSelected')
                async with connect(url) as b:
                    roster = await receive(b, 'lobbyState')
                    self.assertEqual(roster['players'][0]['playerName'], 'A')
                    await send(b, 'joinGame', playerName='B')
                    await receive(b, 'playerJoined')
                    await send(b, 'selectCharacter', character='plum')
                    await receive(b, 'characterSelected')
                    await send(a, 'startGame')
                    await receive(a, 'gameStarted')
                    await receive(b, 'gameStarted')
                    await receive(a, 'turnChanged')
                    await receive(b, 'turnChanged')
                    turn = await receive(a, 'yourTurn')
                    self.assertEqual(set(turn['validMoves']), {'Hall', 'Lounge'})
                    await send(b, 'moveRequest', destination='Study')
                    await receive(b, 'invalidAction')
                    await send(a, 'endTurn')
                    await receive(a, 'invalidAction')
                    await send(a, 'moveRequest', destination='Kitchen')
                    await receive(a, 'invalidAction')
                    await send(a, 'moveRequest', destination='Lounge')
                    for client in (a, b):
                        self.assertEqual(await receive(client, 'characterMoved'), {'character':'scarlet','location':'Lounge'})
                    await send(a, 'moveRequest', destination='Conservatory')
                    await receive(a, 'invalidAction')
                    await send(a, 'endTurn')
                    self.assertEqual((await receive(a, 'turnChanged'))['player'], 'B')
                    self.assertEqual((await receive(b, 'turnChanged'))['player'], 'B')
                    self.assertEqual(set((await receive(b, 'yourTurn'))['validMoves']), {'Study','Library'})


if __name__ == '__main__':
    unittest.main()
