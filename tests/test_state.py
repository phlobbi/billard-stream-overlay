import json
import tempfile
import unittest
from pathlib import Path

from state import MatchState, OVERLAY_KEYS


class MatchStateTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.data_path = Path(self.temp_dir.name) / "match.json"
        self.state = MatchState(self.data_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_overlay_payload_has_exact_contract_keys(self):
        payload = self.state.overlay_payload()

        self.assertEqual(tuple(payload), OVERLAY_KEYS)
        self.assertEqual(payload["name1"], "PLAYER 1")
        self.assertEqual(payload["visible"], True)
        self.assertNotIn("race_to", payload)
        self.assertNotIn("current_rack", payload)

    def test_score_cannot_become_negative(self):
        self.state.adjust_score(1, "balls", -1)
        self.assertEqual(self.state.snapshot()["balls1"], 0)
        self.state.adjust_score(1, "balls", 1)
        self.state.adjust_score(1, "balls", -1)
        self.assertEqual(self.state.snapshot()["balls1"], 0)

    def test_next_rack_resets_balls_and_undo_restores_match(self):
        self.state.update(balls1=12, balls2=7, racks1=1)

        self.state.next_rack()
        self.assertEqual(self.state.snapshot()["current_rack"], 2)
        self.assertEqual(self.state.snapshot()["balls1"], 0)
        self.assertEqual(self.state.snapshot()["balls2"], 0)

        self.state.undo()
        self.assertEqual(self.state.snapshot()["current_rack"], 1)
        self.assertEqual(self.state.snapshot()["balls1"], 12)
        self.assertEqual(self.state.snapshot()["balls2"], 7)
        self.assertEqual(self.state.snapshot()["racks1"], 1)

    def test_match_data_restores_after_restart(self):
        self.state.update(
            name1="Иван",
            balls1=18,
            racks2=2,
            tournament="Кубок",
            stage="Полуфинал",
            race_to=5,
            current_rack=4,
            visible=False,
        )

        restored = MatchState(self.data_path)

        self.assertEqual(restored.snapshot(), self.state.snapshot())
        self.assertEqual(json.loads(self.data_path.read_text(encoding="utf-8"))["race_to"], 5)

    def test_invalid_update_is_rejected_without_changing_state(self):
        before = self.state.snapshot()

        with self.assertRaises(ValueError):
            self.state.update(balls1=-1)

        self.assertEqual(self.state.snapshot(), before)
        self.assertFalse(self.data_path.exists())

    def test_swap_players_moves_names_and_scores(self):
        self.state.update(name1="A", name2="B", balls1=3, balls2=9, racks1=1, racks2=2)

        self.state.swap_players()

        current = self.state.snapshot()
        self.assertEqual((current["name1"], current["name2"]), ("B", "A"))
        self.assertEqual((current["balls1"], current["balls2"]), (9, 3))
        self.assertEqual((current["racks1"], current["racks2"]), (2, 1))


if __name__ == "__main__":
    unittest.main()
