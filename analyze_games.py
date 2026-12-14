"""
analyze_games.py
Run Stockfish over your Chess.com games, score every move YOU played, and
save the results to data/moves.csv.

Usage (quick test on 5 games first!):
    python analyze_games.py --limit 5

Full run on rapid + blitz (the default):
    python analyze_games.py

Add bullet later:
    python analyze_games.py --time-classes bullet

Results are saved after every game, so you can stop (Ctrl+C) and re-run at any
time. Games already analyzed are skipped.
"""

import argparse
import json
import time
from pathlib import Path

import chess
import chess.engine
import chess.pgn
import io
import pandas as pd

DATA_DIR = Path("data")
RAW_DIR = DATA_DIR / "raw"
GAMES_CSV = DATA_DIR / "games.csv"
MOVES_CSV = DATA_DIR / "moves.csv"

# ---- Settings you can explain in your README -------------------------------
CAP = 1000            # evals are capped at +/-1000 centipawns (10 pawns), mates included
INACCURACY = 50       # centipawns lost
MISTAKE = 100
BLUNDER = 200
WINNING = 150         # you were "winning" if eval before your move was >= +150
LOSING = -150
MATE_SCORE = 10000    # how many centipawns a forced mate is worth before capping
# -----------------------------------------------------------------------------


def load_pgns():
    """Map game url -> PGN text, from the cached raw downloads."""
    pgns = {}
    for path in RAW_DIR.glob("*.json"):
        for g in json.loads(path.read_text()).get("games", []):
            if g.get("rules") == "chess" and g.get("pgn"):
                pgns[g["url"]] = g["pgn"]
    return pgns


def parse_time_control(tc):
    """'180+2' -> (180, 2); '600' -> (600, 0). Returns (None, 0) if unparseable."""
    try:
        base, _, inc = tc.partition("+")
        return int(base), int(inc) if inc else 0
    except ValueError:
        return None, 0


def clamp(x):
    return max(-CAP, min(CAP, x))


def evaluate(engine, board, depth):
    """Return (eval in centipawns from WHITE's point of view, capped; best move)."""
    if board.is_checkmate():
        # The side to move has been mated.
        return (-CAP if board.turn == chess.WHITE else CAP), None
    if board.is_game_over():
        return 0, None
    info = engine.analyse(board, chess.engine.Limit(depth=depth))
    score = info["score"].white().score(mate_score=MATE_SCORE)
    pv = info.get("pv")
    return clamp(score), (pv[0] if pv else None)


def label_for(cp_loss):
    if cp_loss >= BLUNDER:
        return "blunder"
    if cp_loss >= MISTAKE:
        return "mistake"
    if cp_loss >= INACCURACY:
        return "inaccuracy"
    return "ok"


def phase_for(move_number):
    # Simple, explainable rule. Feel free to improve it (e.g. use material).
    if move_number <= 10:
        return "opening"
    if move_number <= 30:
        return "middlegame"
    return "endgame"


def analyze_game(engine, pgn_text, my_color, time_control, depth):
    """Return a list of dicts, one per move played by `my_color`."""
    game = chess.pgn.read_game(io.StringIO(pgn_text))
    board = game.board()
    base, inc = parse_time_control(time_control)
    last_clock = {chess.WHITE: base, chess.BLACK: base}

    eval_before_pos, best_move = evaluate(engine, board, depth)
    rows = []

    for node in game.mainline():
        move = node.move
        mover = board.turn
        move_number = board.fullmove_number
        piece = chess.piece_name(board.piece_at(move.from_square).piece_type)
        is_capture = board.is_capture(move)
        san = board.san(move)
        best_san = board.san(best_move) if best_move else ""

        clock = node.clock()  # seconds left after this move (None if no clock data)
        time_spent = None
        if clock is not None and last_clock[mover] is not None:
            time_spent = round(max(0.0, last_clock[mover] - clock + inc), 1)
        if clock is not None:
            last_clock[mover] = clock

        board.push(move)
        eval_after_pos, next_best = evaluate(engine, board, depth)

        if mover == my_color:
            sign = 1 if my_color == chess.WHITE else -1
            before = sign * eval_before_pos   # from MY point of view
            after = sign * eval_after_pos
            cp_loss = max(0, before - after)
            rows.append({
                "move_number": move_number,
                "phase": phase_for(move_number),
                "san": san,
                "piece": piece,
                "is_capture": is_capture,
                "best_move_san": best_san,
                "eval_before": before,
                "eval_after": after,
                "cp_loss": cp_loss,
                "label": label_for(cp_loss),
                "position": ("winning" if before >= WINNING
                             else "losing" if before <= LOSING else "equal"),
                "clock_left": round(clock, 1) if clock is not None else None,
                "time_spent": time_spent,
            })

        eval_before_pos, best_move = eval_after_pos, next_best

    return rows


def print_summary():
    df = pd.read_csv(MOVES_CSV)
    g = df.groupby("time_class")
    summary = pd.DataFrame({
        "games": g["url"].nunique(),
        "moves": g.size(),
        "avg_cp_loss": g["cp_loss"].mean().round(1),
        "blunders_per_100": (g["label"].apply(lambda s: (s == "blunder").mean()) * 100).round(2),
    })
    print("\nSummary of analyzed games:")
    print(summary.to_string())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--engine", default="/opt/homebrew/bin/stockfish", help="path to Stockfish")
    p.add_argument("--depth", type=int, default=12, help="search depth (higher = slower, more accurate)")
    p.add_argument("--time-classes", nargs="+", default=["rapid", "blitz"])
    p.add_argument("--limit", type=int, default=None, help="only analyze this many new games (for testing)")
    args = p.parse_args()

    games = pd.read_csv(GAMES_CSV)
    games = games[games["time_class"].isin(args.time_classes)]

    done = set()
    if MOVES_CSV.exists():
        done = set(pd.read_csv(MOVES_CSV, usecols=["url"])["url"])
    todo = games[~games["url"].isin(done)]
    if args.limit:
        todo = todo.head(args.limit)

    pgns = load_pgns()
    print(f"{len(games)} games match {args.time_classes}; {len(done)} already analyzed; "
          f"analyzing {len(todo)} now at depth {args.depth}.")
    if todo.empty:
        if MOVES_CSV.exists():
            print_summary()
        return

    engine = chess.engine.SimpleEngine.popen_uci(args.engine)
    try:
        engine.configure({"Threads": 2, "Hash": 256})
    except chess.engine.EngineError:
        pass  # fine, just use the defaults

    start = time.time()
    try:
        for i, (_, row) in enumerate(todo.iterrows(), start=1):
            pgn_text = pgns.get(row["url"])
            if not pgn_text:
                continue
            my_color = chess.WHITE if row["color"] == "white" else chess.BLACK
            rows = analyze_game(engine, pgn_text, my_color, row["time_control"], args.depth)
            if not rows:
                continue

            out = pd.DataFrame(rows)
            out.insert(0, "url", row["url"])
            out.insert(1, "time_class", row["time_class"])
            out.insert(2, "color", row["color"])
            out.to_csv(MOVES_CSV, mode="a", header=not MOVES_CSV.exists(), index=False)

            elapsed = time.time() - start
            eta_min = elapsed / i * (len(todo) - i) / 60
            print(f"[{i}/{len(todo)}] {len(rows)} moves analyzed "
                  f"({elapsed / 60:.1f} min elapsed, ~{eta_min:.0f} min left)")
    except KeyboardInterrupt:
        print("\nStopped. Progress is saved; run the script again to continue.")
    finally:
        engine.quit()

    if MOVES_CSV.exists():
        print_summary()


if __name__ == "__main__":
    main()