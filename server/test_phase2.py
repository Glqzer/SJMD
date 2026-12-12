"""Verify the SDD §4.1 initialization sequence with real WebSocket clients."""
import asyncio
import json
import unittest
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve
from hub import Hub
from game_map import CHARACTERS
from card_handler import WEAPONS, ROOMS


async def send(client, kind, **payload):
    await client.send(json.dumps({'type': kind, 'payload': payload}))


async def receive(client, kind):
    while True:
        msg = json.loads(await asyncio.wait_for(client.recv(), 2))
        if msg['type'] == kind:
            return msg['payload']


async def next_message(client):
    return json.loads(await asyncio.wait_for(client.recv(), 2))


class InitializationTests(unittest.IsolatedAsyncioTestCase):
    async def test_private_dealing_and_message_order(self):
        hub = Hub()
        async with serve(hub.handle, '127.0.0.1', 0) as server:
            url = f'ws://127.0.0.1:{server.sockets[0].getsockname()[1]}/ws'
            async with connect(url) as a, connect(url) as b:
                await receive(a, 'lobbyState')
                await receive(b, 'lobbyState')
                await send(a, 'joinGame', playerName='A')
                await receive(a, 'playerJoined')
                await receive(b, 'playerJoined')
                await send(a, 'selectCharacter', character='plum')
                await receive(a, 'characterSelected')
                await receive(b, 'characterSelected')
                await send(a, 'startGame')
                await receive(a, 'invalidAction')
                await send(b, 'joinGame', playerName='B')
                await receive(a, 'playerJoined')
                await receive(b, 'playerJoined')
                await send(b, 'selectCharacter', character='plum')
                await receive(b, 'invalidAction')
                await send(b, 'selectCharacter', character='scarlet')
                await receive(a, 'characterSelected')
                await receive(b, 'characterSelected')
                await send(a, 'startGame')
                hands = []
                for client in (a, b):
                    started = await next_message(client)
                    self.assertEqual(started['type'], 'gameStarted')
                    self.assertEqual([p['name'] for p in started['payload']['turnOrder']], ['B', 'A'])
                    hand = await next_message(client)
                    self.assertEqual(hand['type'], 'dealtHand')
                    self.assertEqual(set(hand['payload']), {'cards'})
                    hands.append(hand['payload']['cards'])
                    turn = await next_message(client)
                    self.assertEqual(turn, {'type':'turnChanged','payload':{'player':'B'}})
                self.assertEqual([len(h) for h in hands], [9, 9])
                self.assertFalse(set(hands[0]) & set(hands[1]))
                solution = hub.game_session.card_handler.get_case_file()
                self.assertEqual(len(solution), 3)
                self.assertFalse(set(hands[0]+hands[1]) & set(solution))
                self.assertEqual(set(hands[0]+hands[1]+solution), set(CHARACTERS)|set(WEAPONS)|set(ROOMS))
                for name, hand in zip(('A','B'), hands):
                    self.assertEqual(next(p.hand_card for p in hub.game_session.players if p.name==name), hand)
                self.assertEqual(len(hub.game_session.game_map.character_positions), 6)
                turn = await next_message(b)
                self.assertEqual(turn['type'], 'yourTurn')
                self.assertEqual(set(turn['payload']['validMoves']), {'Hall','Lounge'})
                # The non-current player must not get another hand or yourTurn.
                with self.assertRaises(asyncio.TimeoutError):
                    await asyncio.wait_for(a.recv(), 0.1)
                await send(a, 'startGame')
                await receive(a, 'invalidAction')
                self.assertEqual(hub.game_session.card_handler.get_case_file(), solution)


if __name__ == "__main__":
    unittest.main()
