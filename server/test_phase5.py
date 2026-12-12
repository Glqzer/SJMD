"""UC-03 correctness, privacy, elimination and continued disproving."""
import unittest
from unittest.mock import AsyncMock
from hub import Hub
from player import Player

class AccusationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.h = Hub()
        self.h.broadcast = AsyncMock()
        self.h.send = AsyncMock()
        self.h.send_to_player = AsyncMock()
        self.s = self.h.game_session
        self.a, self.b, self.c = object(), object(), object()
        self.p = [Player(name=n, character=c) for n,c in [('A','scarlet'),('B','mustard'),('C','plum')]]
        self.h.players = dict(zip((self.a,self.b,self.c),self.p))
        self.s.players = self.p
        await self.s.start_game(self.a)
        self.s.card_handler.case_file = ['white','Rope','Kitchen']
        self.h.broadcast.reset_mock(); self.h.send_to_player.reset_mock()

    async def test_correct_and_finished(self):
        self.assertTrue(await self.s.make_accusation(self.a,'white','Rope','Kitchen'))
        self.assertEqual(self.s.game_status,'Finished')
        self.h.send_to_player.assert_awaited_once_with(self.p[0],'accusationResult',correct=True,caseFile=['white','Rope','Kitchen'])
        self.h.broadcast.assert_any_await('gameWon',player='A',caseFile=['white','Rope','Kitchen'])
        self.assertFalse(await self.s.move_player(self.a,'Lounge'))
        self.assertFalse(await self.s.make_accusation(self.b,'white','Rope','Kitchen'))

    async def test_incorrect_then_last_active(self):
        self.p[0].hand_card=['Rope']; old_location=self.s.game_map.get_character_location('scarlet')
        self.assertFalse(await self.s.make_accusation(self.a,'plum','Rope','Kitchen'))
        self.assertEqual(self.p[0].status,'Eliminated')
        self.assertEqual(self.p[0].hand_card,['Rope'])
        self.assertEqual(self.s.game_map.get_character_location('scarlet'),old_location)
        self.h.send_to_player.assert_any_await(self.p[0],'accusationResult',correct=False,caseFile=None)
        self.assertEqual(self.s.current_connection(),self.b)
        self.assertEqual(self.s.game_status,'In Progress')
        self.assertFalse(any(c.args[0]=='gameWon' for c in self.h.broadcast.await_args_list))
        # Eliminated A still disproves: B suggests, C cannot match.
        self.p[2].hand_card=['Study']; await self.s.move_player(self.b,'Lounge')
        self.assertTrue(await self.s.make_suggestion(self.b,'white','Rope'))
        self.assertIs(self.s.pending_suggestion['disprover'],self.p[0])
        self.assertTrue(await self.s.handle_disprove(self.a,'Rope'))
        self.assertFalse(await self.s.make_accusation(self.b,'plum','Rope','Kitchen'))
        self.assertEqual(self.s.game_status,'Finished')
        self.h.broadcast.assert_any_await('gameWon',player='C',caseFile=['white','Rope','Kitchen'])

    async def test_invalid_requests(self):
        for args in [(self.b,'white','Rope','Kitchen'),(self.a,'bogus','Rope','Kitchen'),(self.a,'white','Rope','bogus')]:
            self.assertFalse(await self.s.make_accusation(*args))
        self.s.pending_suggestion={'suggester':self.p[0]}
        self.assertFalse(await self.s.make_accusation(self.a,'white','Rope','Kitchen'))
        self.assertEqual(self.p[0].status,'Active')
        self.h.broadcast.assert_not_awaited()


if __name__ == "__main__":
    unittest.main()
