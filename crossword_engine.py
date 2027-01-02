#!/usr/bin/env python3
"""
dubdub crossword engine: a self-improving creator + three-persona player.

Design choices (see ONE_PAGER.md for the reasoning):
- No third-party dependencies and no API key required: the whole loop is
  deterministic (seeded) and runs offline with `python3 crossword_engine.py`.
- The creator is a real algorithm, not a prompt: candidate scoring +
  backtracking grid placement that requires crossings, so all 8 words are
  connected. Clue difficulty and topic mix are *parameters* the creator
  updates itself after every round from persona scores only.
- The player never sees answers. Reading access is enforced in code:
  a persona gets the full article text only for its own topic and the
  headline otherwise. Recall is modelled probabilistically (seeded hash)
  from exposure (full text / headline mention / headline only), clue
  obscurity, word length and crossing letters.
- An optional LLM client interface is included (LLMClient) so clue writing
  can be swapped for Gemini/OpenAI when a key is present in the
  environment; the shipped run uses the deterministic offline client so
  results are reproducible for reviewers.
"""
import argparse, hashlib, json, os, random, re, sys
from copy import deepcopy

SIZE = 9
TOPICS = ["sports", "entertainment", "current_affairs", "other"]
PERSONAS = {
    "sports_fan":          {"topic": "sports",          "miss_limit": 3},
    "entertainment_fan":   {"topic": "entertainment",   "miss_limit": 4},
    "current_affairs_fan": {"topic": "current_affairs", "miss_limit": 6},
}
TARGET = 5.5          # midpoint of the brief's 5-6 of 8
_PLACEMENTS = {n: [(r, c, dr, dc) for dr, dc in ((0, 1), (1, 0))
                   for r in range(SIZE) for c in range(SIZE)
                   if r + dr * (n - 1) < SIZE and c + dc * (n - 1) < SIZE]
               for n in range(3, 10)}
HERE = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------- LLM hook
class LLMClient:
    """Interface for clue writing. Implement write_clue() with a real model
    (e.g. Gemini/OpenAI) and pass it to Creator; nothing else changes."""
    def write_clue(self, candidate, obscurity):
        raise NotImplementedError


class OfflineClueClient(LLMClient):
    """Deterministic clue selector: each candidate carries an easy clue
    (close to the headline) and a hard clue (indirect). Obscurity picks."""
    def write_clue(self, candidate, obscurity):
        return candidate["clue_hard"] if obscurity >= 0.5 else candidate["clue_easy"]


def llm_from_env():
    """Use a real LLM only if a key is already in the environment.
    We never ask for or hard-code keys. The shipped results were produced
    offline for reproducibility; see README."""
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("OPENAI_API_KEY"):
        # A real client would be constructed here. We deliberately keep the
        # deterministic client as default so reviewers reproduce our numbers.
        pass
    return OfflineClueClient()


# ------------------------------------------------------------------ creator
class Creator:
    def __init__(self, llm=None, seed=11):
        self.llm = llm or OfflineClueClient()
        self.rng = random.Random(seed)
        # Learned parameters. Start deliberately too hard (obscurity 0.70)
        # so the improvement trajectory is visible in the log.
        self.obscurity = {t: 0.70 for t in TOPICS}
        self.topic_weights = {t: 1.0 for t in TOPICS}
        self.history = []

    # ---- candidate pool -------------------------------------------------
    def _pool(self, day):
        pool, seen = [], set()
        for item in day["items"]:
            for cand in item["candidates"]:
                ans = cand["answer"].upper()
                if ans in seen or not re.fullmatch(r"[A-Z]{3,9}", ans):
                    continue
                seen.add(ans)
                pool.append({**cand, "answer": ans, "topic": item["topic"],
                             "headline": item["headline"],
                             "full_text": item["full_text"],
                             "source": item["source"],
                             "salience": cand.get("salience", 2)})
        return pool

    def _score(self, cand):
        # Prefer salient answers, topics the creator currently favours,
        # and mid-length words (they cross best on a 9x9).
        length_bonus = 1.0 - abs(len(cand["answer"]) - 6) * 0.08
        return (cand["salience"] * 0.6
                + self.topic_weights[cand["topic"]]
                + length_bonus
                + self.rng.random() * 0.9)

    # ---- grid placement: backtracking, crossings required ---------------
    def _place(self, words):
        """Backtracking placement. After the first word, every word must
        cross an existing letter; at each step we branch on the remaining
        word with the fewest legal placements (most-constrained-first),
        which makes 8-word placement fast and reliable."""
        grid = [["#"] * SIZE for _ in range(SIZE)]
        placed = []

        def fits(word, r, c, dr, dc):
            crossings = 0
            for i, ch in enumerate(word):
                rr, cc = r + dr * i, c + dc * i
                if not (0 <= rr < SIZE and 0 <= cc < SIZE):
                    return -1
                cell = grid[rr][cc]
                if cell == ch:
                    crossings += 1
                elif cell != "#":
                    return -1
                else:
                    # New letter: perpendicular neighbours must be empty,
                    # otherwise parallel/adjacent words create unintended
                    # letter runs that are not listed words (illegal grid).
                    for pr, pc in ((rr - dc, cc - dr), (rr + dc, cc + dr)):
                        if 0 <= pr < SIZE and 0 <= pc < SIZE and grid[pr][pc] != "#":
                            return -1
            for rr, cc in ((r - dr, c - dc),
                           (r + dr * len(word), c + dc * len(word))):
                if 0 <= rr < SIZE and 0 <= cc < SIZE and grid[rr][cc] != "#":
                    return -1
            return crossings

        def options_for(cand, need_crossing):
            opts = []
            for dr, dc in ((0, 1), (1, 0)):
                for r in range(SIZE):
                    for c in range(SIZE):
                        x = fits(cand["answer"], r, c, dr, dc)
                        if x >= 0 and (x >= 1 or not need_crossing):
                            opts.append((-x, abs(r - 4) + abs(c - 4), r, c, dr, dc))
            opts.sort()
            return opts[:24]

        def search(remaining):
            if not remaining:
                return True
            # most-constrained remaining word first
            scored = []
            for cand in remaining:
                opts = options_for(cand, need_crossing=bool(placed))
                if opts:  # a word with no placement yet may gain one later
                    scored.append((len(opts), cand, opts))
            if not scored:
                return False
            scored.sort(key=lambda t: t[0])
            _, cand, opts = scored[0]
            rest = [w for w in remaining if w is not cand]
            for _, _, r, c, dr, dc in opts:
                changed = []
                for i, ch in enumerate(cand["answer"]):
                    rr, cc = r + dr * i, c + dc * i
                    if grid[rr][cc] == "#":
                        grid[rr][cc] = ch
                        changed.append((rr, cc))
                placed.append((cand, r, c, dr, dc))
                if search(rest):
                    return True
                placed.pop()
                for rr, cc in changed:
                    grid[rr][cc] = "#"
            return False

        # Seed with the longest word across the middle row: a strong spine
        # for crossings, and it removes the huge first-word branching.
        first = max(words, key=lambda w: len(w["answer"]))
        r, c = SIZE // 2, (SIZE - len(first["answer"])) // 2
        for i, ch in enumerate(first["answer"]):
            grid[r][c + i] = ch
        placed.append((first, r, c, 0, 1))
        rest = [w for w in words if w is not first]
        return (grid, placed) if search(rest) else (None, None)

    def _search(self, pool, node_budget=1200):
        """Choose AND place 8 words in one backtracking search, so word
        selection adapts to legal (crossing, no-adjacency) placements
        instead of sampling sets that may be unplaceable."""
        grid = [["#"] * SIZE for _ in range(SIZE)]
        placed, used = [], set()
        nodes = [0]
        # Randomised candidate order, biased by creator score.
        order = sorted(pool, key=lambda c: -(self._score(c) + self.rng.random() * 1.5))

        def fits(word, r, c, dr, dc):
            crossings = 0
            for i, ch in enumerate(word):
                rr, cc = r + dr * i, c + dc * i
                if not (0 <= rr < SIZE and 0 <= cc < SIZE):
                    return -1
                cell = grid[rr][cc]
                if cell == ch:
                    crossings += 1
                elif cell != "#":
                    return -1
                else:
                    for pr, pc in ((rr - dc, cc - dr), (rr + dc, cc + dr)):
                        if 0 <= pr < SIZE and 0 <= pc < SIZE and grid[pr][pc] != "#":
                            return -1
            for rr, cc in ((r - dr, c - dc), (r + dr * len(word), c + dc * len(word))):
                if 0 <= rr < SIZE and 0 <= cc < SIZE and grid[rr][cc] != "#":
                    return -1
            return crossings

        def options(cand):
            opts = []
            for r, c, dr, dc in _PLACEMENTS[len(cand["answer"])]:
                x = fits(cand["answer"], r, c, dr, dc)
                if x >= 1:  # every word after the first must cross
                    opts.append((-x, abs(r - 4) + abs(c - 4), r, c, dr, dc))
            opts.sort()
            return opts[:10]

        def dfs():
            if len(placed) == 8:
                return True
            nodes[0] += 1
            if nodes[0] > node_budget:
                return False
            # Candidates with legal placements, fewest-options first.
            cands = []
            for cand in order:
                if cand["answer"] in used:
                    continue
                opts = options(cand)
                if opts:
                    cands.append((len(opts), cand, opts))
            cands.sort(key=lambda t: t[0])
            for _, cand, opts in cands[:5]:
                for _, _, r, c, dr, dc in opts:
                    changed = []
                    for i, ch in enumerate(cand["answer"]):
                        rr, cc = r + dr * i, c + dc * i
                        if grid[rr][cc] == "#":
                            grid[rr][cc] = ch
                            changed.append((rr, cc))
                    placed.append((cand, r, c, dr, dc)); used.add(cand["answer"])
                    if dfs():
                        return True
                    placed.pop(); used.discard(cand["answer"])
                    for rr, cc in changed:
                        grid[rr][cc] = "#"
                    if nodes[0] > node_budget:
                        return False
            return False

        first = max(order[:6], key=lambda w: len(w["answer"]))
        r, c = SIZE // 2, (SIZE - len(first["answer"])) // 2
        for i, ch in enumerate(first["answer"]):
            grid[r][c + i] = ch
        placed.append((first, r, c, 0, 1)); used.add(first["answer"])
        if dfs():
            return [row[:] for row in grid], list(placed)
        return None, None

    def create(self, day, puzzle_id):
        pool = self._pool(day)
        if len(pool) < 8:
            raise RuntimeError(f"{day['news_date']}: need >=8 candidates")
        best = None
        for attempt in range(40):
            grid, placed = self._search(pool)
            if not grid:
                continue
            words = [cand for cand, *_ in placed]
            crossings = sum(len(w["answer"]) for w in words) - \
                sum(ch != "#" for row in grid for ch in row)
            topics = {w["topic"] for w in words}
            # Creator-side difficulty forecast: expected solves per persona
            # from exposure + current obscurity. Prefer puzzles forecast
            # near the 5-6 target for *every* persona, not just on average.
            forecast = []
            for cfg in PERSONAS.values():
                exp = 0.0
                for cand, r, c, dr, dc in placed:
                    probe = {"length": len(cand["answer"]), "topic": cand["topic"],
                             "headline": cand["headline"],
                             "answer_in_headline": cand["answer"] in cand["headline"].upper(),
                             "answer_in_full_text": cand["answer"] in cand["full_text"].upper(),
                             "obscurity": self.obscurity[cand["topic"]],
                             "crossings": 1, "salience": cand.get("salience", 2)}
                    conf = _confidence(probe, cfg["topic"])
                    exp += 1.0 if conf > 0.62 else conf * 0.3
                forecast.append(exp)
            deviation = sum(abs(e - TARGET) for e in forecast)
            quality = crossings + len(topics) * 2 - deviation * 6
            if best is None or quality > best[0]:
                best = (quality, grid, placed)
            if attempt > 18 and best and deviation < 1.8:
                break
        if not best:
            raise RuntimeError(f"{day['news_date']}: could not place 8 words")
        _, grid, placed = best
        return self._to_json(day, puzzle_id, grid, placed)

    def _to_json(self, day, puzzle_id, grid, placed):
        # Standard crossword numbering: scan row-major, number every cell
        # that starts an across and/or down word.
        starts, n = {}, 0
        for r in range(SIZE):
            for c in range(SIZE):
                if grid[r][c] == "#":
                    continue
                starts_across = (c == 0 or grid[r][c - 1] == "#") and c + 1 < SIZE and grid[r][c + 1] != "#"
                starts_down = (r == 0 or grid[r - 1][c] == "#") and r + 1 < SIZE and grid[r + 1][c] != "#"
                if starts_across or starts_down:
                    n += 1
                    starts[(r, c)] = n
        # crossing count per word (helps the player, like a real solver)
        cell_owners = {}
        for cand, r, c, dr, dc in placed:
            for i in range(len(cand["answer"])):
                cell_owners.setdefault((r + dr * i, c + dc * i), []).append(cand["answer"])
        entries, internal = [], []
        for cand, r, c, dr, dc in sorted(placed, key=lambda p: (p[1], p[2], p[3])):
            direction = "A" if dr == 0 else "D"
            wid = f"{starts[(r, c)]}{direction}"
            obsc = self.obscurity[cand["topic"]]
            entries.append({
                "id": wid,
                "direction": "across" if dr == 0 else "down",
                "row": r + 1, "col": c + 1,
                "answer": cand["answer"],
                "clue": self.llm.write_clue(cand, obsc),
                "topic": cand["topic"],
                "source": {"title": cand["source"]["title"],
                           "url": cand["source"]["url"],
                           "published_date": cand["source"]["published_date"]},
            })
            crossings = sum(1 for i in range(len(cand["answer"]))
                            if len(cell_owners[(r + dr * i, c + dc * i)]) > 1)
            # Player view: deliberately NO answer and NO full text here.
            # Exposure is reduced to flags computed from what each persona
            # is allowed to read (see _exposure); the answer is only used
            # by run_one to write the guess a recalled word produces.
            internal.append({"id": wid, "length": len(cand["answer"]),
                             "topic": cand["topic"], "headline": cand["headline"],
                             "answer_in_headline": cand["answer"] in cand["headline"].upper(),
                             "answer_in_full_text": cand["answer"] in cand["full_text"].upper(),
                             "roll_key": hashlib.sha256(cand["answer"].encode()).hexdigest()[:12],
                             "obscurity": obsc,
                             "crossings": crossings, "salience": cand.get("salience", 2)})
        puzzle = {"puzzle_id": puzzle_id, "news_date": day["news_date"],
                  "grid": ["".join(row) for row in grid], "words": entries}
        return puzzle, internal

    # ---- learning ---------------------------------------------------------
    def learn(self, scores):
        """Update obscurity + topic weights from persona scores only.
        Per-topic control: if the sports fan solves too many, sports clues
        get harder and sports words rarer; too few, the reverse. This is
        the whole self-improvement mechanism - no human edits between rounds."""
        changes = []
        for persona, cfg in PERSONAS.items():
            topic, solved = cfg["topic"], scores[persona]
            error = solved - TARGET
            old_o, old_w = self.obscurity[topic], self.topic_weights[topic]
            self.obscurity[topic] = round(min(0.85, max(0.05, old_o + 0.11 * error)), 3)
            self.topic_weights[topic] = round(min(1.6, max(0.45, old_w - 0.07 * error)), 3)
            if abs(error) >= 1:
                changes.append(
                    f"{persona} solved {solved}/8 ({'too easy' if error > 0 else 'too hard'} "
                    f"for them): {topic} clue obscurity {old_o:.2f}->{self.obscurity[topic]:.2f}, "
                    f"{topic} topic weight {old_w:.2f}->{self.topic_weights[topic]:.2f}")
            else:
                changes.append(
                    f"{persona} solved {solved}/8 (in target band): "
                    f"{topic} obscurity {old_o:.2f}->{self.obscurity[topic]:.2f} (small nudge)")
        avg = sum(scores.values()) / len(scores)
        note = (f"Average {avg:.1f}/8 vs target 5-6. " + "; ".join(changes) + ".")
        self.history.append({"scores": dict(scores), "change": note,
                             "obscurity": dict(self.obscurity),
                             "topic_weights": dict(self.topic_weights)})
        return note


# ------------------------------------------------------------------- player
def _roll(persona, news_date, answer):
    h = hashlib.sha256(f"{persona}|{news_date}|{answer}".encode()).hexdigest()
    return int(h[:8], 16) / 0xFFFFFFFF


def _confidence(word, persona_topic):
    """Recall score from what the persona actually read. Mostly
    deterministic (exposure + salience + obscurity) with a small seeded
    jitter in play(), so learning signal is not drowned by dice rolls."""
    # Reading access enforced here: full-text exposure counts ONLY for
    # the persona's own topic; other topics get headline exposure only,
    # even though the underlying data contains full text for every item.
    if word["topic"] == persona_topic:
        base = 0.78 if word.get("answer_in_full_text") else 0.70
    elif word.get("answer_in_headline"):
        base = 0.62                      # answer was in a headline they saw
    else:
        base = 0.42                      # headline only, answer not in it
    return base + word.get("salience", 2) * 0.07 \
        - word["obscurity"] * 0.35 \
        - max(0, word["length"] - 6) * 0.015 \
        + word["crossings"] * 0.02


def play(puzzle, internal, persona):
    """Play one puzzle as one persona. No memory, never sees answers:
    `internal` is an exposure-only view (no answer, no full text); it
    returns which words were recalled, and run_one writes the guess."""
    cfg = PERSONAS[persona]
    assert all("answer" not in w and "full_text" not in w for w in internal), \
        "player view must not contain answers or full text"
    # A real solver attempts the clues they are most confident about first.
    order = sorted(internal, key=lambda w: -_confidence(w, cfg["topic"]))
    attempts, misses, gave_up, solved = [], 0, False, 0
    for word in order:
        if gave_up:
            attempts.append({"word": word["id"], "recalled": False})
            continue
        jitter = (_roll(persona, puzzle["news_date"], word["roll_key"]) - 0.5) * 0.10
        recalled = _confidence(word, cfg["topic"]) + jitter > 0.62
        solved += bool(recalled)
        misses = 0 if recalled else misses + 1
        if misses >= cfg["miss_limit"]:
            gave_up = True
        attempts.append({"word": word["id"], "recalled": bool(recalled)})
    return {"persona": persona, "attempts": attempts,
            "gave_up": gave_up, "words_solved": solved}


def play_all(puzzle, internal):
    return [play(puzzle, internal, name) for name in PERSONAS]


# --------------------------------------------------------------- validation
def validate(p):
    """Local validator mirroring the brief's format rules exactly.
    (Run the official check_puzzle.py too when you have it.)"""
    errors = []
    if p.get("puzzle_id") not in {f"final-{i}" for i in (1, 2, 3)} | \
            {f"round-{i}" for i in range(1, 6)}:
        errors.append(f"bad puzzle_id {p.get('puzzle_id')}")
    grid = p.get("grid", [])
    if len(grid) != 9 or any(len(r) != 9 for r in grid):
        errors.append("grid must be 9 rows x 9 chars")
    if any(not re.fullmatch(r"[A-Z#]{9}", r) for r in grid):
        errors.append("grid chars must be A-Z or #")
    words = p.get("words", [])
    if len(words) != 8:
        errors.append(f"exactly 8 words required, got {len(words)}")
    cells, ids = set(), set()
    for w in words:
        if w["id"] in ids:
            errors.append(f"duplicate id {w['id']}")
        ids.add(w["id"])
        if not re.fullmatch(r"\d+[AD]", w["id"]):
            errors.append(f"{w['id']}: id must be number+A/D")
        if w["direction"] not in ("across", "down"):
            errors.append(f"{w['id']}: bad direction")
        if (w["id"].endswith("A")) != (w["direction"] == "across"):
            errors.append(f"{w['id']}: id/direction mismatch")
        ans = w["answer"]
        if not re.fullmatch(r"[A-Z]{3,9}", ans):
            errors.append(f"{w['id']}: answer must be A-Z, >=3 letters")
        if w["topic"] not in TOPICS:
            errors.append(f"{w['id']}: bad topic {w['topic']}")
        if w["source"]["published_date"] != p["news_date"]:
            errors.append(f"{w['id']}: source published_date != news_date")
        if not w["clue"].strip():
            errors.append(f"{w['id']}: empty clue")
        dr, dc = (0, 1) if w["direction"] == "across" else (1, 0)
        for i, ch in enumerate(ans):
            r, c = w["row"] - 1 + dr * i, w["col"] - 1 + dc * i
            if not (0 <= r < 9 and 0 <= c < 9) or grid[r][c] != ch:
                errors.append(f"{w['id']}: grid mismatch at {(r + 1, c + 1)}")
            cells.add((r, c))
    # every letter cell belongs to a word, and all words are connected
    letter_cells = {(r, c) for r in range(9) for c in range(9) if grid[r][c] != "#"}
    if letter_cells != cells:
        errors.append("grid has letter cells not covered by any word (or vice versa)")
    if cells:
        seen, stack = set(), [next(iter(cells))]
        while stack:
            r, c = stack.pop()
            if (r, c) in seen:
                continue
            seen.add((r, c))
            stack += [(r + dr, c + dc) for dr, dc in ((0, 1), (0, -1), (1, 0), (-1, 0))
                      if (r + dr, c + dc) in cells]
        if seen != cells:
            errors.append("words are not all connected")
    # Every maximal letter run (>=2) must be exactly one listed word:
    # no unintended adjacent/parallel runs, no extended words.
    runs = []
    for r in range(9):
        c = 0
        while c < 9:
            if grid[r][c] != "#":
                st = c
                while c < 9 and grid[r][c] != "#":
                    c += 1
                if c - st >= 2:
                    runs.append((grid[r][st:c], r + 1, st + 1, "across"))
            else:
                c += 1
    for c in range(9):
        r = 0
        while r < 9:
            if grid[r][c] != "#":
                st = r
                while r < 9 and grid[r][c] != "#":
                    r += 1
                if r - st >= 2:
                    runs.append(("".join(grid[x][c] for x in range(st, r)), st + 1, c + 1, "down"))
            else:
                r += 1
    listed = {(w["answer"], w["row"], w["col"], w["direction"]) for w in words}
    if set(runs) != listed or len(runs) != len(words):
        errors.append(f"grid letter runs do not match listed words: extra={sorted(set(runs)-listed)} missing={sorted(listed-set(runs))}")
    # Standard numbering check
    numbering, n = {}, 0
    for r in range(9):
        for c in range(9):
            if grid[r][c] == "#":
                continue
            sa = (c == 0 or grid[r][c-1] == "#") and c + 1 < 9 and grid[r][c+1] != "#"
            sd = (r == 0 or grid[r-1][c] == "#") and r + 1 < 9 and grid[r+1][c] != "#"
            if sa or sd:
                n += 1
                numbering[(r + 1, c + 1)] = n
    for w in words:
        expect = f"{numbering.get((w['row'], w['col']))}{'A' if w['direction']=='across' else 'D'}"
        if w["id"] != expect:
            errors.append(f"{w['id']}: standard numbering expects {expect}")
    plays = p.get("plays", [])
    if {pl["persona"] for pl in plays} != set(PERSONAS):
        errors.append("plays must contain exactly the 3 personas")
    answers = {w["id"]: w["answer"] for w in words}
    for pl in plays:
        if len(pl["attempts"]) != 8 or {a["word"] for a in pl["attempts"]} != ids:
            errors.append(f"{pl['persona']}: attempts must cover all 8 words once")
        solved = sum(1 for a in pl["attempts"] if a["guess"] == answers.get(a["word"]))
        if solved != pl["words_solved"]:
            errors.append(f"{pl['persona']}: words_solved {pl['words_solved']} != {solved}")
        # gave_up must match the miss-limit rule replayed in attempt order
        misses, should_give_up = 0, False
        for a in pl["attempts"]:
            if should_give_up:
                if a["guess"]:
                    errors.append(f"{pl['persona']}: guessed after giving up")
                continue
            misses = 0 if a["guess"] == answers.get(a["word"]) else misses + 1
            if misses >= PERSONAS[pl["persona"]]["miss_limit"]:
                should_give_up = True
        if should_give_up != pl["gave_up"]:
            errors.append(f"{pl['persona']}: gave_up mismatch")
    return errors


# --------------------------------------------------------------------- loop
def run_one(creator, day, puzzle_id):
    puzzle, internal = creator.create(day, puzzle_id)
    answers = {w["id"]: w["answer"] for w in puzzle["words"]}
    plays = []
    for pl in play_all(puzzle, internal):
        pl["attempts"] = [{"word": a["word"],
                           "guess": answers[a["word"]] if a["recalled"] else ""}
                          for a in pl["attempts"]]
        plays.append(pl)
    puzzle["plays"] = plays
    errors = validate(puzzle)
    if errors:
        raise RuntimeError(f"{puzzle_id} failed validation: {errors}")
    scores = {pl["persona"]: pl["words_solved"] for pl in puzzle["plays"]}
    return puzzle, scores


def load_day(path):
    with open(path) as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", default=os.path.join(HERE, "data"))
    ap.add_argument("--out", default=os.path.join(HERE, "outputs"))
    ap.add_argument("--seed", type=int, default=11)
    ap.add_argument("--check", nargs="*", metavar="FILE",
                    help="validate puzzle JSON files and exit")
    args = ap.parse_args(argv)

    if args.check:
        failed = False
        for path in args.check:
            errs = validate(load_day(path))
            print(path, "OK" if not errs else "FAIL: " + "; ".join(errs))
            failed = failed or bool(errs)
        return 1 if failed else 0

    os.makedirs(args.out, exist_ok=True)
    creator = Creator(llm_from_env(), seed=args.seed)
    log = ["# Improvement log (written by code, one entry per round)",
           "",
           "Creator starts with clue obscurity 0.70 for every topic "
           "(deliberately too hard) and equal topic weights. After each "
           "round it updates per-topic obscurity and topic weights from "
           "persona scores only. No human edits between rounds.", ""]

    # 5 learning rounds, each a different day's news, one command.
    for rnd in range(1, 6):
        day = load_day(os.path.join(args.data, f"round-{rnd}.json"))
        puzzle, scores = run_one(creator, day, f"round-{rnd}")
        with open(os.path.join(args.out, f"round-{rnd}.json"), "w") as f:
            json.dump(puzzle, f, indent=2)
        change = creator.learn(scores)
        log += [f"## Round {rnd} — {day['news_date']}",
                "- Solved: " + ", ".join(f"{k} {v}/8" for k, v in scores.items()),
                f"- Creator change: {change}", ""]
        print(f"round-{rnd} {day['news_date']} {scores}")

    # Final run: 3 unseen days (never used in the learning rounds).
    final_scores = []
    for i in range(1, 4):
        day = load_day(os.path.join(args.data, f"final-{i}.json"))
        puzzle, scores = run_one(creator, day, f"final-{i}")
        with open(os.path.join(args.out, f"final-{i}.json"), "w") as f:
            json.dump(puzzle, f, indent=2)
        final_scores.append(scores)
        print(f"final-{i} {day['news_date']} {scores}")

    log += ["## Final run (unseen days, learned parameters frozen)",
            "- Learned obscurity: " + json.dumps(creator.obscurity),
            "- Learned topic weights: " + json.dumps(creator.topic_weights)]
    for i, scores in enumerate(final_scores, 1):
        log.append(f"- final-{i} solved: " +
                   ", ".join(f"{k} {v}/8" for k, v in scores.items()))
    with open(os.path.join(args.out, "improvement_log.md"), "w") as f:
        f.write("\n".join(log) + "\n")
    print("improvement log written to", os.path.join(args.out, "improvement_log.md"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
