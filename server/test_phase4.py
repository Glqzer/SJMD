"""Suggestion validation, turn order, private reveal, and no-match paths."""
import unittest
from unittest.mock import AsyncMock
from hub import Hub
from player import Player

class SuggestionTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hub = Hub()
        self.hub.broadcast = AsyncMock()
        self.hub.send = AsyncMock()
        self.hub.send_to_player = AsyncMock()
        self.s = self.hub.game_session
        self.a, self.b, self.c = object(), object(), object()
        self.p = [Player(name=n, character=c) for n,c in [('A','scarlet'),('B','mustard'),('C','plum')]]
        self.hub.players = dict(zip((self.a,self.b,self.c),self.p))
        self.s.players = self.p
        await self.s.start_game(self.a)
        self.hub.broadcast.reset_mock(); self.hub.send_to_player.reset_mock()

    async def test_private_disprove_and_relocation(self):
        s=self.s
        self.assertFalse(await s.make_suggestion(self.a,'mustard','Rope'))
        await s.move_player(self.a,'Lounge')
        self.p[1].hand_card=['Study']; self.p[2].hand_card=['Rope','mustard']
        self.p[2].eliminate()
        self.assertTrue(await s.make_suggestion(self.a,'mustard','Rope'))
        self.assertEqual(s.game_map.get_character_location('mustard'),'Lounge')
        self.assertTrue(self.p[1].move_by_suggestion)
        self.hub.broadcast.assert_any_await('cannotDisprove',player='B')
        self.hub.send_to_player.assert_awaited_once_with(self.p[2],'requestDisprove',suggestion=['mustard','Rope','Lounge'],matchingCards=['Rope','mustard'])
        self.assertFalse(await s.end_turn(self.a))
        self.assertFalse(await s.handle_disprove(self.b,'Rope'))
        self.assertFalse(await s.handle_disprove(self.c,'Study'))
        self.assertTrue(await s.handle_disprove(self.c,'Rope'))
        self.hub.send_to_player.assert_awaited_with(self.p[0],'cardShown',card='Rope',shownBy='C')
        self.hub.broadcast.assert_awaited_with('suggestionDisproved',disprovingPlayer='C')
        self.assertIsNone(s.pending_suggestion)
        self.assertFalse(await s.make_suggestion(self.a,'plum','Rope'))
        await s.end_turn(self.a)
        self.assertTrue(s.can_suggest(self.p[1]))

    async def test_no_match_unselected_and_stay_rule(self):
        s=self.s
        await s.move_player(self.a,'Lounge')
        self.p[1].hand_card=['Study']; self.p[2].hand_card=['Hall']
        self.assertFalse(await s.make_suggestion(self.a,'bogus','Rope'))
        self.assertTrue(await s.make_suggestion(self.a,'white','Rope'))
        self.assertEqual(s.game_map.get_character_location('white'),'Lounge')
        self.assertIsNone(s.pending_suggestion)
        self.hub.broadcast.assert_any_await('cannotDisprove',player='B')
        self.hub.broadcast.assert_any_await('cannotDisprove',player='C')
        self.hub.send_to_player.assert_not_awaited()
        await s.end_turn(self.a)
        await s.move_player(self.b,'Dining Room'); await s.end_turn(self.b)
        await s.move_player(self.c,'Study'); await s.end_turn(self.c)
        self.assertFalse(s.can_suggest(self.p[0]))


if __name__ == "__main__":
    unittest.main()
