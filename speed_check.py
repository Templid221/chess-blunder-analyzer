"""
speed_check.py
Question: does he play faster when he is winning, and does that speed cost him?

It compares how long he spends per move when winning, equal, and losing, and then
checks whether fast moves in winning positions blunder more often.

To keep the comparison fair it only uses MIDDLEGAME moves (opening moves are
fast in every position) made with at least 25% of the starting clock left
(so time pressure doesn't explain the speed). Each time control is analyzed
separately.

Usage:
    python3 speed_check.py

Outputs: charts/9_speed_when_winning.png and charts/speed_check.txt
"""

import os
from pathlib import Path

os.chdir(Path(__file__).resolve().parent)   # always work from this script's own folder

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

OUT = Path("charts")
OUT.mkdir(exist_ok=True)

MIN_CLOCK = 0.25      # only moves made with at least this share of the starting clock left
MIN_GROUP = 50        # skip groups smaller than this
BOOT = 1000           # bootstrap resamples
STATUSES = ["winning", "equal", "losing"]
rng = np.random.default_rng(0)
lines = []


def note(text=""):
    lines.append(text)
    print(text)


def boot_medians(x):
    x = np.asarray(x, dtype=float)
    return np.median(rng.choice(x, size=(BOOT, len(x))), axis=1)


def median_ci(x):
    m = boot_medians(x)
    return np.median(x), np.percentile(m, 2.5), np.percentile(m, 97.5)


def diff_ci(a, b):
    """Difference in medians (a - b) with an approximate 95% range."""
    d = boot_medians(a) - boot_medians(b)
    return np.median(a) - np.median(b), np.percentile(d, 2.5), np.percentile(d, 97.5)


# ---------------------------------------------------------------- load
moves = pd.read_csv("data/moves.csv")
games = pd.read_csv("data/games.csv")[["url", "time_control"]]
df = moves.merge(games, on="url", how="left")
df["base"] = pd.to_numeric(df["time_control"].str.split("+").str[0], errors="coerce")
df["clock_frac"] = df["clock_left"] / df["base"]
df["is_blunder"] = df["label"] == "blunder"

mid = df[(df["phase"] == "middlegame") & df["time_spent"].notna()
         & (df["clock_frac"] >= MIN_CLOCK) & df["position"].isin(STATUSES)]

note("DOES HE PLAY FASTER WHEN WINNING?")
note(f"(Middlegame moves with at least {MIN_CLOCK:.0%} of the clock left; "
     f"'winning' = eval +1.5 or better, 'losing' = -1.5 or worse.)\n")

chart_data = {}
faster_count, tested = 0, 0
for tc in [c for c in ["bullet", "blitz", "rapid"] if c in mid["time_class"].unique()]:
    sub = mid[mid["time_class"] == tc]
    groups = {s: sub.loc[sub["position"] == s, "time_spent"].to_numpy() for s in STATUSES}
    note(f"{tc.upper()}")
    parts = []
    for s in STATUSES:
        if len(groups[s]) >= MIN_GROUP:
            med, lo, hi = median_ci(groups[s])
            chart_data[(tc, s)] = (med, lo, hi)
            parts.append(f"{s} median {med:.1f}s (n={len(groups[s])})")
        else:
            parts.append(f"{s}: too few moves (n={len(groups[s])})")
    note("- " + " | ".join(parts))

    # Fairness check: same comparison without captures (recaptures are always quick)
    nocap = sub[~sub["is_capture"]]
    for label, data in [("all moves", sub), ("excluding captures", nocap)]:
        w = data.loc[data["position"] == "winning", "time_spent"].to_numpy()
        e = data.loc[data["position"] == "equal", "time_spent"].to_numpy()
        if len(w) >= MIN_GROUP and len(e) >= MIN_GROUP:
            d, lo, hi = diff_ci(w, e)
            if hi < 0:
                verdict = "he IS faster when winning (the range is entirely below zero)"
            elif lo > 0:
                verdict = "he is SLOWER when winning (the range is entirely above zero)"
            else:
                verdict = "no clear difference (the range includes zero)"
            note(f"- Winning vs equal, {label}: {d:+.1f}s per move (95% range {lo:+.1f}s to {hi:+.1f}s): {verdict}.")
            if label == "all moves":
                tested += 1
                faster_count += hi < 0

    # Does speed cost him when he is winning?
    typical = sub["time_spent"].median()
    win = sub[sub["position"] == "winning"]
    fast, slow = win[win["time_spent"] < typical], win[win["time_spent"] >= typical]
    if len(fast) >= MIN_GROUP and len(slow) >= MIN_GROUP:
        p1, p2 = fast["is_blunder"].mean(), slow["is_blunder"].mean()
        se = (p1 * (1 - p1) / len(fast) + p2 * (1 - p2) / len(slow)) ** 0.5
        d = (p1 - p2) * 100
        clear = abs(p1 - p2) > 1.96 * se
        note(f"- When winning, moves faster than his typical {typical:.1f}s blunder {p1 * 100:.1f}% "
             f"of the time (n={len(fast)}) vs {p2 * 100:.1f}% for slower moves (n={len(slow)}): "
             f"a gap of {d:+.1f} points that is {'likely real' if clear else 'within the noise'}.")
    note("")

note("HOW TO READ THIS")
if tested:
    note(f"- Faster-when-winning shows up clearly in {faster_count} of {tested} time controls tested.")
note("- Moves in winning positions are often simpler (recaptures, forced replies), which "
     "makes them quicker for anyone, so a speed gap alone doesn't prove he is careless.\n"
     "- The fast-vs-slow blunder comparison is the stronger test, but it can also be fooled: "
     "hard moves take longer and are harder to get right. Treat it as a hint, not proof.\n"
     "- The real test is behavioral: if he adds a 'slow down when ahead' habit and these numbers "
     "change in future games, that is the evidence.")

(OUT / "speed_check.txt").write_text("\n".join(lines))

# ---------------------------------------------------------------- chart
if chart_data:
    tcs = sorted({tc for tc, _ in chart_data})
    width = 0.8 / len(tcs)
    fig, ax = plt.subplots(figsize=(8, 5))
    colors = {"bullet": "tab:green", "blitz": "tab:blue", "rapid": "tab:orange"}
    for i, tc in enumerate(tcs):
        xs, meds, errs = [], [], [[], []]
        for j, s in enumerate(STATUSES):
            if (tc, s) in chart_data:
                med, lo, hi = chart_data[(tc, s)]
                xs.append(j + i * width - 0.4 + width / 2)
                meds.append(med)
                errs[0].append(med - lo)
                errs[1].append(hi - med)
        ax.bar(xs, meds, width=width, yerr=errs, capsize=3, label=tc, color=colors.get(tc))
    ax.set_xticks(range(len(STATUSES)))
    ax.set_xticklabels(STATUSES)
    ax.set_ylabel("Median seconds per move")
    ax.set_xlabel("Position before the move (from his point of view)")
    ax.set_title("How long he thinks, by position\n(middlegame, 25%+ of clock left; bars = approx. 95% range)",
                 fontsize=10)
    ax.grid(axis="y", alpha=0.3)
    ax.set_axisbelow(True)
    ax.legend()
    plt.tight_layout()
    plt.savefig(OUT / "9_speed_when_winning.png", dpi=150)
    plt.close()

print("\nSaved charts/9_speed_when_winning.png and charts/speed_check.txt")