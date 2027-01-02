# Improvement log (written by code, one entry per round)

Creator starts with clue obscurity 0.70 for every topic (deliberately too hard) and equal topic weights. After each round it updates per-topic obscurity and topic weights from persona scores only. No human edits between rounds.

## Round 1 — 2026-12-24
- Solved: sports_fan 5/8, entertainment_fan 5/8, current_affairs_fan 5/8
- Creator change: Average 5.0/8 vs target 5-6. sports_fan solved 5/8 (in target band): sports obscurity 0.70->0.65 (small nudge); entertainment_fan solved 5/8 (in target band): entertainment obscurity 0.70->0.65 (small nudge); current_affairs_fan solved 5/8 (in target band): current_affairs obscurity 0.70->0.65 (small nudge).

## Round 2 — 2026-12-25
- Solved: sports_fan 5/8, entertainment_fan 2/8, current_affairs_fan 3/8
- Creator change: Average 3.3/8 vs target 5-6. sports_fan solved 5/8 (in target band): sports obscurity 0.65->0.59 (small nudge); entertainment_fan solved 2/8 (too hard for them): entertainment clue obscurity 0.65->0.26, entertainment topic weight 1.03->1.28; current_affairs_fan solved 3/8 (too hard for them): current_affairs clue obscurity 0.65->0.37, current_affairs topic weight 1.03->1.21.

## Round 3 — 2026-12-26
- Solved: sports_fan 4/8, entertainment_fan 5/8, current_affairs_fan 5/8
- Creator change: Average 4.7/8 vs target 5-6. sports_fan solved 4/8 (too hard for them): sports clue obscurity 0.59->0.42, sports topic weight 1.07->1.18; entertainment_fan solved 5/8 (in target band): entertainment obscurity 0.26->0.20 (small nudge); current_affairs_fan solved 5/8 (in target band): current_affairs obscurity 0.37->0.32 (small nudge).

## Round 4 — 2026-12-27
- Solved: sports_fan 5/8, entertainment_fan 4/8, current_affairs_fan 6/8
- Creator change: Average 5.0/8 vs target 5-6. sports_fan solved 5/8 (in target band): sports obscurity 0.42->0.37 (small nudge); entertainment_fan solved 4/8 (too hard for them): entertainment clue obscurity 0.20->0.05, entertainment topic weight 1.31->1.42; current_affairs_fan solved 6/8 (in target band): current_affairs obscurity 0.32->0.37 (small nudge).

## Round 5 — 2026-12-28
- Solved: sports_fan 5/8, entertainment_fan 4/8, current_affairs_fan 6/8
- Creator change: Average 5.0/8 vs target 5-6. sports_fan solved 5/8 (in target band): sports obscurity 0.37->0.32 (small nudge); entertainment_fan solved 4/8 (too hard for them): entertainment clue obscurity 0.05->0.05, entertainment topic weight 1.42->1.52; current_affairs_fan solved 6/8 (in target band): current_affairs obscurity 0.37->0.42 (small nudge).

## Final run (unseen days, learned parameters frozen)
- Learned obscurity: {"sports": 0.315, "entertainment": 0.05, "current_affairs": 0.425, "other": 0.7}
- Learned topic weights: {"sports": 1.245, "entertainment": 1.525, "current_affairs": 1.175, "other": 1.0}
- final-1 solved: sports_fan 5/8, entertainment_fan 6/8, current_affairs_fan 6/8
- final-2 solved: sports_fan 6/8, entertainment_fan 5/8, current_affairs_fan 5/8
- final-3 solved: sports_fan 6/8, entertainment_fan 6/8, current_affairs_fan 6/8
