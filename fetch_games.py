"""
fetch_games.py
Download every public game for a Chess.com user, tag each game by time
control, and save a clean table (data/games.csv) plus all PGNs (data/games.pgn).

Usage:
    python fetch_games.py YOUR_CHESSCOM_USERNAME

Raw monthly downloads are cached in data/raw/, so re-running is fast.
"""

import argparse
import io
import json
import time
from pathlib import Path

import chess.pgn
import pandas as pd
import requests

# Chess.com asks API users to identify themselves. Put your own email here.
HEADERS = {"User-Agent": "chess-blunder-analyzer (student project; contact: YOUR_EMAIL@example.com)"}

DATA_DIR = Path("data")
RAW_DIR = DATA_DIR / "raw"

# Chess.com result codes that mean a draw. "win" is a win; anything else is a loss.
DRAW_CODES = {"agreed", "repetition", "stalemate", "insufficient", "50move", "timevsinsufficient"}


def get_json(url):
    resp = requests.get(url, headers=HEADERS, timeout=30)
    resp.raise_for_status()
    return resp.json()


def download_months(username):
    """Download each monthly archive to data/raw/. Skips months already saved,
    except the most recent one (it may still be getting new games)."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    archives = get_json(f"https://api.chess.com/pub/player/{username}/games/archives")["archives"]
    print(f"Found {len(archives)} monthly archives.")

    for i, url in enumerate(archives):
        month = "-".join(url.rstrip("/").split("/")[-2:])  # e.g. 2025-03
        path = RAW_DIR / f"{month}.json"
        is_latest = i == len(archives) - 1
        if path.exists() and not is_latest:
            continue
        print(f"Downloading {month} ...")
        path.write_text(json.dumps(get_json(url)))
        time.sleep(0.5)  # be polite to the API


def build_table(username):
    """Read the cached months and return (DataFrame, list of PGN strings)."""
    uname = username.lower()
    rows, pgns = [], []

    for path in sorted(RAW_DIR.glob("*.json")):
        for g in json.loads(path.read_text()).get("games", []):
            # Skip variants (chess960, etc.) and games without a PGN
            if g.get("rules") != "chess" or not g.get("pgn"):
                continue

            is_white = g["white"]["username"].lower() == uname
            me = g["white"] if is_white else g["black"]
            opp = g["black"] if is_white else g["white"]

            if me["result"] == "win":
                result = "win"
            elif me["result"] in DRAW_CODES:
                result = "draw"
            else:
                result = "loss"

            game = chess.pgn.read_game(io.StringIO(g["pgn"]))
            if game is None:
                continue
            h = game.headers
            plies = sum(1 for _ in game.mainline_moves())

            rows.append({
                "url": g["url"],
                "end_time": pd.to_datetime(g["end_time"], unit="s"),
                "time_class": g["time_class"],        # bullet / blitz / rapid / daily
                "time_control": g["time_control"],    # e.g. "180+2"
                "color": "white" if is_white else "black",
                "my_rating": me["rating"],
                "opp_rating": opp["rating"],
                "result": result,
                "end_reason": me["result"] if result != "win" else opp["result"],
                "eco": h.get("ECO", ""),
                "opening_url": h.get("ECOUrl", ""),
                "plies": plies,
            })
            pgns.append(g["pgn"])

    df = pd.DataFrame(rows).sort_values("end_time").reset_index(drop=True)
    return df, pgns


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("username", help="Chess.com username")
    args = parser.parse_args()

    DATA_DIR.mkdir(exist_ok=True)
    download_months(args.username)
    df, pgns = build_table(args.username)

    df.to_csv(DATA_DIR / "games.csv", index=False)
    (DATA_DIR / "games.pgn").write_text("\n\n".join(pgns))

    print(f"\nSaved {len(df)} games to {DATA_DIR / 'games.csv'}")
    print("\nGames per time control:")
    print(df["time_class"].value_counts().to_string())
    print("\nWin rate by time control and color:")
    print(
        df.assign(win=df["result"] == "win")
        .groupby(["time_class", "color"])["win"]
        .agg(["mean", "count"])
        .round(3)
        .to_string()
    )


if __name__ == "__main__":
    main()
