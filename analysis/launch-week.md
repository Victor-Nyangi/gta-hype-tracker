# GTA VI launch week, in the data

*Draft findings for a Reference Notes article. Every figure below comes from
`numbers.json`, which `launch_week.py` writes from the frozen data in `data/2026-11-30/`.
All times are UTC. GTA VI unlocked at 05:00 on 19 November 2026 (the collector's
`LAUNCH_AT`).*

## Headline findings

1. **Twitch: 2,392,628 concurrent viewers was the highest reading**, at 21:25 on 19 Nov,
   16.4 hours after the unlock. It is a floor, not the peak: tracking began 14.7 hours
   after the unlock, and every poll until 21 Nov 06:00 stopped at 100 pages (see Limits).
2. **Attention halved about every four days.** Daily mean Twitch viewers fell from
   1,111,175 on 20 Nov to 256,227 on 29 Nov (-76.9%). Over the fully counted days
   (22 to 29 Nov) the fitted decline is 16.3% a day, a half-life of 3.9 days.
3. **Twitch is less English than Wikipedia.** In launch week, English streams had 41.9% of
   GTA VI viewer-hours, while the English article had 67.0% of the views across 30
   editions. Spanish (11.3% vs 2.8%) and Portuguese (6.4% vs 1.0%) lean much further to
   Twitch.
4. **The launch beat both trailers on Wikipedia.** The English article had 750,227 views on
   19 Nov, 2.2 times its Trailer 1 day (341,519 on 5 Dec 2023). It already had 519,632
   the day before the launch.
5. **Rockstar's older games rose on Steam; GTA V only a little more than the market.**
   Comparing each day with the same weekday a week later, GTA V (both Steam apps) rose
   8.1%, against a median of 3.7% for four unrelated controls. Red Dead Redemption 2 rose
   58.0%.

## a. The Twitch launch curve

![GTA VI viewers on Twitch every 5 minutes, and the average daily rhythm](charts/a-twitch-launch-curve.svg)

**What it shows.** Total viewers in the GTA VI category at every 5-minute poll, from the
first sample (19 Nov 19:39) to the end of 29 Nov: 2,935 polls. The highest reading,
2,392,628, came at 21:25 on 19 Nov. The first hour whose mean fell below half of that was
20 Nov 02:00.

The decay is steady. Daily means:

| Day | Mean viewers |
|---|---:|
| 19 Nov (from 19:39) | 2,229,031 |
| 20 Nov | 1,111,175 |
| 21 Nov | 877,273 |
| 22 Nov | 825,652 |
| 23 Nov | 643,933 |
| 24 Nov | 535,587 |
| 25 Nov | 468,499 |
| 26 Nov | 400,169 |
| 27 Nov | 270,558 |
| 28 Nov | 259,109 |
| 29 Nov | 256,227 |

A log-linear fit over 22 to 29 Nov gives -16.3% a day (half-life 3.9 days).

**Daily rhythm.** On 22 to 29 Nov, the busiest hour was 20:00 UTC at 1.58 times that day's
mean, and the quietest 10:00 UTC at 0.51 times: a peak-to-trough ratio of 3.1. That is
evening in Europe and afternoon in the Americas.

**Scale.** The collector's own estimate of hours watched (the area under the curve, gaps
over 15 minutes skipped) is 145,194,018 hours for 19 to 29 Nov, a lower bound for the
same reasons as the peak. For comparison, GTA V's Twitch category averaged 29,654 viewers
over the same polls (highest 66,485).

**Method.** `twitch_snapshots`, `game_key = 'gta6'`, `fetched_at` before 30 Nov 00:00.
Peak: the highest value, earliest on a tie. Decay: least squares on the log of the daily
means for the days with no capped polls. Rhythm: each poll divided by its day's mean,
averaged by UTC hour.

**Truncation.** 414 polls, from the first (19 Nov 19:39) to 21 Nov 06:00, are marked
`truncated`; all stopped at exactly 100 pages. They are shaded on the chart. At the
switch, the last capped poll (06:00) counted 644,295 viewers on 8,350 streams and the
first full one (06:01) 689,494 viewers on 57,803 streams across 635 pages: the capped poll
saw 93.4% of the viewers. The share missed at the launch-day peak is not known; it was
probably larger, since more small streams were live.

## b. Twitch viewers by language vs Wikipedia views by language

![Share of launch-week attention by language: Twitch viewer-hours against Wikipedia page views](charts/b-language-twitch-vs-wikipedia.svg)

**What it shows.** For 19 to 25 Nov, each language's share of GTA VI viewer-hours on
Twitch against each edition's share of views of the GTA VI article, top 12 of 30 editions.

| Language | Twitch | Wikipedia |
|---|---:|---:|
| English (en) | 41.9% | 66.99% |
| Spanish (es) | 11.29% | 2.83% |
| Russian (ru) | 11.07% | 5.69% |
| German (de) | 10.19% | 4.88% |
| French (fr) | 7.87% | 3.6% |
| Portuguese (pt) | 6.39% | 0.96% |
| Italian (it) | 2.58% | 2.84% |
| Chinese (zh) | 2.32% | 2.26% |
| Persian (fa) | no tag | 1.83% |
| Japanese (ja) | 0.92% | 1.79% |
| Arabic (ar) | 0.15% | 1.47% |
| Polish (pl) | 1.41% | 1.02% |

The pattern: English dominates the encyclopedia, while Spanish, Portuguese, Russian,
German and French take a much larger part of live viewing than of reading. Italian and
Chinese are close to even. Persian, Arabic and Japanese readers show up on Wikipedia but
barely on Twitch.

**How the language codes map.** Twitch tags each stream with the broadcaster's chosen
language; Wikipedia counts views per edition (subdomain). Both use mostly ISO 639-1 codes,
so the mapping is identity, with these exceptions:

- Twitch `zh-hk` is folded into the `zh` edition, which serves both Chinese scripts.
- Twitch `asl` (sign language) and `other` have no edition, nor do the Twitch codes the
  collector does not track an edition for (`ca`, `ms`, `sk`, `tl`). Together these are
  0.12% of Twitch viewer-hours; they count in the Twitch total but are not drawn.
- Persian (`fa`) and Hebrew (`he`) have editions but no Twitch tag: their speakers stream
  under `other` or another language.

**Method.** Twitch: each poll's per-language viewers weighted by the time to the next poll
(capped at 15 minutes), summed over polls from 19 Nov 19:39 to the end of 25 Nov: 116,844,426
viewer-hours. Wikipedia: `wiki_daily` summed over 19 to 25 Nov across the 30 editions:
3,894,553 views. Each share is of its own source's total. The Twitch side includes the
capped polls; using only full polls moves any language's share by at most 0.78 percentage
points.

## c. Steam around the launch

![Steam daily peak players, 20 Nov = 100: GTA V, Red Dead Redemption 2 and four controls](charts/c-steam-around-launch.svg)

**The question we can't answer.** Steam tracking began at 18:47 on 19 Nov, 13.8 hours
after the unlock, so there is no pre-launch baseline and the data cannot say whether GTA V
dipped or spiked at the moment VI went live.

**What we can say** is how GTA V moved over the following ten days against games with no
link to the launch. Daily peak players, 20 Nov to 29 Nov:

| Game | 20 Nov | 29 Nov | 29 Nov index | Same weekday, a week later |
|---|---:|---:|---:|---:|
| GTA V, both apps | 189,011 | 239,149 | 126.5 | +8.1% |
| GTA V Legacy (271590) | 83,521 | 91,857 | 110.0 | -1.0% |
| GTA V Enhanced (3240220) | 105,504 | 147,292 | 139.6 | +15.1% |
| Red Dead Redemption 2 | 48,288 | 104,869 | 217.2 | +58.0% |
| Counter-Strike 2 | 1,201,500 | 1,285,021 | 107.0 | +2.4% |
| Cyberpunk 2077 | 80,019 | 108,986 | 136.2 | +4.9% |
| Elden Ring | 26,716 | 33,403 | 125.0 | +2.5% |
| Baldur's Gate 3 | 38,946 | 58,411 | 150.0 | +14.6% |

"Same weekday" averages Fri 20 to Fri 27, Sat 21 to Sat 28 and Sun 22 to Sun 29, which
takes out the weekend swing. On that measure GTA V (both apps) beat the control median of
3.7% by 4.4 percentage points; Red Dead Redemption 2 beat it by 54.3. The Enhanced app
carried 58.6% of GTA V's daily peaks, and the growth: Legacy was -1.0% week on week.

**Framing.** GTA VI is on PS5 and Xbox Series X|S only. Nobody left GTA V on PC to play VI
on PC, so this is about attention, not cannibalisation: a launch that puts Rockstar's name
everywhere may send PC players back to the Rockstar games they can play. The Red Dead 2
rise is the strongest signal in this chart, but this data does not show why: a store
discount would produce the same line, and prices were not collected.

**Method.** `steam_players`, readings of 0 dropped as failed reads (10 of them). GTA V
"both apps" sums Legacy and Enhanced at each poll where both returned a count, then takes
the daily maximum. Index: daily peak / 20 Nov peak x 100 (20 Nov is the first full day).

## d. Wikipedia attention across the whole saga

![Daily Wikipedia views of the GTA VI article in English, Russian, German, French and Spanish since 2022](charts/d-wikipedia-saga.svg)

**What it shows.** Daily views of the GTA VI article, 1 Jan 2022 to 29 Nov 2026, in
English and the four editions with the most views over the period: Russian, German,
French and Spanish. Each panel has its own scale.

The event dates are the site's own timeline (`web/lib/data/constants.ts`, `MILESTONES`),
read by the script, not typed in: VI confirmed 2022-02-04, Trailer 1 2023-12-05, delay to
26 May 2025-05-02, Trailer 2 2025-05-06, delay to 19 Nov 2025-11-06, launch 2026-11-19.
No date had to come from outside the repo.

English, the event day and the biggest day from one day before to two days after:

| Event | Date | Views that day | Biggest day nearby | x median of the 4 weeks before |
|---|---|---:|---:|---:|
| VI confirmed | 2022-02-04 | 165 | 165 | n/a (median 4) |
| Trailer 1 | 2023-12-05 | 341,519 | 341,519 | n/a (median 50) |
| Delay to 26 May | 2025-05-02 | 71,796 | 71,796 | 7.6 |
| Trailer 2 | 2025-05-06 | 85,823 | 85,823 | 9.1 |
| Delay to 19 Nov | 2025-11-06 | 46,124 | 74,548 (7 Nov) | 11.3 |
| Launch | 2026-11-19 | 750,227 | 750,227 | 35.3 |

The launch day is the biggest day in the series, 2.2 times the Trailer 1 day. The run-up
is visible: 82,149 views on 15 Nov, 106,689 on 16 Nov, 153,037 on 17 Nov and 519,632 on
18 Nov. The second delay peaked the day after its announcement in all five editions. The
article had 2,608,896 English views in launch week (19 to 25 Nov) and 15,171,931 since
2022; all 30 editions together had 24,756,427.

Three days outside the timeline stand out in English before the launch: 28 Aug 2026
(99,406), 25 Jun 2026 (73,624) and 15 Oct 2026 (27,318). They are not on the site's
timeline, and we have not looked up what caused them.

**Method.** `fetch_wiki_history.py` asked the Wikimedia Pageviews API for each of the 30
(edition, title) pairs the collector tracks, `all-access`, `user` agents, daily, one
request a second. It agrees exactly with the collector's own reads where they overlap (600
edition-days, largest difference 0). Top 4: the most views from 2022 to 29 Nov 2026,
English excluded. The "x median" column divides the biggest nearby day by the median of
days 8 to 35 before the event; it is left out where that median is under 100 views.

## e. Take-Two vs the Nasdaq-100

![Take-Two, QQQ, Sony and Roblox closes indexed to 2 July 2026 = 100](charts/e-take-two-vs-qqq.svg)

**What it shows.** Daily closes from 2 Jul to 27 Nov 2026 (104 trading days), each indexed
to 2 Jul = 100: Take-Two (TTWO) against QQQ, an ETF tracking the Nasdaq-100, with Sony and
Roblox as context.

| | Launch day (18 to 19 Nov) | Since launch (18 to 27 Nov) | Whole window |
|---|---:|---:|---:|
| Take-Two | -3.67% | +6.28% | -9.71% |
| QQQ | -2.19% | -1.29% | -8.65% |
| Sony | +1.99% | +4.87% | +34.54% |
| Roblox | -2.07% | +21.23% | +3.56% |

Take-Two lagged QQQ by 1.48 percentage points on launch day, then led it by 7.57 points
from the launch-eve close to 27 Nov. Over the whole window it trailed by 1.06 points.
Take-Two closed at 216.61 on 18 Nov, 208.65 on 19 Nov and 230.22 on 27 Nov. The game
unlocked at 05:00 UTC on the 19th, before that day's US open, so 18 Nov is the last close before it.

Launch week fell in a broad tech sell-off: the Nasdaq-100 lost about 5.6% on 20 Nov
([StockAnalysis](https://stockanalysis.com/news/nasdaq-100-ends-just-short-of-bear-market/)),
and QQQ closed -5.67% that day. So Take-Two's +6.28% against QQQ's -1.29%, from the 18 Nov
close to 27 Nov, came while the market was falling.

The dotted line is Take-Two's fiscal Q2 2027 results (9 Nov 2026, from the curated
`official_figures.json`). The trailers and delays are all before 2 Jul 2026 and outside
the window: the free Alpha Vantage tier returns only the latest 100 trading days.

**Method.** `daily_prices`, unadjusted closes. Index: close / 2 Jul close x 100. Changes:
from the close before an event to the close in question. Electronic Arts (in the data
until it left Nasdaq on 4 Aug) is not drawn.

*Not investment advice. A share price moves for many reasons at once; a week of prices
around one product launch cannot separate them.*

## Limits

- **No pre-launch Twitch baseline.** Twitch tracking starts at 19:39 on 19 Nov, 14.7 hours
  after the unlock. The real peak may have come earlier and is not in this data. Steam is
  the same: it starts at 18:47, 13.8 hours after.
- **Capped polls.** 414 GTA VI polls (19 Nov 19:39 to 21 Nov 06:00) stopped at 100 pages,
  an early page cap in the collector, since raised. Every launch-day Twitch figure here is
  a lower bound. At the moment the cap was lifted the capped poll saw 93.4% of the viewers
  of the next full one; at the launch peak it was likely less.
- **Language is not country.** A Spanish stream may be watched from Madrid, Mexico City or
  Miami, and the English Wikipedia is read worldwide. Nothing here measures countries.
  Twitch language is what the broadcaster picked, not what viewers speak.
- **Steam is PC only**, and GTA VI is not on PC. Steam counts are concurrent players, not
  sales, and a daily peak is one 5-minute reading.
- **Correlation is not causation.** Late November has US Thanksgiving (26 Nov) and its
  weekend for every game, and a share price answers to everything at once. None of these
  charts can attribute a change to the launch alone.
- **YouTube was never collected.** No API key was set, so there are no trailer view counts
  here.
- **Wikipedia titles.** Views are counted per title. Before Trailer 1 the English title
  had a median of 15 views a day, and several editions have no views under their current
  title until December 2023: earlier interest went to other titles (or a redirect) and is
  not counted. The 2022 "VI confirmed" line is therefore not comparable with the rest.
- **Share prices are unadjusted** daily closes from Alpha Vantage.
  QQQ's large moves in the window (-5.67% on 20 Nov, +7.0% on 23 Nov) were checked against
  [StockAnalysis](https://stockanalysis.com/etf/qqq/history/) and
  [StockTitan](https://www.stocktitan.net/articles/stock-market-today-live-november-20-2026),
  and are real.
