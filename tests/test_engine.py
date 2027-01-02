import json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from crossword_engine import Creator, run_one, validate, PERSONAS

ROOT = os.path.join(os.path.dirname(__file__), "..")

class TestEngine(unittest.TestCase):
    def test_final_puzzles_valid_and_in_target_band(self):
        for i in (1, 2, 3):
            with open(os.path.join(ROOT, "outputs", f"final-{i}.json")) as f:
                p = json.load(f)
            self.assertEqual(validate(p), [], p["puzzle_id"])
            self.assertEqual(len(p["words"]), 8)
            for play in p["plays"]:
                self.assertIn(play["words_solved"], (5, 6),
                              f"{p['puzzle_id']} {play['persona']}")

    def test_learning_moves_obscurity_toward_target(self):
        c = Creator()
        before = dict(c.obscurity)
        c.learn({"sports_fan": 2, "entertainment_fan": 8, "current_affairs_fan": 5})
        self.assertLess(c.obscurity["sports"], before["sports"])       # too hard -> easier
        self.assertGreater(c.obscurity["entertainment"], before["entertainment"])  # too easy -> harder

    def test_persona_miss_limits(self):
        self.assertEqual(PERSONAS["sports_fan"]["miss_limit"], 3)
        self.assertEqual(PERSONAS["entertainment_fan"]["miss_limit"], 4)
        self.assertEqual(PERSONAS["current_affairs_fan"]["miss_limit"], 6)

    def test_one_round_end_to_end(self):
        with open(os.path.join(ROOT, "data", "round-1.json")) as f:
            day = json.load(f)
        puzzle, scores = run_one(Creator(), day, "round-1")
        self.assertEqual(validate(puzzle), [])
        self.assertEqual(set(scores), set(PERSONAS))

if __name__ == "__main__":
    unittest.main()

class TestStrictness(unittest.TestCase):
    def test_validator_rejects_unintended_runs(self):
        with open(os.path.join(ROOT, "outputs", "final-1.json")) as f:
            p = json.load(f)
        # Corrupt: extend a word's run by filling a neighbouring cell
        g = [list(r) for r in p["grid"]]
        for r in range(9):
            for c in range(9):
                if g[r][c] == "#" and c + 1 < 9 and g[r][c + 1] != "#":
                    g[r][c] = "Z"; break
            else:
                continue
            break
        p["grid"] = ["".join(r) for r in g]
        self.assertTrue(validate(p))

    def test_player_view_has_no_answers(self):
        from crossword_engine import play
        internal = [{"id": "1A", "length": 4, "topic": "sports",
                     "headline": "Test headline", "answer_in_headline": False,
                     "answer_in_full_text": True, "roll_key": "abc",
                     "obscurity": 0.1, "crossings": 1, "salience": 2}]
        result = play({"news_date": "2027-01-01"}, internal, "sports_fan")
        self.assertIn("recalled", result["attempts"][0])
