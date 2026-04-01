"""
Chart generation via matplotlib.
All weekly chart functions return (BytesIO, insight_str).
The daily stats chart returns BytesIO only.
"""
from __future__ import annotations

import datetime
import io

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import numpy as np

# ---------------------------------------------------------------------------
# Shared style constants
# ---------------------------------------------------------------------------
BG       = "#0a0a0a"
ACCENT   = "#6366f1"   # indigo/purple
GRID     = "#1e1e1e"
TEXT     = "#e0e0e0"
SUBTEXT  = "#888888"
GREEN    = "#4ade80"
RED      = "#f87171"
GOAL_CLR = "#6366f1"

plt.rcParams.update({
    "font.family":       "DejaVu Sans",
    "text.color":        TEXT,
    "axes.labelcolor":   SUBTEXT,
    "xtick.color":       SUBTEXT,
    "ytick.color":       SUBTEXT,
    "figure.facecolor":  BG,
    "axes.facecolor":    BG,
    "axes.titlesize":    14,
    "axes.labelsize":    11,
    "xtick.labelsize":   10,
    "ytick.labelsize":   10,
    "axes.titleweight":  "bold",
    "axes.titlepad":     14,
})


def _clean_axes(ax) -> None:
    """Remove all spines; apply dark subtle grid."""
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.grid(color=GRID, linewidth=0.8, zorder=0)
    ax.set_axisbelow(True)


def _save(fig) -> io.BytesIO:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=130, facecolor=BG, bbox_inches="tight")
    buf.seek(0)
    plt.close(fig)
    return buf


# ---------------------------------------------------------------------------
# Weekly calorie bar chart
# ---------------------------------------------------------------------------

def generate_calorie_chart(
    data: list[dict],
    calorie_goal: int | None = None,
) -> tuple[io.BytesIO, str]:
    """
    7-day calorie bar chart with optional goal line.

    data: list of {'date': 'YYYY-MM-DD', 'calories': int}, oldest first.
    Returns (BytesIO, insight_str).
    """
    dates    = [datetime.datetime.strptime(d["date"], "%Y-%m-%d") for d in data]
    calories = [d["calories"] for d in data]

    fig, ax = plt.subplots(figsize=(8, 4))

    bar_colors = []
    for cal in calories:
        if calorie_goal and cal > 0:
            bar_colors.append(GREEN if cal <= calorie_goal else RED)
        else:
            bar_colors.append(ACCENT)

    bars = ax.bar(dates, calories, color=bar_colors, width=0.55, zorder=2, alpha=0.9)

    # Value labels above bars
    for bar, cal in zip(bars, calories):
        if cal > 0:
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + max(calories) * 0.02,
                str(cal),
                ha="center", va="bottom",
                fontsize=8.5, color=TEXT,
            )

    # Goal line
    if calorie_goal:
        ax.axhline(calorie_goal, color=GOAL_CLR, linewidth=1.4,
                   linestyle="--", zorder=3, alpha=0.8, label=f"Goal: {calorie_goal}")
        ax.legend(facecolor=BG, edgecolor=GRID, labelcolor=TEXT, fontsize=9)

    ax.set_title("Calories — Last 7 Days", color=TEXT)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%a\n%m/%d"))
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, _: f"{int(x):,}"))
    ax.set_ylim(0, max(max(calories, default=0) * 1.2, (calorie_goal or 0) * 1.15, 100))
    _clean_axes(ax)
    ax.grid(axis="x", visible=False)

    # Insight
    if calorie_goal:
        days_hit = sum(1 for c in calories if c >= calorie_goal)
        insight = f"You hit your calorie goal {days_hit} out of 7 days this week"
    else:
        total = sum(calories)
        insight = f"Total this week: {total:,} cal"

    return _save(fig), insight


# ---------------------------------------------------------------------------
# Weekly protein bar chart
# ---------------------------------------------------------------------------

def generate_protein_chart(
    data: list[dict],
    protein_goal: int | None = None,
) -> tuple[io.BytesIO, str]:
    """
    7-day protein bar chart.

    data: list of {'date': 'YYYY-MM-DD', 'protein': float}, oldest first.
    Returns (BytesIO, insight_str).
    """
    dates   = [datetime.datetime.strptime(d["date"], "%Y-%m-%d") for d in data]
    protein = [d["protein"] for d in data]

    fig, ax = plt.subplots(figsize=(8, 4))

    bar_colors = []
    for p in protein:
        if protein_goal and p > 0:
            bar_colors.append(GREEN if p >= protein_goal else ACCENT)
        else:
            bar_colors.append(ACCENT)

    bars = ax.bar(dates, protein, color=bar_colors, width=0.55, zorder=2, alpha=0.9)

    for bar, p in zip(bars, protein):
        if p > 0:
            ax.text(
                bar.get_x() + bar.get_width() / 2,
                bar.get_height() + max(protein) * 0.02,
                f"{p:.0f}g",
                ha="center", va="bottom",
                fontsize=8.5, color=TEXT,
            )

    if protein_goal:
        ax.axhline(protein_goal, color=GOAL_CLR, linewidth=1.4,
                   linestyle="--", zorder=3, alpha=0.8, label=f"Goal: {protein_goal}g")
        ax.legend(facecolor=BG, edgecolor=GRID, labelcolor=TEXT, fontsize=9)

    ax.set_title("Protein — Last 7 Days", color=TEXT)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%a\n%m/%d"))
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, _: f"{int(x)}g"))
    ax.set_ylim(0, max(max(protein, default=0) * 1.2, (protein_goal or 0) * 1.15, 10))
    _clean_axes(ax)
    ax.grid(axis="x", visible=False)

    if protein_goal:
        days_hit = sum(1 for p in protein if p >= protein_goal)
        insight = f"You hit your protein goal {days_hit} out of 7 days this week"
    else:
        insight = f"Avg protein this week: {sum(protein)/7:.0f}g/day"

    return _save(fig), insight


# ---------------------------------------------------------------------------
# Weight trend line chart with numpy polyfit trendline
# ---------------------------------------------------------------------------

def generate_weight_chart(data: list[dict]) -> tuple[io.BytesIO, str]:
    """
    Weight trend chart with smooth polyfit trendline.

    data: list of {'date': 'YYYY-MM-DD', 'weight_kg': float}, oldest first.
    Returns (BytesIO, insight_str).
    """
    dates   = [datetime.datetime.strptime(d["date"], "%Y-%m-%d") for d in data]
    weights = [d["weight_kg"] for d in data]

    fig, ax = plt.subplots(figsize=(8, 4))

    # Actual data points
    ax.plot(dates, weights, color=ACCENT, marker="o", linewidth=2,
            markersize=5, zorder=3, alpha=0.9, label="Weight")
    ax.fill_between(dates, weights, alpha=0.06, color=ACCENT)

    # Trendline via numpy polyfit
    x_num = np.arange(len(dates))
    z = np.polyfit(x_num, weights, 1)
    p = np.poly1d(z)
    ax.plot(dates, p(x_num), color=GOAL_CLR, linewidth=1.5,
            linestyle="--", zorder=2, alpha=0.7, label="Trend")

    ax.set_title("Weight Trend — Last 30 Days", color=TEXT)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%m/%d"))
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, _: f"{x:.1f}"))
    ax.set_ylabel("lbs")
    ax.legend(facecolor=BG, edgecolor=GRID, labelcolor=TEXT, fontsize=9)

    if len(weights) > 1:
        pad = max(1.0, (max(weights) - min(weights)) * 0.3)
        ax.set_ylim(min(weights) - pad, max(weights) + pad)

    _clean_axes(ax)

    # Insight from trendline slope
    slope_per_week = z[0] * 7
    if slope_per_week < -0.1:
        insight = f"Your weight is trending down {abs(slope_per_week):.1f} lbs/week"
    elif slope_per_week > 0.1:
        insight = f"Your weight is trending up {slope_per_week:.1f} lbs/week"
    else:
        insight = "Your weight is holding steady this month"

    return _save(fig), insight


# ---------------------------------------------------------------------------
# Daily stats chart (today's calories + protein vs goals)
# ---------------------------------------------------------------------------

def generate_daily_stats_chart(macros: dict, goals: dict) -> io.BytesIO:
    """
    Horizontal stacked bar chart: today's calories and protein vs goals.

    macros: {'calories': int, 'protein': int}
    goals:  {'calories': int, 'protein': int}
    """
    labels    = ["Calories", "Protein (g)"]
    consumed  = [macros["calories"], macros["protein"]]
    targets   = [goals["calories"],  goals["protein"]]
    remaining = [max(0, t - c) for t, c in zip(targets, consumed)]
    over      = [max(0, c - t) for t, c in zip(targets, consumed)]

    fig, ax = plt.subplots(figsize=(8, 3))
    y = list(range(len(labels)))

    ax.barh(y, consumed,  color=[GREEN, ACCENT],  height=0.45, zorder=2)
    ax.barh(y, remaining, left=consumed,           color=GRID,  height=0.45, zorder=2)
    if any(o > 0 for o in over):
        ax.barh(y, over, left=targets, color=RED, height=0.45, zorder=2)

    for i, (c, t, r) in enumerate(zip(consumed, targets, remaining)):
        unit  = "" if i == 0 else "g"
        label = f"{c}{unit} / {t}{unit}"
        ax.text(max(t, c) / 2, i, label, va="center", ha="center",
                fontsize=10, fontweight="bold", color=TEXT)
        if r > 0:
            ax.text(t + r / 2, i, f"{r}{unit} left", va="center", ha="center",
                    fontsize=8, color=SUBTEXT)
        elif c > t:
            ax.text(c + 5, i, f"{c - t}{unit} over", va="center", ha="left",
                    fontsize=8, color=RED)

    ax.set_yticks(y)
    ax.set_yticklabels(labels, fontsize=11, color=TEXT)
    max_x = max(max(c + o + 20 for c, o in zip(consumed, over)),
                max(targets) * 1.1, 10)
    ax.set_xlim(0, max_x)
    ax.set_title("Today's Progress", color=TEXT)
    ax.xaxis.set_visible(False)
    _clean_axes(ax)
    ax.grid(visible=False)

    return _save(fig)
