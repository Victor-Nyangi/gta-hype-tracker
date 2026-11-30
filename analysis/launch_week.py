"""GTA VI launch week: frozen collector data -> charts/*.svg and numbers.json.

    uv run python launch_week.py

Offline: reads only ``data/2026-11-30/*.parquet`` and two files elsewhere in this repo for
event dates (``web/lib/data/constants.ts`` for the timeline, the collector's
``config.py`` for the unlock time, and its curated ``official_figures.json``). Every
figure quoted in launch-week.md comes from numbers.json.

All times are UTC.
"""

from __future__ import annotations

import json
import re
import statistics
from datetime import date, datetime, timedelta
from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("svg")
import itertools

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter

from transforms import (
    find_peak,
    half_life,
    hour_of_day_profile,
    index_to_100,
    loglinear_daily_rate,
    map_twitch_totals,
    pct_change,
    shares,
    spread_labels,
    time_weights,
)

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
DATA = HERE / "data" / "2026-11-30"
CHARTS = HERE / "charts"
NUMBERS = HERE / "numbers.json"

CONSTANTS_TS = REPO / "web" / "lib" / "data" / "constants.ts"
COLLECTOR_CONFIG = REPO / "collector" / "src" / "collector" / "config.py"
OFFICIAL = REPO / "collector" / "src" / "collector" / "curated" / "official_figures.json"

# The analysis window ends at the end of 29 Nov (the export runs to 30 Nov 00:45).
END = datetime(2026, 11, 30)
HOURS_MAX_GAP = timedelta(minutes=15)  # as the collector's hours-watched estimate
LAUNCH_WEEK_DAYS = [date(2026, 11, 19) + timedelta(days=i) for i in range(7)]  # 19..25 Nov
STEAM_DAYS = [date(2026, 11, 20) + timedelta(days=i) for i in range(10)]  # full days 20..29
STEAM_CONTROLS = ["cs2", "cp77", "er", "bg3"]
PRICE_SYMBOLS = ["TTWO", "QQQ", "SONY", "RBLX"]
WIKI_HISTORY_START = date(2022, 1, 1)
WIKI_HISTORY_END = date(2026, 11, 29)

# --- palette (dataviz reference palette, light mode) -----------------------------------
SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
INK_3 = "#8a8983"
GRID = "#e4e3de"
BLUE, ORANGE, AQUA, YELLOW = "#2a78d6", "#eb6834", "#1baf7a", "#eda100"
CONTROL = "#b3b2ab"

plt.rcParams.update(
    {
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans"],
        "font.size": 11,
        "axes.titlesize": 13,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.labelcolor": INK_2,
        "axes.edgecolor": GRID,
        "axes.facecolor": SURFACE,
        "axes.grid": True,
        "axes.axisbelow": True,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "grid.color": GRID,
        "grid.linewidth": 0.8,
        "xtick.color": INK_2,
        "ytick.color": INK_2,
        "text.color": INK,
        "figure.facecolor": SURFACE,
        "savefig.facecolor": SURFACE,
        "svg.fonttype": "none",
        "svg.hashsalt": "gta-launch-week",
        "lines.solid_capstyle": "round",
    }
)


# --- inputs ----------------------------------------------------------------------------


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    for f in sorted(DATA.glob("*.parquet")):
        con.execute(f"CREATE VIEW {f.stem} AS SELECT * FROM read_parquet('{f}')")
    return con


def milestones() -> list[tuple[str, date]]:
    """The site's timeline (web/lib/data/constants.ts MILESTONES), as (label, date)."""
    src = CONSTANTS_TS.read_text()
    block = re.search(r"export const MILESTONES[^=]*=\s*\[(.*?)\];", src, re.S)
    if not block:
        raise RuntimeError(f"MILESTONES not found in {CONSTANTS_TS}")
    out = [
        (label.replace("→", "to"), date.fromisoformat(d))
        for label, d in re.findall(r'label:\s*"([^"]+)",\s*date:\s*"(\d{4}-\d{2}-\d{2})"', block[1])
    ]
    if not out:
        raise RuntimeError("MILESTONES is empty")
    return out


def launch_at() -> datetime:
    """The unlock time from the collector's config (LAUNCH_AT), naive UTC."""
    m = re.search(r"LAUNCH_AT = datetime\(([\d, ]+)", COLLECTOR_CONFIG.read_text())
    if not m:
        raise RuntimeError(f"LAUNCH_AT not found in {COLLECTOR_CONFIG}")
    parts = [int(x) for x in m[1].split(",") if x.strip()]
    return datetime(*parts[:6])


def results_date() -> tuple[str, date]:
    """Take-Two's fiscal Q2 2027 results date, from the curated official figures."""
    figs = json.loads(OFFICIAL.read_text())["figures"]
    f = next(x for x in figs if x["key"] == "fy27_net_bookings_outlook")
    return f["source_title"], date.fromisoformat(f["as_of"])


# --- helpers ---------------------------------------------------------------------------


def r(x: float, nd: int = 1) -> float:
    return round(float(x), nd)


def iso(t: datetime | date) -> str:
    return t.isoformat(timespec="minutes") if isinstance(t, datetime) else t.isoformat()


def millions(x: float, _pos: int | None = None) -> str:
    return f"{x / 1e6:.1f}M" if x else "0"


def thousands(x: float, _pos: int | None = None) -> str:
    return f"{x / 1e3:.0f}k" if x else "0"


def save(fig: plt.Figure, name: str, source: str) -> Path:
    fig.text(0.01, 0.005, source, fontsize=8.5, color=INK_3, ha="left", va="bottom")
    CHARTS.mkdir(exist_ok=True)
    p = CHARTS / name
    fig.savefig(p, format="svg", metadata={"Date": None}, bbox_inches="tight", pad_inches=0.15)
    plt.close(fig)
    return p


# --- a. Twitch launch curve ------------------------------------------------------------


def twitch_curve(con: duckdb.DuckDBPyConnection, launch: datetime) -> dict:
    rows = con.execute(
        "SELECT fetched_at, total_viewers, stream_count, pages, truncated FROM twitch_snapshots"
        " WHERE game_key = 'gta6' AND fetched_at < ? ORDER BY fetched_at",
        [END],
    ).fetchall()
    times = [x[0] for x in rows]
    pts = [(x[0], float(x[1])) for x in rows]
    trunc = [x for x in rows if x[4]]
    full = [x for x in rows if not x[4]]
    peak_t, peak_v = find_peak(pts)
    last_trunc, first_full = trunc[-1], full[0]

    gaps = [(a, b) for a, b in itertools.pairwise(times) if b - a > timedelta(minutes=6)]
    close_pairs = sum(1 for a, b in itertools.pairwise(times) if b - a < timedelta(minutes=2))

    hourly = con.execute(
        "SELECT date_trunc('hour', fetched_at) h, avg(total_viewers) FROM twitch_snapshots"
        " WHERE game_key = 'gta6' AND fetched_at < ? GROUP BY h ORDER BY h",
        [END],
    ).fetchall()
    below_half = next((h for h, v in hourly if v < peak_v / 2), None)

    daily = {
        d: float(v)
        for d, v in con.execute(
            "SELECT fetched_at::DATE d, avg(total_viewers) FROM twitch_snapshots"
            " WHERE game_key = 'gta6' AND fetched_at < ? GROUP BY d ORDER BY d",
            [END],
        ).fetchall()
    }
    full_days = [d for d in daily if d >= date(2026, 11, 22)]  # every snapshot untruncated
    rate = loglinear_daily_rate([daily[d] for d in full_days])
    profile = hour_of_day_profile([(t, v) for t, v in pts if t.date() in set(full_days)])
    hi_h = max(profile, key=profile.get)
    lo_h = min(profile, key=profile.get)

    watched = 0.0
    for (t1, v1), (t2, v2) in itertools.pairwise(pts):
        if t2 - t1 <= HOURS_MAX_GAP:
            watched += (v1 + v2) / 2 * (t2 - t1).total_seconds() / 3600

    gtav = con.execute(
        "SELECT avg(total_viewers), max(total_viewers) FROM twitch_snapshots"
        " WHERE game_key = 'gtav' AND fetched_at < ?",
        [END],
    ).fetchone()
    gta6_mean_all = statistics.fmean(v for _, v in pts)

    # chart
    fig, (ax, ax2) = plt.subplots(
        2, 1, figsize=(5.6, 7.0), gridspec_kw={"height_ratios": [2.2, 1], "hspace": 0.55}
    )
    ax.axvspan(trunc[0][0], last_trunc[0], color="#ecebe6", lw=0, zorder=0)
    ax.text(
        trunc[0][0] + (last_trunc[0] - trunc[0][0]) / 2,
        0.04 * peak_v,
        f"{len(trunc)} capped\nsnapshots\n(lower bound)",
        ha="center",
        va="bottom",
        fontsize=9,
        color=INK_2,
    )
    ax.plot(times, [v for _, v in pts], color=BLUE, lw=1.1)
    ax.plot([peak_t], [peak_v], "o", ms=7, color=BLUE, mec=SURFACE, mew=2, zorder=5)
    ax.annotate(
        f"Peak {peak_v / 1e6:.2f}M\n{peak_t:%d %b %H:%M} UTC",
        (peak_t, peak_v),
        xytext=(28, -6),
        textcoords="offset points",
        fontsize=10,
        va="top",
        color=INK,
    )
    ax.set_ylim(0, peak_v * 1.12)
    ax.yaxis.set_major_formatter(FuncFormatter(millions))
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax.set_title("GTA VI viewers on Twitch, every 5 minutes")
    ax.set_ylabel("Concurrent viewers")

    hours = list(profile)
    ax2.bar(
        hours,
        [profile[h] for h in hours],
        width=0.8,
        color=[BLUE if h == hi_h else "#9ec5f4" for h in hours],
    )
    ax2.axhline(1.0, color=INK_2, lw=0.8, ls=(0, (3, 3)))
    ax2.set_xticks(range(0, 24, 3), [f"{h:02d}" for h in range(0, 24, 3)])
    ax2.set_xlabel("Hour of day (UTC)")
    ax2.set_ylabel("vs day's mean")
    ax2.set_title(f"Daily rhythm, {full_days[0]:%d}\u2013{full_days[-1]:%d %b}", fontsize=12)
    ax2.yaxis.set_major_formatter(FuncFormatter(lambda x, _p: f"{x:.1f}x"))
    ax2.grid(axis="x", visible=False)
    save(
        fig,
        "a-twitch-launch-curve.svg",
        "Source: Twitch Helix /streams, GTA VI category, gta-hype-tracker collector."
        " Shaded: polls capped at 100 pages.",
    )

    return {
        "first_sample": iso(times[0]),
        "last_sample": iso(times[-1]),
        "first_sample_hours_after_unlock": r((times[0] - launch).total_seconds() / 3600),
        "snapshots": len(rows),
        "truncated_snapshots": len(trunc),
        "truncated_from": iso(trunc[0][0]),
        "truncated_to": iso(last_trunc[0]),
        "truncated_pages": sorted({x[3] for x in trunc}),
        "cap_lifted_check": {
            "last_capped": {
                "at": iso(last_trunc[0]),
                "viewers": last_trunc[1],
                "streams": last_trunc[2],
            },
            "first_full": {
                "at": iso(first_full[0]),
                "viewers": first_full[1],
                "streams": first_full[2],
                "pages": first_full[3],
            },
            "capped_share_of_full_pct": r(100 * last_trunc[1] / first_full[1]),
        },
        "gaps_over_6_min": [{"from": iso(a), "to": iso(b)} for a, b in gaps],
        "extra_polls_under_2_min_apart": close_pairs,
        "peak_viewers": int(peak_v),
        "peak_at": iso(peak_t),
        "peak_hours_after_unlock": r((peak_t - launch).total_seconds() / 3600),
        "peak_was_truncated": peak_t <= last_trunc[0],
        "first_hour_mean_below_half_peak": iso(below_half) if below_half else None,
        "daily_mean_viewers": {iso(d): round(v) for d, v in daily.items()},
        "daily_mean_29_vs_20_pct": r(
            pct_change(daily[date(2026, 11, 20)], daily[date(2026, 11, 29)])
        ),
        "decay_fit_days": [iso(full_days[0]), iso(full_days[-1])],
        "decay_rate_per_day_pct": r(100 * rate),
        "decay_half_life_days": r(half_life(rate)),
        "rhythm_peak_hour_utc": hi_h,
        "rhythm_peak_vs_mean": r(profile[hi_h], 2),
        "rhythm_trough_hour_utc": lo_h,
        "rhythm_trough_vs_mean": r(profile[lo_h], 2),
        "rhythm_peak_to_trough": r(profile[hi_h] / profile[lo_h], 2),
        "hours_watched_lower_bound": round(watched),
        "mean_viewers_all_samples": round(gta6_mean_all),
        "gtav_twitch_mean_viewers": round(gtav[0]),
        "gtav_twitch_peak_viewers": int(gtav[1]),
    }


# --- b. language: Twitch vs Wikipedia ---------------------------------------------------


def languages(con: duckdb.DuckDBPyConnection) -> dict:
    start, end = (
        datetime.combine(LAUNCH_WEEK_DAYS[0], datetime.min.time()),
        datetime.combine(LAUNCH_WEEK_DAYS[-1] + timedelta(days=1), datetime.min.time()),
    )
    snaps = con.execute(
        "SELECT fetched_at, truncated FROM twitch_snapshots WHERE game_key = 'gta6'"
        " ORDER BY fetched_at"
    ).fetchall()
    weights = dict(
        zip([s[0] for s in snaps], time_weights([s[0] for s in snaps], HOURS_MAX_GAP), strict=True)
    )
    trunc = {s[0]: s[1] for s in snaps}
    lang_rows = con.execute(
        "SELECT fetched_at, language, viewers FROM twitch_by_language"
        " WHERE game_key = 'gta6' AND fetched_at >= ? AND fetched_at < ?",
        [start, end],
    ).fetchall()

    def twitch_hours(only_full: bool) -> dict[str, float]:
        acc: dict[str, float] = {}
        for t, lang, v in lang_rows:
            if only_full and trunc[t]:
                continue
            acc[lang] = acc.get(lang, 0.0) + v * weights[t]
        return acc

    wiki = {
        lang: float(v)
        for lang, v in con.execute(
            "SELECT lang, sum(views) FROM wiki_daily WHERE day BETWEEN ? AND ? GROUP BY lang",
            [LAUNCH_WEEK_DAYS[0], LAUNCH_WEEK_DAYS[-1]],
        ).fetchall()
    }
    editions = sorted(wiki)
    tw_all = twitch_hours(False)
    tw_mapped, unmatched = map_twitch_totals(tw_all, editions)
    tw_total = sum(tw_all.values())
    tw_share = {k: v / tw_total for k, v in tw_mapped.items()}
    wk_share = shares(wiki)

    tw_full_mapped, unmatched_full = map_twitch_totals(twitch_hours(True), editions)
    full_total = sum(tw_full_mapped.values()) + unmatched_full
    tw_full_share = {k: v / full_total for k, v in tw_full_mapped.items()}
    sensitivity = max(abs(tw_full_share[k] - tw_share[k]) for k in editions)

    unmatched_codes = sorted(c for c in tw_all if c not in editions and c != "zh-hk")
    no_twitch_tag = sorted(e for e in editions if tw_mapped[e] == 0)

    top = sorted(editions, key=lambda k: -max(tw_share[k], wk_share[k]))[:12]
    names = {
        "en": "English", "es": "Spanish", "ru": "Russian", "de": "German", "fr": "French",
        "pt": "Portuguese", "zh": "Chinese", "it": "Italian", "pl": "Polish", "uk": "Ukrainian",
        "ja": "Japanese", "fa": "Persian", "ar": "Arabic", "tr": "Turkish", "nl": "Dutch",
        "cs": "Czech", "hu": "Hungarian",
    }  # fmt: skip

    fig, ax = plt.subplots(figsize=(5.6, 7.2))
    y = list(range(len(top)))[::-1]
    h = 0.38
    ax.barh(
        [i + h / 2 + 0.02 for i in y],
        [100 * tw_share[k] for k in top],
        height=h,
        color=BLUE,
        label="Twitch viewer-hours",
    )
    ax.barh(
        [i - h / 2 - 0.02 for i in y],
        [100 * wk_share[k] for k in top],
        height=h,
        color=ORANGE,
        label="Wikipedia page views",
    )
    for i, k in zip(y, top, strict=True):
        tw_label = f"{100 * tw_share[k]:.1f}%" if k not in no_twitch_tag else "no Twitch tag"
        ax.text(
            100 * tw_share[k] + 0.6,
            i + h / 2 + 0.02,
            tw_label,
            va="center",
            fontsize=9,
            color=INK_2,
        )
        ax.text(
            100 * wk_share[k] + 0.6,
            i - h / 2 - 0.02,
            f"{100 * wk_share[k]:.1f}%",
            va="center",
            fontsize=9,
            color=INK_2,
        )
    ax.set_yticks(y, [f"{names.get(k, k)} ({k})" for k in top])
    ax.set_xlim(0, 100 * max(max(tw_share.values()), max(wk_share.values())) * 1.15)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x, _p: f"{x:.0f}%"))
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right", frameon=False)
    ax.set_title("Share of launch-week attention by language", pad=20)
    ax.text(
        0,
        1.01,
        f"{LAUNCH_WEEK_DAYS[0]:%d}\u2013{LAUNCH_WEEK_DAYS[-1]:%d %b} UTC; top 12 of "
        f"{len(editions)} editions",
        transform=ax.transAxes,
        fontsize=9.5,
        color=INK_2,
    )
    save(
        fig,
        "b-language-twitch-vs-wikipedia.svg",
        "Twitch broadcaster language mapped to Wikipedia edition (zh-hk -> zh).\n"
        "Language is not country. Sources: Twitch Helix, Wikimedia Pageviews.",
    )

    return {
        "window_days": [iso(LAUNCH_WEEK_DAYS[0]), iso(LAUNCH_WEEK_DAYS[-1])],
        "twitch_window_starts": iso(min(t for t, _, _ in lang_rows)),
        "editions": len(editions),
        "twitch_share_pct": {k: r(100 * tw_share[k], 2) for k in top},
        "wikipedia_share_pct": {k: r(100 * wk_share[k], 2) for k in top},
        "twitch_unmatched_share_pct": r(100 * unmatched / tw_total, 2),
        "twitch_unmatched_codes": unmatched_codes,
        "editions_without_twitch_tag": no_twitch_tag,
        "twitch_codes_seen": len(tw_all),
        "twitch_share_untruncated_only_max_diff_pp": r(100 * sensitivity, 2),
        "top12": top,
        "twitch_viewer_hours_launch_week": round(tw_total),
        "wikipedia_views_launch_week": round(sum(wiki.values())),
    }


# --- c. Steam --------------------------------------------------------------------------


def steam(con: duckdb.DuckDBPyConnection, launch: datetime) -> dict:
    zeros = con.execute("SELECT count(*) FROM steam_players WHERE player_count = 0").fetchone()[0]
    first = con.execute("SELECT min(fetched_at) FROM steam_players").fetchone()[0]
    rows = con.execute(
        """
        WITH s AS (SELECT * FROM steam_players WHERE player_count > 0 AND fetched_at < ?),
        g AS (
          SELECT fetched_at, game_key, player_count FROM s
          UNION ALL
          SELECT fetched_at, 'gtav_combined', sum(player_count) FROM s
          WHERE game_key IN ('gtav', 'gtav_enhanced') GROUP BY fetched_at
          HAVING count(*) = 2)
        SELECT game_key, fetched_at::DATE d, max(player_count), avg(player_count)
        FROM g GROUP BY ALL ORDER BY 1, 2
        """,
        [END],
    ).fetchall()
    peaks: dict[str, dict[date, float]] = {}
    means: dict[str, dict[date, float]] = {}
    for k, d, mx, avg in rows:
        if d in STEAM_DAYS:
            peaks.setdefault(k, {})[d] = float(mx)
            means.setdefault(k, {})[d] = float(avg)
    keys = ["gtav_combined", "gtav", "gtav_enhanced", "rdr2", *STEAM_CONTROLS]
    base = STEAM_DAYS[0]
    idx = {k: index_to_100(sorted(peaks[k].items()), base) for k in keys}

    def xs(k: str) -> list[datetime]:
        return [datetime.combine(d, datetime.min.time()) + timedelta(hours=12) for d, _ in idx[k]]

    def wow(k: str) -> float:
        # same weekday one week later: Fri 20 -> 27, Sat 21 -> 28, Sun 22 -> 29
        pairs = [(STEAM_DAYS[i], STEAM_DAYS[i + 7]) for i in range(3)]
        return statistics.fmean(pct_change(peaks[k][a], peaks[k][b]) for a, b in pairs)

    wows = {k: r(wow(k)) for k in keys}
    ctrl_median = statistics.median(wows[k] for k in STEAM_CONTROLS)
    enh_share = statistics.fmean(
        peaks["gtav_enhanced"][d] / (peaks["gtav_enhanced"][d] + peaks["gtav"][d])
        for d in STEAM_DAYS
    )

    labels = {
        "gtav_combined": "GTA V (both apps)", "rdr2": "Red Dead 2", "cs2": "CS2",
        "cp77": "Cyberpunk 2077", "er": "Elden Ring", "bg3": "Baldur's Gate 3",
    }  # fmt: skip
    fig, ax = plt.subplots(figsize=(5.6, 5.6))
    for k in STEAM_CONTROLS:
        ax.plot(xs(k), [v for _, v in idx[k]], color=CONTROL, lw=1.2)
    ax.plot(xs("rdr2"), [v for _, v in idx["rdr2"]], color=ORANGE, lw=2)
    ax.plot(xs("gtav_combined"), [v for _, v in idx["gtav_combined"]], color=BLUE, lw=2.4)
    ends = sorted((idx[k][-1][1], k) for k in ["gtav_combined", "rdr2", *STEAM_CONTROLS])
    for (_v, k), yv in zip(ends, spread_labels([v for v, _ in ends], 7), strict=True):
        ax.text(
            xs(k)[-1] + timedelta(hours=8),
            yv,
            labels[k],
            va="center",
            fontsize=9.5,
            color=INK if k in ("gtav_combined", "rdr2") else INK_2,
        )
    for d in STEAM_DAYS:
        if d.weekday() >= 5:
            ax.axvspan(d, d + timedelta(days=1), color="#f1f0ec", lw=0, zorder=0)
    ax.axhline(100, color=INK_2, lw=0.8, ls=(0, (3, 3)))
    ax.set_xlim(STEAM_DAYS[0], STEAM_DAYS[-1] + timedelta(days=3.4))
    ax.set_xticks(
        [datetime.combine(d, datetime.min.time()) + timedelta(hours=12) for d in STEAM_DAYS[::2]],
        [f"{d:%a %d}" for d in STEAM_DAYS[::2]],
    )
    ax.set_ylabel(f"Daily peak, {base:%d %b} = 100")
    ax.set_title("Steam daily peak players after the launch", pad=20)
    ax.text(
        0,
        1.01,
        "GTA VI is console-only: this is attention, not lost players. Shaded: weekends.",
        transform=ax.transAxes,
        fontsize=9,
        color=INK_2,
    )
    save(
        fig,
        "c-steam-around-launch.svg",
        "Source: Steam GetNumberOfCurrentPlayers, every 5 minutes; zero readings dropped.\n"
        "Tracking began 19 Nov 18:47 UTC, after the unlock: no pre-launch baseline.",
    )

    return {
        "first_reading": iso(first),
        "first_reading_hours_after_unlock": r((first - launch).total_seconds() / 3600),
        "zero_readings_dropped": zeros,
        "days": [iso(STEAM_DAYS[0]), iso(STEAM_DAYS[-1])],
        "daily_peak": {k: {iso(d): int(v) for d, v in sorted(peaks[k].items())} for k in keys},
        "index_29_nov": {k: r(idx[k][-1][1]) for k in keys},
        "same_weekday_wow_pct": wows,
        "controls": STEAM_CONTROLS,
        "controls_wow_median_pct": r(ctrl_median),
        "gtav_combined_minus_controls_pp": r(wows["gtav_combined"] - ctrl_median),
        "rdr2_minus_controls_pp": r(wows["rdr2"] - ctrl_median),
        "gtav_enhanced_share_of_daily_peaks_pct": r(100 * enh_share),
        "gtav_combined_peak_max": int(max(peaks["gtav_combined"].values())),
    }


# --- d. Wikipedia across the saga --------------------------------------------------------


def wiki_saga(con: duckdb.DuckDBPyConnection, events: list[tuple[str, date]]) -> dict:
    totals = con.execute(
        "SELECT lang, sum(views) v FROM wiki_history GROUP BY lang ORDER BY v DESC"
    ).fetchall()
    top4 = [lang for lang, _ in totals if lang != "en"][:4]
    langs = ["en", *top4]
    series: dict[str, dict[date, int]] = {lang: {} for lang in langs}
    for lang, d, v in con.execute(
        "SELECT lang, day, views FROM wiki_history WHERE lang IN (SELECT unnest(?))"
        " ORDER BY lang, day",
        [langs],
    ).fetchall():
        series[lang][d] = int(v)
    firsts = {lang: iso(min(series[lang])) for lang in langs}
    check = con.execute(
        "SELECT count(*), max(abs(h.views - w.views)) FROM wiki_history h"
        " JOIN wiki_daily w USING (project, day)"
    ).fetchone()

    in_range = [(lab, d) for lab, d in events if WIKI_HISTORY_START <= d <= WIKI_HISTORY_END]

    def around(lang: str, d: date) -> dict:
        s = series[lang]
        window = {x: s.get(x, 0) for x in (d + timedelta(days=i) for i in range(-1, 3))}
        best = max(window, key=window.get)
        before = [s.get(d - timedelta(days=i), 0) for i in range(8, 36)]
        base = statistics.median(before)
        return {
            "on_day": s.get(d, 0),
            "max_day_minus1_plus2": window[best],
            "max_day": iso(best),
            "median_28d_before": round(base),
            # a near-empty baseline (the title barely existed yet) makes a ratio meaningless
            "max_vs_median_x": r(window[best] / base) if base >= 100 else None,
        }

    ev = {lab: {"date": iso(d), **{lang: around(lang, d) for lang in langs}} for lab, d in in_range}
    en = series["en"]
    en_max_day = max(en, key=en.get)
    t1 = dict(in_range)["Trailer 1"]
    pre_t1 = [
        en.get(WIKI_HISTORY_START + timedelta(days=i), 0)
        for i in range((t1 - timedelta(days=2) - WIKI_HISTORY_START).days)
    ]
    near_event = {d + timedelta(days=i) for _, d in in_range for i in range(-7, 15)}
    pre_launch_run = {dict(in_range)["Launch"] - timedelta(days=i) for i in range(1, 15)}
    others = sorted(
        (d for d in en if d not in near_event and d < min(pre_launch_run)),
        key=lambda d: -en[d],
    )
    other_spikes = []
    for d in others:  # the three biggest pre-launch days off the timeline, a week apart
        if all(abs((d - o).days) > 7 for o in other_spikes):
            other_spikes.append(d)
        if len(other_spikes) == 3:
            break

    fig, axes = plt.subplots(
        len(langs), 1, figsize=(5.6, 8.6), sharex=True, gridspec_kw={"hspace": 0.35}
    )
    names = {
        "en": "English",
        "ru": "Russian",
        "de": "German",
        "fr": "French",
        "es": "Spanish",
        "it": "Italian",
        "pt": "Portuguese",
        "zh": "Chinese",
        "ja": "Japanese",
    }
    for ax, lang in zip(axes, langs, strict=True):
        s = series[lang]
        days = sorted(s)
        ax.plot(days, [s[d] for d in days], color=BLUE, lw=0.9)
        ymax = max(s.values())
        ax.set_ylim(0, ymax * 1.15)
        ax.yaxis.set_major_formatter(FuncFormatter(thousands))
        ax.set_yticks([0, ymax / 2, ymax])
        ax.text(
            0.01,
            0.92,
            f"{names.get(lang, lang)} ({lang})",
            transform=ax.transAxes,
            fontsize=10.5,
            fontweight="bold",
            va="top",
        )
        for lab, d in in_range:
            launch = lab == "Launch"
            ax.axvline(
                d,
                color=ORANGE if launch else INK_3,
                lw=0.9 if launch else 0.7,
                ls="-" if launch else (0, (2, 2)),
                zorder=0,
            )
        ax.grid(axis="x", visible=False)
    top = axes[0]
    short = {
        "VI confirmed": "Confirmed",
        "Trailer 1": "T1",
        "Delay to May 26": "Delay",
        "Trailer 2": "T2",
        "Delay to Nov 19": "Delay",
        "Launch": "Launch",
    }
    merged: list[tuple[str, date]] = []
    for lab, d in in_range:  # events days apart share one label
        if merged and (d - merged[-1][1]).days <= 10:
            merged[-1] = (f"{merged[-1][0]} + {short.get(lab, lab)}", merged[-1][1])
        else:
            merged.append((short.get(lab, lab), d))
    for i, (lab, d) in enumerate(merged):  # two staggered rows so labels never collide
        top.text(
            d,
            1.04 + 0.13 * (i % 2),
            lab,
            transform=top.get_xaxis_transform(),
            ha="center",
            va="bottom",
            fontsize=8.5,
            color=INK_2,
        )
    top.set_title("Wikipedia daily views of the GTA VI article", pad=34)
    axes[-1].xaxis.set_major_locator(mdates.YearLocator())
    axes[-1].xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    axes[-1].set_xlim(WIKI_HISTORY_START, WIKI_HISTORY_END + timedelta(days=20))
    save(
        fig,
        "d-wikipedia-saga.svg",
        "Each panel has its own scale. Event dates: the site's timeline (web/lib/data).\n"
        "Source: Wikimedia Pageviews per-article, all-access, user agents, current titles.",
    )

    return {
        "range": [iso(WIKI_HISTORY_START), iso(WIKI_HISTORY_END)],
        "languages": langs,
        "first_day_with_views": firsts,
        "total_views": {lang: int(v) for lang, v in totals},
        "total_views_all_editions": int(sum(v for _, v in totals)),
        "en_max_day": iso(en_max_day),
        "en_max_views": en[en_max_day],
        "en_launch_vs_trailer1_day_x": r(en[dict(in_range)["Launch"]] / en[t1], 2),
        "en_days_before_launch": {
            iso(d): en[d] for d in sorted(pre_launch_run) if d >= date(2026, 11, 15)
        },
        "en_median_daily_before_trailer1": round(statistics.median(pre_t1)),
        "en_launch_week_views": sum(en[d] for d in LAUNCH_WEEK_DAYS),
        "en_spikes_not_on_timeline": [{"day": iso(d), "views": en[d]} for d in other_spikes],
        "events": ev,
        "events_source": "web/lib/data/constants.ts MILESTONES",
        "check_vs_collector": {"days_compared": check[0], "max_abs_diff": int(check[1])},
    }


# --- e. Take-Two vs QQQ ----------------------------------------------------------------


def prices(con: duckdb.DuckDBPyConnection, launch_day: date, results: tuple[str, date]) -> dict:
    closes: dict[str, list[tuple[date, float]]] = {}
    for sym, d, c in con.execute(
        "SELECT symbol, day, close FROM daily_prices WHERE symbol IN (SELECT unnest(?))"
        " ORDER BY symbol, day",
        [PRICE_SYMBOLS],
    ).fetchall():
        closes.setdefault(sym, []).append((d, float(c)))
    common = sorted(set.intersection(*(set(d for d, _ in closes[s]) for s in PRICE_SYMBOLS)))
    base, last = common[0], common[-1]
    eve = max(d for d in common if d < launch_day)
    idx = {
        s: index_to_100([(d, c) for d, c in closes[s] if d >= base], base) for s in PRICE_SYMBOLS
    }
    c = {s: dict(closes[s]) for s in PRICE_SYMBOLS}

    def chg(s: str, a: date, b: date) -> float:
        return r(pct_change(c[s][a], c[s][b]), 2)

    launch_day_chg = {s: chg(s, eve, launch_day) for s in PRICE_SYMBOLS}
    since = {s: chg(s, eve, last) for s in PRICE_SYMBOLS}
    window = {s: chg(s, base, last) for s in PRICE_SYMBOLS}
    big_moves = []
    for s in PRICE_SYMBOLS:
        ds = [d for d, _ in closes[s]]
        for a, b in itertools.pairwise(ds):
            p = pct_change(c[s][a], c[s][b])
            if s == "QQQ" and abs(p) >= 4:
                big_moves.append({"symbol": s, "day": iso(b), "pct": r(p, 2)})
    excluded = [
        s
        for (s,) in con.execute("SELECT DISTINCT symbol FROM daily_prices").fetchall()
        if s not in PRICE_SYMBOLS
    ]

    fig, ax = plt.subplots(figsize=(5.6, 5.4))
    style = {"TTWO": (BLUE, 2.4), "QQQ": (ORANGE, 2.0), "SONY": (AQUA, 1.2), "RBLX": (YELLOW, 1.2)}
    label = {"TTWO": "Take-Two", "QQQ": "QQQ (Nasdaq-100)", "SONY": "Sony", "RBLX": "Roblox"}
    for s in ["RBLX", "SONY", "QQQ", "TTWO"]:
        col, lw = style[s]
        ax.plot([d for d, _ in idx[s]], [v for _, v in idx[s]], color=col, lw=lw)
    ends = sorted((idx[s][-1][1], s) for s in PRICE_SYMBOLS)
    for (v, s), yv in zip(ends, spread_labels([v for v, _ in ends], 5), strict=True):
        ax.text(
            last + timedelta(days=2),
            yv,
            f"{label[s]} {v:.0f}",
            va="center",
            fontsize=9.5,
            color=INK if s in ("TTWO", "QQQ") else INK_2,
        )
    for d, lab, col in [(results[1], "Q2 results", INK_3), (launch_day, "Launch", ORANGE)]:
        ax.axvline(d, color=col, lw=0.9, ls=(0, (2, 2)) if col == INK_3 else "-", zorder=0)
        ax.text(
            d,
            1.01,
            lab,
            transform=ax.get_xaxis_transform(),
            ha="right" if lab == "Q2 results" else "left",
            fontsize=9,
            color=INK_2,
        )
    ax.axhline(100, color=INK_2, lw=0.8, ls=(0, (3, 3)))
    ax.set_xlim(base, last + timedelta(days=34))
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b"))
    ax.set_ylabel(f"Close, {base:%d %b %Y} = 100")
    ax.set_title("Take-Two against the market", pad=18)
    save(
        fig,
        "e-take-two-vs-qqq.svg",
        "Unadjusted daily closes, Alpha Vantage TIME_SERIES_DAILY. Not investment advice.",
    )

    return {
        "symbols": PRICE_SYMBOLS,
        "excluded_symbols": excluded,
        "base_day": iso(base),
        "last_day": iso(last),
        "trading_days": len(common),
        "launch_eve": iso(eve),
        "launch_day": iso(launch_day),
        "closes": {
            s: {
                k: c[s][d]
                for k, d in (("eve", eve), ("launch", launch_day), ("last", last), ("base", base))
            }
            for s in PRICE_SYMBOLS
        },
        "launch_day_change_pct": launch_day_chg,
        "since_launch_change_pct": since,
        "window_change_pct": window,
        "ttwo_minus_qqq_launch_day_pp": r(launch_day_chg["TTWO"] - launch_day_chg["QQQ"], 2),
        "ttwo_minus_qqq_since_launch_pp": r(since["TTWO"] - since["QQQ"], 2),
        "ttwo_minus_qqq_window_pp": r(window["TTWO"] - window["QQQ"], 2),
        "results_marker": {"title": results[0], "date": iso(results[1])},
        "qqq_daily_moves_4pct_or_more": big_moves,
    }


def main() -> None:
    con = connect()
    launch = launch_at()
    events = milestones()
    out = {
        "generated_from": str(DATA.relative_to(HERE)),
        "launch_at_utc": iso(launch),
        "events": {lab: iso(d) for lab, d in events},
        "a_twitch": twitch_curve(con, launch),
        "b_languages": languages(con),
        "c_steam": steam(con, launch),
        "d_wikipedia": wiki_saga(con, events),
        "e_prices": prices(con, launch.date(), results_date()),
    }
    NUMBERS.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(f"wrote {NUMBERS.relative_to(HERE)} and {len(list(CHARTS.glob('*.svg')))} charts")


if __name__ == "__main__":
    main()
