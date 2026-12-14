"""
make_charts.py
Turn data/moves.csv + data/games.csv into charts (charts/*.png) and a short
plain-English findings file (charts/findings.txt).

Usage:
    python make_charts.py

Needs matplotlib:  python -m pip install matplotlib
"""

import re
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # save to files, don't open windows
import matplotlib.pyplot as plt
import pandas as pd

OUT = Path("charts")
OUT.mkdir(exist_ok=True)

MIN_MOVES = 100       # ignore categories with fewer moves than this (too noisy)
MIN_GAMES = 15        # ignore openings played fewer times than this
BLOWN_WIN_EVAL = 300  # "had a winning position" = eval of +3 pawns or better

# ---------------------------------------------------------------- load data
moves = pd.read_csv("data/moves.csv")
games = pd.read_csv("data/games.csv", parse_dates=["end_time"])

df = moves.merge(
    games[["url", "end_time", "time_control", "result", "opening_url"]],
    on="url", how="left",
)
df["is_blunder"] = df["label"] == "blunder"
df["base_time"] = pd.to_numeric(df["time_control"].str.split("+").str[0], errors="coerce")
df["clock_frac"] = (df["clock_left"] / df["base_time"]).clip(upper=1.0)

findings = []


def note(text):
    findings.append(text)
    print(text)


# ---------------------------------------------------------------- helpers
def rate_table(data, by):
    """Blunders per 100 moves for each group, dropping groups with too few moves."""
    g = data.groupby(by)["is_blunder"]
    t = pd.DataFrame({"moves": g.size(), "rate": g.mean() * 100})
    return t[t["moves"] >= MIN_MOVES]


def bar_chart(col, order, title, xlabel, fname):
    """Grouped bar chart of blunder rate by `col`, one bar per time control."""
    table = rate_table(df, ["time_class", col])
    pivot = table["rate"].unstack("time_class").reindex(order).dropna(how="all")
    if pivot.empty:
        return None
    ax = pivot.plot(kind="bar", figsize=(8, 5), rot=0, width=0.8)
    ax.set_ylabel("Blunders per 100 moves")
    ax.set_xlabel(xlabel)
    ax.set_title(title)
    ax.grid(axis="y", alpha=0.3)
    ax.set_axisbelow(True)
    plt.tight_layout()
    plt.savefig(OUT / fname, dpi=150)
    plt.close()
    return pivot


def describe_extremes(pivot, what):
    """One sentence: which category has the highest and lowest overall rate."""
    if pivot is None:
        return
    avg = pivot.mean(axis=1).dropna()
    hi, lo = avg.idxmax(), avg.idxmin()
    note(f"- {what}: blunder rate is highest at '{hi}' ({avg[hi]:.1f} per 100 moves) "
         f"and lowest at '{lo}' ({avg[lo]:.1f}).")


# ---------------------------------------------------------------- overall
note("OVERALL")
for tc, sub in df.groupby("time_class"):
    note(f"- {tc}: {sub['url'].nunique()} games, {len(sub)} moves, "
         f"{sub['is_blunder'].mean() * 100:.1f} blunders per 100 moves, "
         f"average centipawn loss {sub['cp_loss'].mean():.0f}.")

# ---------------------------------------------------------------- 1. clock
note("\nTIME PRESSURE")
clock_labels = ["0-10%", "10-25%", "25-50%", "50-75%", "75-100%"]
df["clock_bin"] = pd.cut(df["clock_frac"], [-0.001, 0.10, 0.25, 0.50, 0.75, 1.0],
                         labels=clock_labels).astype(object)
p = bar_chart("clock_bin", clock_labels,
              "Blunder rate by share of starting clock remaining",
              "Clock remaining (% of starting time)", "1_blunders_by_clock.png")
describe_extremes(p, "By clock remaining")

# ---------------------------------------------------------------- 2. time spent
spent_labels = ["<1s", "1-3s", "3-10s", "10-30s", "30s+"]
df["spent_bin"] = pd.cut(df["time_spent"], [-0.001, 1, 3, 10, 30, float("inf")],
                         labels=spent_labels).astype(object)
p = bar_chart("spent_bin", spent_labels,
              "Blunder rate by time spent on the move",
              "Time spent on the move", "2_blunders_by_time_spent.png")
describe_extremes(p, "By time spent on a move")

# ---------------------------------------------------------------- 3. phase
note("\nWHERE THE BLUNDERS HAPPEN")
phases = ["opening", "middlegame", "endgame"]
p = bar_chart("phase", phases, "Blunder rate by game phase", "Game phase",
              "3_blunders_by_phase.png")
describe_extremes(p, "By game phase")

# ---------------------------------------------------------------- 4. piece
pieces = ["pawn", "knight", "bishop", "rook", "queen", "king"]
p = bar_chart("piece", pieces, "Blunder rate by piece moved", "Piece moved",
              "4_blunders_by_piece.png")
describe_extremes(p, "By piece moved")

# ---------------------------------------------------------------- 5. position
note("\nWINNING POSITIONS")
statuses = ["winning", "equal", "losing"]
p = bar_chart("position", statuses,
              "Blunder rate by how the position stood before the move",
              "Position before the move (from my point of view)",
              "5_blunders_by_position.png")
describe_extremes(p, "By position status")

per_game = df.groupby("url").agg(
    max_eval=("eval_before", "max"),
    result=("result", "first"),
    time_class=("time_class", "first"),
)
had_win = per_game[per_game["max_eval"] >= BLOWN_WIN_EVAL]
if len(had_win):
    outcomes = had_win["result"].value_counts(normalize=True) * 100
    note(f"- In {len(had_win)} games he reached a winning position "
         f"(eval +{BLOWN_WIN_EVAL / 100:.0f} or better at some point). "
         f"He went on to win {outcomes.get('win', 0):.0f}%, "
         f"draw {outcomes.get('draw', 0):.0f}% and lose {outcomes.get('loss', 0):.0f}% of them.")

# ---------------------------------------------------------------- 6. over time
note("\nPROGRESS OVER TIME")
MIN_MONTH_MOVES = 150   # a month needs this many analyzed moves to get a point
MIN_MONTH_GAMES = 5     # ...and this many games to get a rating point
COLORS = {"bullet": "tab:green", "blitz": "tab:blue", "rapid": "tab:orange"}


def month_runs(periods):
    """Group a sorted list of months into runs of back-to-back months."""
    runs, run = [], [0]
    for i in range(1, len(periods)):
        if periods[i].ordinal - periods[i - 1].ordinal <= 1:
            run.append(i)
        else:
            runs.append(run)
            run = [i]
    runs.append(run)
    return runs


def plot_months(ax, periods, y, color, label, yerr=None, counts=None):
    """Dots for every month; lines only between back-to-back months."""
    x = pd.PeriodIndex(periods).to_timestamp()
    y = list(y)
    for run in month_runs(periods):
        if len(run) > 1:
            ax.plot(x[run], [y[i] for i in run], color=color, linewidth=1.2, alpha=0.6)
    ax.errorbar(x, y, yerr=yerr, fmt="o", color=color, capsize=3, label=label)
    if counts is not None:
        for xi, yi, c in zip(x, y, counts):
            ax.annotate(str(c), (xi, yi), textcoords="offset points", xytext=(0, 9),
                        ha="center", fontsize=7, color="gray")


df["month"] = df["end_time"].dt.to_period("M")
t = rate_table(df, ["time_class", "month"])
t = t[t["moves"] >= MIN_MONTH_MOVES]

games_a = games[games["url"].isin(df["url"].unique())].copy()
games_a["month"] = games_a["end_time"].dt.to_period("M")
rt = games_a.groupby(["time_class", "month"]).agg(rating=("my_rating", "mean"),
                                                   games=("my_rating", "size"))
rt = rt[rt["games"] >= MIN_MONTH_GAMES]

if not t.empty:
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 8), sharex=True,
                                   gridspec_kw={"height_ratios": [3, 2]})
    for tc in t.index.get_level_values("time_class").unique():
        sub = t.xs(tc, level="time_class")
        p = sub["rate"] / 100
        err = 1.96 * (p * (1 - p) / sub["moves"]) ** 0.5 * 100   # ~95% range
        plot_months(ax1, list(sub.index), sub["rate"], COLORS.get(tc), tc,
                    yerr=err.values, counts=sub["moves"].astype(int))
        if tc in rt.index.get_level_values("time_class"):
            r = rt.xs(tc, level="time_class")
            plot_months(ax2, list(r.index), r["rating"], COLORS.get(tc), tc)

        # Plain-English verdict: is first-to-last change bigger than the noise?
        if len(sub) >= 2:
            first, last = sub.iloc[0], sub.iloc[-1]
            e1, e2 = err.iloc[0], err.iloc[-1]
            diff = last["rate"] - first["rate"]
            verdict = ("bigger than the noise, so likely a real change"
                       if abs(diff) > (e1 ** 2 + e2 ** 2) ** 0.5 else
                       "within the noise, so not clearly a change")
            note(f"- {tc}: blunder rate went from {first['rate']:.1f} ({sub.index[0]}) to "
                 f"{last['rate']:.1f} ({sub.index[-1]}), a change of {diff:+.1f} that is {verdict}.")
        if tc in rt.index.get_level_values("time_class"):
            r = rt.xs(tc, level="time_class")
            if len(r) >= 2:
                note(f"  {tc} rating (monthly average): {r['rating'].iloc[0]:.0f} ({r.index[0]}) "
                     f"to {r['rating'].iloc[-1]:.0f} ({r.index[-1]}).")

    ax1.set_ylabel("Blunders per 100 moves")
    ax1.set_title("Blunder rate by month\n(dots = months, lines only join back-to-back months, "
                  "bars = approx. 95% range, numbers = moves analyzed)", fontsize=10)
    ax2.set_ylabel("Average rating")
    ax2.set_title("Average rating in the same months", fontsize=10)
    for ax in (ax1, ax2):
        ax.grid(alpha=0.3)
        ax.legend()
    plt.tight_layout()
    plt.savefig(OUT / "6_blunders_over_time.png", dpi=150)
    plt.close()
else:
    note("- Not enough moves per month for a trend chart.")


# ---------------------------------------------------------------- 7. openings
def opening_name(url):
    if not isinstance(url, str) or not url:
        return "Unknown"
    slug = url.rstrip("/").split("/")[-1]
    words = []
    for w in slug.split("-"):
        if re.match(r"^\d", w):
            break
        words.append(w)
    return " ".join(words[:2]) or "Unknown"


analyzed = games[games["url"].isin(df["url"].unique())].copy()
analyzed["opening"] = analyzed["opening_url"].apply(opening_name)
analyzed["score"] = analyzed["result"].map({"win": 1.0, "draw": 0.5, "loss": 0.0})
op = analyzed.groupby(["color", "opening"]).agg(games=("score", "size"), score=("score", "mean"))
op = op[(op["games"] >= MIN_GAMES) & (op.index.get_level_values("opening") != "Unknown")]
op = op.sort_values("games", ascending=False).head(10)
note("\nOPENINGS")
if not op.empty:
    labels = [f"{c.title()}: {o} (n={n})" for (c, o), n in zip(op.index, op["games"])]
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.barh(labels[::-1], op["score"].values[::-1] * 100)
    ax.axvline(50, color="gray", linestyle="--", linewidth=1)
    ax.set_xlabel("Score % (win = 1, draw = 0.5)")
    ax.set_title(f"Results in his most-played openings (min {MIN_GAMES} games)")
    plt.tight_layout()
    plt.savefig(OUT / "7_openings.png", dpi=150)
    plt.close()
    best, worst = op["score"].idxmax(), op["score"].idxmin()
    note(f"- Best of his common openings: {best[0]} {best[1]} "
         f"({op.loc[best, 'score'] * 100:.0f}% over {int(op.loc[best, 'games'])} games). "
         f"Worst: {worst[0]} {worst[1]} "
         f"({op.loc[worst, 'score'] * 100:.0f}% over {int(op.loc[worst, 'games'])} games).")
else:
    note(f"- No opening has {MIN_GAMES}+ games yet.")

note("\nCAVEATS\n- Blunder = a move losing 200+ centipawns per Stockfish at depth 12; "
     "evals capped at +/-1000.\n- Categories with fewer than "
     f"{MIN_MOVES} moves are left out, so differences between close bars may be noise.\n"
     "- Opening names are shortened to their first two words, so variations are grouped together.")

(OUT / "findings.txt").write_text("\n".join(findings))
print(f"\nSaved charts and findings.txt to {OUT}/")