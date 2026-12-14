# Chess Blunder Analyzer

A Python project that analyzes my Chess.com games using Stockfish to figure out where I make mistakes, why I lose games, and what I need to improve.

I analyzed **378 of my own rapid and blitz games, covering 12,245 moves**. I originally wanted to see whether I was losing because I played too quickly or struggled with time management. Instead, I found something different: my biggest weakness is making tactical mistakes in positions where I'm already winning.

## Key Findings

**1. I struggle to turn winning positions into wins.**

In 289 games, I reached a position where Stockfish gave me an advantage of at least 3 pawns. However, I only won 59% of those games. I drew 6% and actually lost 36% despite having a significant advantage.

**2. Most of my losses come down to tactical mistakes, not the clock.**

I looked at the turning point in the 119 games where I failed to win after reaching a winning position. Here's what I found:

| What happened at the turning point | Games |
|---|---:|
| Hung a piece | 29 |
| Missed a capture or tactic | 25 |
| Allowed checkmate | 6 |
| Missed a mate | 1 |
| Other major mistake | 55 |
| Lost on time while winning | 2 |
| Drew while still better | 1 |

In 61 of these 119 games, I either hung a piece, missed a tactical opportunity, or allowed or missed checkmate. Only 2 games were lost on time.

![How wins slip away](charts/8_how_wins_slip_away.png)

**3. Playing too fast isn't necessarily my problem.**

I wanted to test whether I tend to rush my moves when I'm ahead. Surprisingly, the data didn't really support that idea.

- I don't consistently play faster when winning. In blitz, the difference is only about 0.6 seconds per move (after removing captures), and in rapid there isn't a clear difference.
- More surprisingly, my faster moves actually result in fewer blunders when I'm winning. In blitz, the blunder rate is 13.9% for faster moves compared to 24.0% for slower moves. In rapid, it's 11.6% compared to 25.7%.

One possible explanation is that I spend more time thinking in complicated positions, which are naturally harder to play correctly. This is only a hypothesis, since the data can't prove why this happens.

Rather than simply telling myself to slow down, I think I need to develop a better habit of checking for my opponent's threats before making a move.

![Time spent by position](charts/9_speed_when_winning.png)

**4. Some other interesting patterns**

- I blunder about twice as often when I'm winning (17.2 blunders per 100 moves) as when the position is equal (8.6). Some of this is expected because there's more evaluation to lose when I'm ahead.
- The middlegame is where I make the most mistakes, with 15.3 blunders per 100 moves compared to 8.2 in the endgame. Queen moves are also particularly risky, with a rate of 15.0.
- Time pressure does have an effect. When I have less than 10% of my clock remaining, I average 14.6 blunders per 100 moves, compared to around 10–12 otherwise.

**5. How my chess has changed over time**

My blitz rating increased from around 905 to 1045, while my blunder rate dropped from 10.5 to 8.3 per 100 moves.

In rapid, my blunder rate went from 17.0 to 12.1, while my rating increased from around 727 to 750.

These changes are encouraging, but the statistical uncertainty is large enough that I can't confidently say the improvements in my blunder rate caused my rating gains.

![Progress over time](charts/6_blunders_over_time.png)

## How the Project Works

I split the project into five Python scripts, each handling a different part of the analysis.

| Script | Purpose |
|---|---|
| `fetch_games.py` | Downloads my Chess.com games through the API and separates them by time control. |
| `analyze_games.py` | Runs Stockfish on every position and measures how much each of my moves differs from the engine's best move. |
| `make_charts.py` | Generates the charts and summarizes the main findings. |
| `turning_point.py` | Finds the move where I lost my advantage in games I failed to win and identifies the type of mistake. |
| `speed_check.py` | Compares how quickly I play in different positions and whether faster moves lead to more blunders. |

## Methodology

Here are some of the main details behind the analysis:

- **Data:** I downloaded 1,821 games. Of those, 929 were standard chess games; the rest were variants like bughouse, which I excluded. I ultimately analyzed 378 rapid and blitz games. Bullet games aren't included yet.
- **Engine:** Stockfish 19, running at depth 12.
- **Centipawn loss:** Measures how much worse my move was compared to Stockfish's best move, with 100 centipawns equal to one pawn.
- **Move classifications:** An inaccuracy is 50+ centipawns lost, a mistake is 100+, and a blunder is 200+.
- **Evaluation cap:** Engine evaluations are capped at ±1,000 centipawns, including mate evaluations, to prevent already-decided positions from skewing the results.
- **Winning position:** An evaluation of +3 pawns or better (+1.5 for the speed analysis).
- **Turning point:** The move with the largest evaluation drop between the last clearly winning position and the point where I lost that advantage.
- **Mistake classification:** Categories like hanging a piece or allowing checkmate are identified by replaying the game and checking what the opponent actually did next.
- **Statistical uncertainty:** The progress and speed charts include approximate 95% uncertainty ranges. Categories with too few moves are excluded.

## Limitations

There are a few things to keep in mind when interpreting these results:

- Around 46% of turning points were classified as "other major mistake." I'd need to manually review those games to understand exactly what went wrong.
- Hanging a piece and allowing checkmate are only counted when the opponent immediately punishes the mistake, so these categories likely underestimate how often they happen.
- Stockfish at depth 12 is relatively fast, but it can still miss things in complicated tactical positions.
- The speed analysis can't distinguish between a difficult position causing a slower move and a slower move causing a mistake. That's why my explanation for the speed results is only a hypothesis.
- There weren't enough games in individual openings to draw meaningful conclusions.
- This analysis only looks at my own games, so the results shouldn't automatically be applied to other players.

## What's Next?

The biggest thing I want to work on is converting winning positions. Based on these results, I think developing a consistent habit of checking for threats could make a real difference.

I'm going to test this by using a simple checklist before every move when I'm ahead:

*What can my opponent capture, check, or attack after I make this move?*

After playing around 50 games with this habit, I'll run the analysis again on those games and compare the results. In particular, I want to see whether I convert more winning positions and make fewer mistakes like hanging pieces or missing tactics.

I'll add those results here once I have them.

## Running the Project

If you want to run the project yourself, here's how to get started:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install requests pandas python-chess matplotlib

python fetch_games.py YOUR_CHESSCOM_USERNAME
python analyze_games.py --limit 5     # Quick test first
python analyze_games.py               # Rapid + blitz
python make_charts.py
python turning_point.py
python speed_check.py
```

You'll also need Stockfish installed. On a Mac, you can install it with:

```bash
brew install stockfish
```

By default, `analyze_games.py` looks for Stockfish at `/opt/homebrew/bin/stockfish`. If it's installed somewhere else, you can specify its location with `--engine /path/to/stockfish`.

One other thing: Chess.com asks API users to identify themselves, so you'll need to update the `User-Agent` header on the first line of `fetch_games.py` with your own email address.

**Built with:** Python, pandas, python-chess, Stockfish, and matplotlib.