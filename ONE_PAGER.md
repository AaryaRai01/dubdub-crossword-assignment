# One page — dubdub crossword engine (Aarya Rai)

## Key choices

**Algorithmic creator, not prompt-only.** Grid placement is a constraint
problem, so I solved it as one: candidate scoring (answer salience, learned
topic weight, word length) + backtracking placement that branches on the
most-constrained remaining word and requires every word to cross an existing
letter and forbids side-adjacency, so no unintended letter runs appear.
That guarantees exactly 8 connected words on a legal 9×9 grid, every run,
instead of hoping a model emits a legal grid.

**Per-topic difficulty control.** The creator's learnable state is clue
obscurity and topic weight *per topic*. After each round it compares each
persona's score with the 5.5 target and nudges only that persona's home
topic: too easy → harder clues and fewer of those words; too hard → the
reverse. It also forecasts expected persona scores when choosing among
candidate puzzles, preferring sets forecast near 5–6 for every persona, not
just on average. Starting obscurity was set deliberately too hard (0.70) so
improvement is measurable rather than asserted.

**Deterministic, offline, reproducible.** One command
(`python3 crossword_engine.py`) runs all 5 rounds plus the final run, with a
fixed seed and zero dependencies. Clue writing sits behind an `LLMClient`
interface, but the submitted run uses the offline client (easy/hard clue
variants) so you can reproduce my exact puzzles and scores without an API
key. News inputs are real, dated and sourced per item in `data/`.

## What I rejected

- **LLM-generated grids/JSON:** fluent but unreliable on crossings, numbering
  and schema; a single illegal grid fails the checker and "won't be reviewed".
- **A single global difficulty knob:** it cannot fix "sports fan bored,
  entertainment fan lost" at the same time; per-topic control can.
- **Pure dice-roll player:** early versions recalled answers by coin flip;
  the learning signal drowned in variance (finals swung 3–7). Recall is now
  mostly deterministic from exposure/salience/obscurity with small jitter.
- **Hand-tuning between rounds:** forbidden by the brief and also the point —
  every parameter change in the log was made by `Creator.learn`.

## What the creator learned, and whether it improved

Round averages: **5.0 → 3.3 → 4.7 → 5.0 → 5.0** of 8 (target 5–6 per
persona). The trajectory is not monotonic — round 2's news exposed that
entertainment and current-affairs clues were far too hard for those fans
(2/8 and 3/8) — and that dip is where the learning happened: entertainment
obscurity dropped 0.70 → 0.05 with entertainment words made much more
frequent (topic weight 1.0 → 1.52), sports clues eased moderately
(0.70 → 0.32), and current affairs settled near its start (0.70 → 0.42)
after an initial easing. On the 3 unseen final days every persona scored
**5 or 6 of 8 in all three puzzles** (5/6/6, 6/5/5, 6/6/6; average 5.7) —
yes, it improved where it mattered, per-persona balance on unseen news
rather than memorising rounds. Honest caveat: entertainment obscurity hit
the floor, so that persona is being carried partly by topic frequency;
with more rounds I would add a second knob (answer salience threshold).

## Where my player is unlike a real person

It does not truly read or reason: recall is a score from exposure (full
article vs headline), salience, obscurity, length and crossings, not
comprehension of the clue. It never writes a plausible wrong guess (misses
are empty), never uses crossing letters to deduce a word it half-knows
beyond a small bonus, has no prior knowledge beyond that day's reading, and
its confidence ordering is perfectly calibrated. A real fan would also
remember yesterday's puzzle and bring years of context. I kept it this way
deliberately: a transparent, reproducible player makes the creator's
learning measurable, which is what the assignment asks to see.
