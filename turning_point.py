"""
turning_point.py
For every game where he reached a clearly winning position (+3 pawns or better)
but did NOT win, find the turning point (the move where the win slipped away),
work out what kind of mistake it was, and summarize the most common patterns.

Needs data/moves.csv (from analyze_games.py), data/games.csv and data/raw/.
Usage:
    python turning_point.py

Outputs:
    data/turning_points.csv        one row per game, with the game link to review
    charts/8_how_wins_slip_away.png
    charts/turning_points.txt      plain-English summary
"""

import io
import json
from pathlib import Path

import chess
import chess.pgn
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

DATA_DIR = Path("data")
RAW_DIR = DATA_DIR / "raw"
OUT = Path("charts")
OUT.mkdir(exist_ok=True)

WINNING = 300   # "clearly winning" = eval of +3 pawns or better (his point of view)
GONE = 100      # the advantage is "gone" once eval drops to +1 pawn or worse
BIG = 100       # a move must lose at least this much to count as a real mistake
VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3,
         chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 100}

NO_TURN = {"Lost on time while winning", "Drew while still better",
           "Other ending while still better"}   # the advantage never left the board

lines = []


def note(text=""):
    lines.append(text)
    print(text)


def load_pgns():
    pgns = {}
    for path in RAW_DIR.glob("*.json"):
        for g in json.loads(path.read_text()).get("games", []):
            if g.get("rules") == "chess" and g.get("pgn"):
                pgns[g["url"]] = g["pgn"]
    return pgns


def classify_mistake(pgn_text, color, move_number, san, best_san):
    """Replay the game to his turning-point move and say what kind of mistake it was."""
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    board = game.board()
    moves = list(game.mainline_moves())
    ply = 2 * (move_number - 1) + (0 if color == "white" else 1)
    if ply >= len(moves):
        return "Other big mistake"
    for mv in moves[:ply]:
        board.push(mv)
    my_color = board.turn
    if board.san(moves[ply]) != san:   # sanity check: make sure we found the right move
        return "Other big mistake"
    board.push(moves[ply])

    if ply + 1 < len(moves):           # look at the opponent's actual reply
        reply = moves[ply + 1]
        captured = board.piece_at(reply.to_square) if board.is_capture(reply) else None
        attacker = board.piece_at(reply.from_square)
        board.push(reply)
        if board.is_checkmate():
            return "Allowed checkmate"
        if captured is not None and captured.color == my_color and VALUE[captured.piece_type] >= 3:
            defended = board.is_attacked_by(my_color, reply.to_square)
            if (not defended) or VALUE[captured.piece_type] > VALUE[attacker.piece_type]:
                return "Hung a piece"

    if isinstance(best_san, str) and best_san.endswith("#"):
        return "Missed a mate"
    if isinstance(best_san, str) and "x" in best_san and "x" not in san:
        return "Missed a capture or tactic"
    return "Other big mistake"


# ---------------------------------------------------------------- load
moves = pd.read_csv(DATA_DIR / "moves.csv")
games = pd.read_csv(DATA_DIR / "games.csv").set_index("url")
pgns = load_pgns()

rows = []
reached_win = 0
for url, g in moves.groupby("url", sort=False):
    g = g.reset_index(drop=True)
    win_flags = (g["eval_before"] >= WINNING).to_numpy()
    if not win_flags.any() or url not in games.index:
        continue
    reached_win += 1
    meta = games.loc[url]
    if meta["result"] == "win":
        continue

    base = pd.to_numeric(str(meta["time_control"]).split("+")[0], errors="coerce")
    last = int(np.flatnonzero(win_flags)[-1])       # last time he was clearly winning
    after_last = np.arange(len(g)) >= last
    gone = np.flatnonzero((g["eval_after"].to_numpy() <= GONE) & after_last)

    row = {"url": url, "time_class": meta["time_class"], "color": meta["color"],
           "result": meta["result"], "end_reason": meta["end_reason"]}

    if gone.size == 0:
        # The advantage never disappeared on the board, yet he didn't win.
        if meta["result"] == "loss" and meta["end_reason"] == "timeout":
            cat = "Lost on time while winning"
        elif meta["result"] == "draw":
            cat = "Drew while still better"
        else:
            cat = "Other ending while still better"
        r = g.iloc[-1]
    else:
        window = g.iloc[last:gone[0] + 1]
        r = g.loc[window["cp_loss"].idxmax()]       # biggest single drop in that stretch
        if r["cp_loss"] < BIG:
            cat = "Gradual slide (no single big mistake)"
        else:
            cat = classify_mistake(pgns[url], meta["color"], int(r["move_number"]),
                                   r["san"], r["best_move_san"]) if url in pgns else "Other big mistake"

    row.update({
        "category": cat,
        "move_number": r["move_number"], "phase": r["phase"], "piece": r["piece"],
        "san": r["san"], "best_move_san": r["best_move_san"],
        "eval_before": r["eval_before"], "eval_after": r["eval_after"], "cp_loss": r["cp_loss"],
        "clock_left": r["clock_left"], "time_spent": r["time_spent"],
        "clock_frac": (r["clock_left"] / base) if pd.notna(r["clock_left"]) and base else np.nan,
    })
    rows.append(row)

tp = pd.DataFrame(rows)
if tp.empty:
    raise SystemExit("No games found where he reached +3 and didn't win.")
tp.to_csv(DATA_DIR / "turning_points.csv", index=False)

# ---------------------------------------------------------------- summary
note("HOW HIS WINNING POSITIONS SLIP AWAY")
note(f"- He reached a clearly winning position (+{WINNING // 100} or better) in {reached_win} games "
     f"and did not win {len(tp)} of them ({len(tp) / reached_win * 100:.0f}%).")
note(f"  Results of those {len(tp)}: " +
     ", ".join(f"{n} {k}" for k, n in tp["result"].value_counts().items()) + ".")

note("\nMost common ways it happened:")
counts = tp["category"].value_counts()
for cat, n in counts.items():
    note(f"- {cat}: {n} games ({n / len(tp) * 100:.0f}%)")

moved = tp[(~tp["category"].isin(NO_TURN)) & (tp["cp_loss"] >= BIG)]
if len(moved):
    note(f"\nAt the turning-point move itself (n={len(moved)} games):")
    note("- By phase: " + ", ".join(f"{k} {v / len(moved) * 100:.0f}%"
                                    for k, v in moved["phase"].value_counts().items()))
    note("- By piece moved: " + ", ".join(f"{k} {v / len(moved) * 100:.0f}%"
                                          for k, v in moved["piece"].value_counts().head(4).items()))
    spent = moved["time_spent"].dropna()
    if len(spent):
        note(f"- Median time he spent on that move: {spent.median():.1f}s; "
             f"{(spent >= 10).mean() * 100:.0f}% of the time he thought 10s or more.")
    frac = moved["clock_frac"].dropna()
    if len(frac):
        note(f"- {(frac < 0.25).mean() * 100:.0f}% of these moves came with under a quarter "
             f"of his starting clock left.")

timeouts = tp[tp["category"] == "Lost on time while winning"]
if len(timeouts):
    note(f"\nAlso review these {len(timeouts)} games lost on time while winning (clock management):")
    for u in timeouts["url"].head(5):
        note(f"- {u}")

note("\nGames to review first (biggest single throws):")
reviewable = tp[~tp["category"].isin(NO_TURN)].dropna(subset=["cp_loss"])
for _, r in reviewable.sort_values("cp_loss", ascending=False).head(8).iterrows():
    if r["cp_loss"] >= BIG:
        note(f"- {r['url']}  move {int(r['move_number'])}: played {r['san']}, "
             f"best was {r['best_move_san']} ({r['category']})")

note("\nCAVEATS\n- 'Winning' = Stockfish eval of +3 or better at depth 12; "
     "'turning point' = his biggest single drop between the last time he was winning and the "
     "moment the advantage was gone.\n- 'Hung a piece' and 'Allowed checkmate' use the opponent's "
     "actual next move, so a blunder the opponent didn't punish immediately shows up as "
     "'Other big mistake'.\n- With a few dozen games per category, treat the percentages as rough.")

(OUT / "turning_points.txt").write_text("\n".join(lines))

# ---------------------------------------------------------------- chart
fig, ax = plt.subplots(figsize=(9, 5))
order = counts.sort_values()
bars = ax.barh(order.index, order.values, color="tab:red", alpha=0.8)
for b, n in zip(bars, order.values):
    ax.text(b.get_width() + 0.2, b.get_y() + b.get_height() / 2, str(n), va="center")
ax.set_xlabel("Games")
ax.set_title(f"How he failed to win {len(tp)} games after reaching a winning position")
ax.grid(axis="x", alpha=0.3)
ax.set_axisbelow(True)
plt.tight_layout()
plt.savefig(OUT / "8_how_wins_slip_away.png", dpi=150)
plt.close()
print(f"\nSaved data/turning_points.csv, charts/8_how_wins_slip_away.png, charts/turning_points.txt")