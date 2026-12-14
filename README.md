# Chess Blunder Analyzer

A Python pipeline that downloads my Chess.com games, scores every move I played with Stockfish, and finds out where, when, and why I lose games, especially games I should have won.

I analyzed **378 of my own rapid and blitz games (12,245 moves)**. The biggest surprise: my problem isn't the clock or playing too fast. It's tactical safety in winning positions.

## Key findings

**1. I fail to convert a lot of winning positions.**
In 289 games I reached a clearly winning position (Stockfish eval of +3 pawns or better). I won 59% of them, drew 6%, and lost 36%.

**2. The cause is mostly tactics, not time.**
Of the 119 games I didn't win after being ahead:

| What happened at the turning point | Games |
|---|---|
| Hung a piece | 29 |
| Missed a capture or tactic | 25 |
| Allowed checkmate | 6 |
| Missed a mate | 1 |
| Other big mistake (not classified automatically) | 55 |
| Lost on time while winning | 2 |
| Drew while still better | 1 |

About half (61 of 119) were hung pieces, missed captures, or allowed or missed mates. Only 2 were lost on time.

![How wins slip away](charts/8_how_wins_slip_away.png)

**3. Playing fast is not the problem.**
I tested the idea that I rush when I'm ahead:
- I am not clearly faster when winning. In blitz the gap is about 0.6 seconds per move (and only after removing captures); in rapid there's no clear difference.
- When winning, my *faster* moves blunder **less**: 13.9% vs 24.0% in blitz, and 11.6% vs 25.7% in rapid.

My interpretation (a hypothesis, not proven): the moves I think longest about are in the most complicated positions, which are the hardest to get right. The fix is not "slow down." It's a better checking habit.

![Time spent by position](charts/9_speed_when_winning.png)

**4. Other patterns**
- Blunders are twice as frequent when I'm winning (17.2 per 100 moves) as when the position is equal (8.6). Part of this is mechanical, since there is more eval to lose when ahead.
- The middlegame is the riskiest phase (15.3 blunders per 100 moves vs 8.2 in the endgame), and queen moves are the riskiest piece (15.0).
- Time pressure matters, but less than the tactics: with under 10% of my clock left I blunder 14.6 per 100 moves, vs about 10 to 12 otherwise.

**5. Progress over time**
My average blitz rating rose from about 905 to 1045 while my blitz blunder rate went from 10.5 to 8.3 per 100 moves. In rapid, my blunder rate went from 17.0 to 12.1 while my rating moved from about 727 to 750. Statistically, both blunder-rate changes are within the noise, so I can't claim they caused the rating gains.

![Progress over time](charts/6_blunders_over_time.png)

## How it works

| Script | What it does |
|---|---|
| `fetch_games.py` | Downloads all my games from the Chess.com API and tags them by time control |
| `analyze_games.py` | Runs Stockfish on every position and scores each move I played |
| `make_charts.py` | Builds the charts and a plain-English findings summary |
| `turning_point.py` | For games I didn't win from a winning position, finds the move where the win slipped away and classifies the mistake |
| `speed_check.py` | Tests whether I play faster when winning, and whether speed costs me |

## Method and definitions

- **Data:** 1,821 games downloaded; 929 were standard chess (the rest were bughouse and other variants, which I excluded). I analyzed the 378 rapid and blitz games. Bullet is not included yet.
- **Engine:** Stockfish 19 at depth 12.
- **Centipawn loss:** how much worse my move was than Stockfish's best move, in hundredths of a pawn.
- **Labels:** inaccuracy = 50+ centipawns lost, mistake = 100+, **blunder = 200+**.
- **Eval cap:** evaluations are capped at ±1000 centipawns, mates included, so already-decided positions don't inflate the numbers.
- **"Winning":** eval of +3 pawns or better (+1.5 for the speed check).
- **Turning point:** the move with my biggest single drop between the last time I was clearly winning and the moment the advantage was gone.
- **Mistake types** (hung a piece, allowed mate, etc.) are detected by replaying the game and looking at the opponent's actual next move.
- **Uncertainty:** the progress and speed charts show approximate 95% ranges, and categories with too few moves are left out.

## Limitations

- About 46% of turning points ended up as "other big mistake." I'd need to review those games by hand to understand them.
- "Hung a piece" and "allowed checkmate" only count blunders the opponent punished immediately, so they slightly undercount.
- Depth 12 is fast but not perfect in sharp tactical positions.
- The speed analysis can't separate "hard position" from "fast move," so the explanation in finding 3 is a hypothesis.
- Opening results had too few games per opening to draw conclusions.
- This is one player's data (mine), so the patterns may not generalize.

## What I'm doing next

I'm going to test whether a checklist actually helps. Before each move when I'm ahead, I'll ask: *What can my opponent capture, check, or attack after this move?* After about 50 games using it, I'll re-run the pipeline on just the new games and compare how often I convert winning positions and how often I hang pieces or miss tactics. I'll add the results here.

## Running it yourself

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install requests pandas python-chess matplotlib

python fetch_games.py YOUR_CHESSCOM_USERNAME
python analyze_games.py --limit 5     # quick test first
python analyze_games.py               # rapid + blitz; add --time-classes bullet for bullet
python make_charts.py
python turning_point.py
python speed_check.py
```

You'll need Stockfish installed (`brew install stockfish` on a Mac). `analyze_games.py` looks for it at `/opt/homebrew/bin/stockfish` by default; use `--engine /path/to/stockfish` if yours is elsewhere. Open the first line of `fetch_games.py` and put your own email in the `User-Agent` header, because Chess.com asks API users to identify themselves.

**Built with:** Python, pandas, python-chess, Stockfish, matplotlib