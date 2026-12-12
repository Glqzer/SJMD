"""Weapons on the board: placed at start, moved by suggestions, sent to clients."""
import unittest
from unittest.mock import AsyncMock
from hub import Hub
from player import Player
from card_handler import WEAPONS, ROOMS


class WeaponTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.h = Hub()
        self.h.broadcast = AsyncMock(); self.h.send = AsyncMock(); self.h.send_to_player = AsyncMock()
        self.s = self.h.game_session
        self.a, self.b = object(), object()
        self.p = [Player(name='A', character='scarlet'), Player(name='B', character='mustard')]
        self.h.players = dict(zip((self.a, self.b), self.p))
        self.s.players = list(self.p)
        await self.s.start_game(self.a)

    async def test_each_weapon_starts_in_a_different_room(self):
        positions = self.s.game_map.weapon_positions
        self.assertCountEqual(positions, WEAPONS)
        self.assertEqual(len(set(positions.values())), 6)
        self.assertTrue(set(positions.values()) <= set(ROOMS))
        started = next(c for c in self.h.broadcast.await_args_list if c.args[0] == 'gameStarted')
        self.assertEqual(started.kwargs['weaponPositions'], positions)

    async def test_suggestion_moves_weapon_and_rejoin_sees_it(self):
        await self.s.move_player(self.a, 'Lounge')
        self.p[1].hand_card = []
        self.assertTrue(await self.s.make_suggestion(self.a, 'plum', 'Wrench'))
        self.assertEqual(self.s.game_map.weapon_positions['Wrench'], 'Lounge')
        self.h.broadcast.assert_any_await('suggestionMade', player='A', suspect='plum',
                                          weapon='Wrench', room='Lounge')
        self.assertEqual(self.s.game_state_for(self.p[1])['weaponPositions']['Wrench'], 'Lounge')

    async def test_rejected_suggestion_does_not_move_weapon(self):
        before = dict(self.s.game_map.weapon_positions)
        self.assertFalse(await self.s.make_suggestion(self.a, 'plum', 'Wrench'))  # still in a hallway
        self.assertEqual(self.s.game_map.weapon_positions, before)


if __name__ == '__main__':
    unittest.main()
