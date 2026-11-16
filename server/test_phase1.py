"""Tests for the five-class foundation; run python server/test_phase1.py."""
import json
import unittest
from hub import Hub
from player import Player
from card_handler import CardHandler, WEAPONS, ROOMS
from game_map import CHARACTERS, GameMap


class FakeConnection:
    def __init__(self):
        self.messages = []

    async def send(self, raw):
        self.messages.append(json.loads(raw))


class FoundationTests(unittest.IsolatedAsyncioTestCase):
    async def test_hub_private_delivery_and_ownership(self):
        hub = Hub()
        a, b = FakeConnection(), FakeConnection()
        sam, david = Player(name='Sam'), Player(name='David')
        hub.players = {a: sam, b: david}
        self.assertIs(hub.game_session.hub, hub)
        self.assertIsInstance(hub.game_session.game_map, GameMap)
        self.assertIsInstance(hub.game_session.card_handler, CardHandler)
        self.assertIs(hub.get_connection(sam), a)
        self.assertEqual(hub.label(a), 'Sam')
        await hub.send_to_player(sam, 'dealtHand', cards=['Rope'])
        self.assertEqual(a.messages[0]['payload']['cards'], ['Rope'])
        self.assertEqual(b.messages, [])
        del hub.players[a]
        self.assertIsNone(hub.get_connection(sam))
        await hub.send_to_player(sam, 'dealtHand', cards=['Study'])
        self.assertEqual(len(a.messages), 1)

    def test_player_state(self):
        p, q = Player(), Player()
        p.hand_card.append('Rope')
        self.assertEqual(q.hand_card, [])
        self.assertTrue(p.has_matching_cards(['scarlet', 'Rope', 'Study']))
        self.assertFalse(p.has_matching_cards(['plum', 'Knife', 'Hall']))
        p.has_moved = p.has_suggested = p.move_by_suggestion = True
        p.reset_turn_state()
        self.assertFalse(p.has_moved)
        self.assertFalse(p.has_suggested)
        self.assertTrue(p.move_by_suggestion)
        p.reset_suggestion_flag()
        self.assertFalse(p.move_by_suggestion)
        p.eliminate()
        self.assertEqual(p.status, 'Eliminated')
        self.assertEqual(p.hand_card, ['Rope'])

    def test_cards_for_every_player_count(self):
        for count in range(2, 7):
            with self.subTest(count=count):
                handler = CardHandler()
                players = [Player(name=str(i)) for i in range(count)]
                handler.initialize_deck()
                self.assertEqual(len(set(handler.deck)), 21)
                handler.generate_case_file()
                solution = handler.get_case_file()
                self.assertIn(solution[0], CHARACTERS)
                self.assertIn(solution[1], WEAPONS)
                self.assertIn(solution[2], ROOMS)
                handler.shuffle_cards()
                handler.deal_cards(players)
                hands = [card for p in players for card in p.hand_card]
                self.assertEqual(len(hands), 18)
                self.assertEqual(len(set(hands)), 18)
                self.assertFalse(set(hands) & set(solution))
                self.assertEqual(set(hands) | set(solution), set(CHARACTERS) | set(WEAPONS) | set(ROOMS))
                self.assertLessEqual(max(len(p.hand_card) for p in players) - min(len(p.hand_card) for p in players), 1)
                self.assertTrue(handler.check_accusation(*solution))
                self.assertFalse(handler.check_accusation('wrong', *solution[1:]))
                self.assertEqual(handler.find_matching_cards(players[0], players[0].hand_card[:1]), players[0].hand_card[:1])


if __name__ == '__main__':
    unittest.main()
