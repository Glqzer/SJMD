"""Phase 3 regression tests for movement and turn rules."""
import unittest
from unittest.mock import AsyncMock
from hub import Hub
from player import Player


class TurnRulesTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hub = Hub()
        self.hub.broadcast = AsyncMock()
        self.hub.send = AsyncMock()
        self.hub.send_to_player = AsyncMock()
        self.session = self.hub.game_session
        self.a, self.b, self.c = object(), object(), object()
        self.scarlet = Player(name='A', character='scarlet')
        self.mustard = Player(name='B', character='mustard')
        self.plum = Player(name='C', character='plum')
        self.hub.players = dict(zip((self.a,self.b,self.c),(self.scarlet,self.mustard,self.plum)))
        self.session.players = [self.scarlet,self.mustard,self.plum]
        await self.session.start_game(self.a)

    async def test_movement_and_turn_cycle(self):
        s = self.session
        self.assertFalse(await s.end_turn(self.a))
        self.assertFalse(await s.move_player(self.b,'Lounge'))
        self.assertFalse(await s.move_player(self.a,'Kitchen'))
        self.scarlet.move_by_suggestion = True
        self.assertTrue(await s.move_player(self.a,'Lounge'))
        self.assertFalse(self.scarlet.move_by_suggestion)
        self.assertFalse(await s.move_player(self.a,'Conservatory'))
        self.assertTrue(await s.end_turn(self.a))
        self.assertTrue(await s.move_player(self.b,'Dining Room'))
        self.assertTrue(await s.end_turn(self.b))
        self.assertTrue(await s.move_player(self.c,'Study'))
        self.assertTrue(await s.end_turn(self.c))
        self.assertFalse(self.scarlet.has_moved)
        self.assertTrue(await s.move_player(self.a,'Conservatory'))
        self.assertEqual(s.game_map.get_character_location('scarlet'),'Conservatory')

    async def test_pending_and_elimination(self):
        s = self.session
        await s.move_player(self.a,'Lounge')
        s.pending_suggestion = {'suggester': self.scarlet}
        self.assertFalse(await s.end_turn(self.a))
        self.assertEqual(s.current_turn,0)
        s.pending_suggestion = None
        self.mustard.eliminate()
        self.plum.has_moved = True
        self.plum.has_suggested = True
        self.plum.move_by_suggestion = True
        self.assertTrue(await s.end_turn(self.a))
        self.assertEqual(s.current_turn,2)
        self.assertFalse(self.plum.has_moved)
        self.assertFalse(self.plum.has_suggested)
        self.assertTrue(self.plum.move_by_suggestion)
        self.assertFalse(await s.move_player(self.b,'Lounge'))
        self.hub.send_to_player.assert_awaited_with(self.plum,'yourTurn',validMoves=['Study','Library'])

    async def test_occupied_hallway_and_room_to_hallway(self):
        s = self.session
        s.game_map.move_character('scarlet','Lounge')
        self.assertFalse(await s.move_player(self.a,'Lounge–Dining Room'))
        self.assertTrue(await s.move_player(self.a,'Hall–Lounge'))
        self.assertTrue(await s.end_turn(self.a))


if __name__ == "__main__":
    unittest.main()
