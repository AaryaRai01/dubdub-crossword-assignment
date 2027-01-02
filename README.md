# dubdub crossword engine — Aarya Rai

Self-improving creator + player agents for the dubdub AI Engineer Intern
(Content Engine) assignment. The creator turns one day's news into a 9×9,
8-word connected crossword; three personas play it; the creator updates its
own clue-difficulty and topic-mix parameters from their scores, with no
human edits between rounds.

## Run it (one command, no dependencies, no API key)

```bash
python3 crossword_engine.py
```

This runs all 5 learning rounds (24–28 Dec 2026 news), writes
`outputs/round-1.json` … `round-5.json`, appends the code-written
`outputs/improvement_log.md`, then runs the final creator on 3 unseen days
(29 Dec, 30 Dec 2026 and 1 Jan 2027) and writes `outputs/final-1.json`,
`final-2.json`, `final-3.json`. The run is deterministic (seed 11), so you
will reproduce the submitted puzzles and scores exactly (about a minute).

Validate any puzzle file against the brief's format rules:

```bash
python3 crossword_engine.py --check outputs/final-1.json outputs/final-2.json outputs/final-3.json
python3 -m unittest discover -s tests -v
```

## How it works

- **Creator** (`Creator` in `crossword_engine.py`): scores candidate answers
  from the day's news (salience, learned topic weight, word length), samples
  candidate sets, and places 8 words with a backtracking search
  (word choice and placement in one search, every word after the first must
  cross an existing letter and side-adjacency is forbidden, so all 8 are
  connected with no unintended letter runs; the validator checks this). It also forecasts each persona's
  expected score from exposure + current clue obscurity and prefers puzzles
  forecast near 5–6/8 for *every* persona.
- **Player** (`play`): three personas, no memory between puzzles, never sees
  answers. Reading access is enforced in code — the player view contains no answers
  and no full text; full-text exposure counts only for the persona's own
  topic, headline exposure otherwise. Recall is a deterministic
  score (exposure: full text / answer-in-headline / headline-only, plus
  answer salience, minus clue obscurity and length, plus crossing letters)
  with a small seeded jitter. Personas attempt their most-confident clues
  first and give up after 3 / 4 / 6 consecutive misses.
- **Learning** (`Creator.learn`): per-topic control. If a persona solves
  more than the 5.5 target, that topic's clues get more obscure and its
  words rarer; if fewer, the reverse. The creator starts at obscurity 0.70
  for every topic (deliberately too hard) so the trajectory is visible:
  round averages went 5.0 → 3.3 → 4.7 → 5.0 → 5.0, and all three final
  puzzles landed every persona in the 5–6 target band. Every change, with
  the scores that caused it, is written to the improvement log by the code.
- **LLM hook**: clue writing sits behind an `LLMClient` interface. The
  shipped run uses a deterministic offline client (easy/hard clue variants
  per candidate) so reviewers reproduce the exact submitted numbers without
  an API key; a Gemini/OpenAI client can implement the same one method.

## Data

`data/round-*.json` and `data/final-*.json` hold one day's real news each:
headline, article summary, source title/URL and publication date, plus
candidate answers with easy/hard clues derived from that day's reporting
(24 Dec 2026 – 1 Jan 2027; sources are the dated news pages recorded in
each item). Final days were not used in the learning rounds. Note final-3
uses 1 Jan 2027 news, i.e. the day before a 2 Jan submission; to submit on
3 Jan, add 2 Jan as a new final day and re-run — the learned parameters
carry over in one command.

## Files

- `crossword_engine.py` — creator, player, learning loop, validator, CLI
- `data/` — 8 days of sourced news inputs (5 rounds + 3 final)
- `outputs/` — round puzzles, 3 final puzzles, code-written improvement log
- `ONE_PAGER.md` — choices, rejections, what the creator learned
- `tests/` — format/learning/player unit tests
