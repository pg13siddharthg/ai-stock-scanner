# AI Stock Scanner

Every weekday evening, after the US market closes, this scans 66 US and UK AI stocks:
it scores each one on fundamentals and technicals, ranks them within their category and
overall, sends a short alert to your phone, and updates a dashboard you can open on any device.

It runs on **GitHub Actions** (free) and costs nothing. You don't need anything installed
on your computer, and you don't need to know any code to set it up.

> Decision support, not financial advice. Treat the signals as a shortlist to look at.

---

## What you get

- **A phone notification** (via the free ntfy app) every weekday at about 21:35 UK time:
  buy setups, stocks with earnings due this week, exit warnings, and the top 5.
- **Top picks**: at most 5 buy setups a day that pass every check on a quality checklist
  (clearly positive fundamentals, clearly bullish technicals, not overbought, not stretched,
  a setup that has worked for that stock before, enough analyst coverage, no earnings this week).
- **A dashboard web page** with every stock's scores, signal, category rank, a 60-day chart,
  a suggested stop-loss, and how the same kind of setup worked out in the past.
- **`docs/results.csv`**, today's scores with the same column names as your tracking sheet.
- **`data/history.csv`**, every day's scores kept, so you can track how signals played out.

---

## One-time setup (about 20 minutes)

### 1. Create a GitHub account
Go to [github.com](https://github.com) and sign up. The free plan is all you need.

### 2. Create a repository (the project's home)
1. Click the **+** at the top right, then **New repository**.
2. Name it `ai-stock-scanner`.
3. Choose **Public**. (Free GitHub accounts can only publish a dashboard page from a public
   repository. This means anyone with the link could see your watchlist and scores. If you'd
   rather keep it private, see "Keeping it private" at the end.)
4. Leave every other box unticked and click **Create repository**.

### 3. Upload the files
1. Unzip `ai-stock-scanner.zip` on your computer.
2. On your new repository's page, click the **uploading an existing file** link.
3. Open the unzipped folder and select **everything inside it** (not the folder itself),
   then drag it onto the GitHub page. Use Chrome or Edge, which can upload folders.
   - **On a Mac:** the `.github` folder is hidden. In Finder, press **Cmd + Shift + .** to show it,
     then select everything again.
4. Scroll down and click **Commit changes**.
5. Check that you can see the folders `.github`, `data`, `docs` and `scanner` on the repository page.
   If `.github` is missing, see "If the .github folder didn't upload" below.

### 4. Set up phone alerts (ntfy)
1. Install **ntfy** from the Google Play Store (or the App Store on iPhone).
2. Open it, tap **+**, and subscribe to a topic name that only you would guess,
   e.g. `sid-aiscan-7f3k2q`. Anyone who knows the name can read the alerts,
   so make it random.
3. Back on GitHub, open your repository's **Settings** → **Secrets and variables** → **Actions**
   → **New repository secret**.
   - Name: `NTFY_TOPIC`
   - Secret: your topic name (e.g. `sid-aiscan-7f3k2q`)
   - Click **Add secret**.

### 5. Turn on the dashboard (GitHub Pages)
1. **Settings** → **Pages**.
2. Under **Build and deployment**, set Source to **Deploy from a branch**.
3. Branch: **main**, folder: **/docs**. Click **Save**.
4. After a minute or two the page shows your dashboard address:
   `https://YOUR-USERNAME.github.io/ai-stock-scanner/`
   It shows demo data until the first real scan runs.
5. On your phone, open that address in Chrome, tap **⋮** → **Add to Home screen**.
   It then opens like an app.

### 6. Run the first scan
1. Open the **Actions** tab. If GitHub asks, click **I understand my workflows, go ahead and enable them**.
2. Click **Daily AI stock scan** on the left, then **Run workflow** on the right.
3. Tick **Refresh fundamentals now** and click the green **Run workflow** button.
4. The first run takes about 5–10 minutes, because it looks up fundamentals for all 66 stocks.
   Later runs take 2–3 minutes. A green tick means it worked; your phone should buzz.

That's it. From now on it runs by itself every weekday evening.

---

## Extra features

**Market mood.** Before picking stocks, the scanner reads the market: is the Nasdaq-100 and the chip
sector (SMH) above its 200-day average, is the VIX fear gauge calm, and are most of our stocks above
their 50-day average? Risk-on allows up to 5 top picks, neutral 3, risk-off none. Never more than
2 top picks from one category.

**Trade plans.** Every buy-type stock shows: buy-up-to price, stop, target 1 (2× the risk), target 2
(3× the risk), and how much to buy. For the last part, enter your account size and risk per trade
under "Trade plan settings" on the dashboard. That's saved on your phone only.

**Your holdings (optional).** Add a repository secret called `HOLDINGS` (Settings → Secrets and
variables → Actions → New repository secret), listing what you hold, for example:
`NVDA@120.50, MU, REL.L@2450`. The number after @ is your buy price (UK prices in pence) and is
optional. Holdings only ever appear in your private alerts, never on the public dashboard. The
evening alert shows each holding's signal and distance to its stop; the hourly watch warns you
during the day.

**Hourly watch.** A second workflow runs every hour from 08:05 to 21:05 UTC on weekdays. It doesn't
re-score anything (scores are built on closing prices). It only checks for events: a holding or top
pick hitting its stop, a holding falling below its 20-day average, a 4%+ move in a holding or top
pick, an 8%+ move in any stock, or the Nasdaq-100 down 2%+. Each is sent once per day. It also
updates the prices on the dashboard. Yahoo's free prices can be ~15 minutes late and GitHub can
start runs late, so it's an early warning; stop-loss orders at your broker are the real protection.

**Weekly wrap.** Every Friday evening, a second alert: how the week's top picks did against the
average stock, the week's best and worst movers, results due next week, the market mood and the
scorecard so far.

**Fundamental snapshots.** Each weekly fundamentals refresh is saved to
`data/fundamentals_history.csv`. Free data has no history of analyst estimates, so this builds our
own. In a few months the learning engine can start testing the fundamental side too.

## Testing its own rules

The scanner replays about 10 years of daily data (where a stock has that much) to test itself:

- **Signal health, daily.** Over the last 3 months, did the stocks with the strongest charts beat the
  average stock over the next 10 days? Working allows up to 5 top picks, weak 3, failing none.
- **Rule audit, monthly.** Each rule (strong chart, not overbought, not stretched, max 2 per category,
  market mood caps, the health pause) is replayed with and without it on the same days. A rule that
  hurts on average and in most years is switched off automatically. Rules that need data free sources
  don't keep historically (analyst estimates, past earnings dates) are listed as untested and stay on.
- **Trade plan test, monthly.** Complete trades are replayed: buy at the close, sell at the stop, the
  target or a time limit. 36 combinations are compared on older years; the best is checked on the last
  two years it never saw and only replaces the current plan if it does at least as well there.

- **Strategy lab, monthly.** Tests two ideas that might work better than 10-day chart signals:
  holding the leaders for 1 or 3 months (ranked by 12-, 6- or 3-month momentum), and holding the
  whole list but changing how much with the market mood. Results only; it doesn't change the picks.

All results are on the dashboard under Learning engine, and saved in `data/engine_model.json`.

## Contesting a call

Open any stock and tap **Workings**. It shows the scanner's actual arithmetic:

1. **Chart score**: each of the 5 parts with its raw inputs, the rule it met, its points and its learned weight.
2. **Fundamental score**: each analyst input, its value and its points.
3. **Composite**: the sum written out.
4. **Signal grid**, with today's cell highlighted.
5. **Checklist**, with where each rule comes from: tested and helped, tested with no clear effect, or untested.
6. **Evidence**, kept separate: this stock's own past setups with today's plan, all stocks pooled, cost sensitivity and signal health.
7. **What would change the call**: the levels and scores that would flip it.
8. **What if…**: switch rules off and see the call recalculated (nothing is saved).

**🙋 I disagree** saves your own call on this device. After about 10 trading days it's scored against the scanner's in "Your calls vs the scanner" (export as CSV).
**💬 Ask Claude about this** copies the full workings and opens Claude with them, so you can argue it through. If the message box opens empty, paste.

### Realistic testing
Every test now buys at the **next day's open**, skips the trade if it opens above the buy-up-to price (or below the stop), sells at the open if it gaps through the stop, and takes off costs (0.4% US, 0.7% UK per round trip). Results are in R: 1R = the planned loss at the stop.

### Paper trades
Every top pick is followed forward with exactly the plan on its card (data/paper_trades.csv, public picks only). The card under 🧠 Learning engine shows fill rate, win rate and average R. This is the honest test: nothing in it was fitted to the past.

## Your Trading 212 portfolio (optional)

The scanner can read your Trading 212 positions (Invest or Stocks ISA) and suggest an action for each:
exit, trim, add or hold, with the reason. These are discipline rules, not forecasts: cut losers at the
stop, protect gains with a trailing stop if the trade plan test favours one, keep any one stock under 20%
of the portfolio, never add to a loser, and know when results are due.

**It only reads.** Nothing in the code can place, change or cancel orders.

Setup:
1. In Trading 212 (in your ISA): Settings → API (Beta) → Generate API key. Tick only **Portfolio**
   and **Account data**. Leave every order/trading permission unticked. Copy the key and the secret.
2. On GitHub: Settings → Secrets and variables → Actions → add three secrets:
   `T212_API_KEY`, `T212_API_SECRET`, and `PORTFOLIO_PASSPHRASE` (a long passphrase you make up,
   e.g. four or five random words; you'll type it on your phone to unlock the portfolio tab).
3. Run the daily scan. Your phone alert gets a "Your portfolio" section, and the dashboard gets a
   🔒 My portfolio section that unlocks with the passphrase.

Privacy and security:
- The dashboard is public, so the portfolio is saved **encrypted** (AES-256-GCM, key derived from your
  passphrase with 600,000 rounds of PBKDF2). Without the passphrase it's unreadable. It is decrypted in
  your browser; the passphrase is never sent anywhere.
- The protection is only as strong as the passphrase: use 4+ random words, not something guessable.
- Old encrypted copies stay in the repository's history. If the passphrase ever leaks, change it and
  assume past snapshots can be read.
- Someone can still see *that* an encrypted file exists and roughly how big it is, not what's in it.
- Phone alerts show tickers and actions only, never amounts. ntfy topics aren't truly private: anyone who
  guesses your topic name can read them, so keep the topic long and random.
- Turn on two-factor sign-in for GitHub. Anyone who controls your GitHub account could read the secrets
  by changing the workflow; with a read-only key they still couldn't trade.

### Your plan: three simple rules (inside My portfolio)
The research showed that picking AI stocks added little over owning the sector broadly, and that the real risk is how much of the pot is in AI at once. So the plan is deliberately simple:

1. **Core: one ETF.** By default this is the VanEck Semiconductor UCITS ETF (SMGB, in pounds on the London Stock Exchange, ISA-eligible). It's bought straight away, held for the long term, and topped up or trimmed back to its share (default 25% of the pot) at the monthly review. There are no dip rules and no stop. If it falls 20% from its best since you bought, you get a pain warning, not a sell signal. To use another fund, set the optional secret `CORE_ETF` to its Yahoo ticker and add it to the daily workflow's env.
2. **One cap on all AI money: 40% of the pot by default.** This covers core and swing together, with the rest in cash. If you're over the cap, the plan stops new buys. A stress line shows what a 40% fall in AI stocks would cost the pot.
3. **Swing: the scanner's top picks.** Each trade risks a fixed share of the pot (Trade plan settings, default 1%), inside a swing budget of cap minus core share (default 15%). Swing buys pause automatically if the paper record averages 0R or worse after 30 finished trades.

The order each day: sells first, then the core, then swing buys and adds within the limits. Anything that doesn't fit is listed under "Not funded today" with the reason. The goal, cap, core share and deposits live under "Settings and deposits", saved on your device only.

### Fundamental trends
The Fundamentals tab now shows a **Trajectory** section:
- a plain-English read
- 4 years of revenue, margins, EPS and free cash flow
- quarterly margins and revenue growth
- how the analysts' price target has moved, built from the weekly snapshots

**Live financials** opens TradingView's free fundamentals panel (full statements and ratios), so you can check the numbers yourself.

### Fair momentum test (version 2)
**Actions → Momentum test → Run workflow** (a few minutes). It changes nothing in the scanner; the report appears at `…/ai-stock-scanner/momentum-test.html`.

How it works: predefined hypotheses, each changing one thing from the baseline (6-month momentum, top 4, monthly, trend filter, bought at once). It tests:
- signals: 6-month, 6+12-month blended, 12-minus-1-month, and volatility-adjusted
- entries: at once, staggered, a dip with a deadline, and a dip with no deadline
- exits: fade, trend break and profit lock, each one alone and all together
- 4, 6, 8 or 12 holdings
- equal vs inverse-volatility sizing
- the universe: fair, point-in-time (`ai_since.csv`, which is a judgement call you can edit), or today's list only
- the live core rule and two candidates chosen in advance
- dependence on the biggest winners
- core shares of 20–60%, with the rest in cash or in equal-weight AI
- walk-forward selection, rolling 12, 24 and 36-month results, and a bias audit with a look-ahead check

2023 onwards counts as already examined, so results there are exploratory.

### Frozen core benchmark
From the first daily scan after this update, three core rules are followed forward with real prices and can't be tuned afterwards:
- the v1 baseline
- candidate A (blended, 8 stocks, inverse-volatility)
- equal weight

Records are kept in `data/core_paper.csv`. This is the clean test the backtests can no longer give.

### Redesign preview
Every scan also writes `…/ai-stock-scanner/preview.html`. It has the same data and calculations in a new layout, with five sections (Today, Explore, Portfolio, Lab, Settings), a tab bar on phones and a side panel on desktop. Your normal dashboard (`index.html`) is unchanged until you decide to switch. `PARITY.md` lists every feature and where it lives in the preview.

A second look, `…/ai-stock-scanner/preview-light.html`, has the same features on a white, watchlist-style design with price charts. Its charts use `docs/history.json`: a year of real daily closes for the public list only. Company logos load from Google's free site-icon service, with initials as the fallback.

How to read it: a stock has one status. Green means a top pick inside its entry zone **at a live price**. Old closing prices are greyed and dated. Stocks that aren't top picks show why, with their trade plan folded away as hypothetical. The typeface is Inter (free, licence in `scanner/assets`).

If Yahoo's newest session goes missing, the scan keeps the previous results instead of replacing them with older prices.

### One answer per stock

The score answers "is this attractive to someone who doesn't own it?". Your plan answers "what should you do
with yours?". Those can differ, so there is one order of priority, used by every page and alert once your
portfolio is unlocked:

1. **You own it:** your plan decides (sell, trim, hold or add). No buy plan or top-pick star is shown.
2. **You just sold it:** wait. It needs a fresh evening scan before it can be a buy again (the paper trades work this way too).
3. **Neither:** the stock's score decides.

The public scores, paper trades and forward tests don't change: they never see your holdings.

### Daytime checks
While markets are open, the watch checks prices about every 15 minutes: your stops against the day's **low**, live prices, and your Trading 212 positions. An open page updates itself every 2 minutes. If prices are over 45 minutes old in market hours, a warning appears at the top.

A stop that's touched stays "hit", even if the price recovers. The scanner is read-only and can't sell for you: put real stop orders on your swing trades in Trading 212.

**Actions → Hourly watch → Run workflow** does one check straight away.

## Everyday use

**Adding or removing stocks:** open `universe.csv` on GitHub, click the pencil icon, edit,
and click **Commit changes**. Each row is:

```
ticker,company,category,market,ai_exposure,in_scan
NVDA,Nvidia,AI Accelerators & Chips,US,High,TRUE
REL.L,RELX,Enterprise AI Software,UK,Medium,TRUE
```

- Use Yahoo Finance tickers. London stocks end in `.L`.
- `market` is `US` or `UK`. It decides the benchmark: QQQ for US, the FTSE 250 for UK.
- Set `in_scan` to `FALSE` to keep a stock in the list but skip it.
- New categories work automatically.

**Getting scores into your tracking sheet:** the dashboard is the daily view. To copy the
scores into the sheet, open `docs/results.csv` in the repository, or ask Claude to pull the
latest results into the sheet. (The GitHub job can't write into the sheet directly.)

**Running it outside the schedule:** Actions tab → Daily AI stock scan → Run workflow.

---

## How the scoring works

**Technical score, −5 to +5 (daily).** Five parts, each −1 to +1:

| Part | Bullish when | Bearish when |
|---|---|---|
| Trend | price above the 50-day average, and 50-day above the 200-day | both below |
| MACD | histogram above zero and growing | below zero and shrinking |
| Momentum | RSI 50–70 and rising, or bouncing from below 40 | RSI below 40 and falling; small penalty above 75 |
| Volume | on-balance volume above its 20-day average, up day on heavy volume | the reverse |
| Relative strength | beating the benchmark by 3%+ over 20 days | lagging it by 3%+ |

**Fundamental score, −3 to +3 (refreshed weekly, or after earnings).**

| Part | Range |
|---|---|
| Analyst EPS estimate revisions (last 30 days) | ±1 |
| Last quarter's earnings surprise | ±1 |
| Upgrades vs downgrades (last 30 days) | ±1 |
| Upside to the average analyst price target | ±0.5 |
| Net insider buying (6 months) | ±0.5 |

Missing data scores 0, so a thinly covered stock (common for smaller UK names) isn't punished;
the dashboard marks it "thin coverage".

**Composite, −10 to +10** = fundamentals scaled to ±4 + technicals scaled to ±6.

**Signal (decision grid):**

| | Tech ≥ +2 | Tech in between | Tech ≤ −2 |
|---|---|---|---|
| **Fund ≥ +1** | 🟢 Buy setup | 🟡 Watch | 🟡 Wait for dip |
| **Fund in between** | 🟡 Tight-stop trade | ⚪ No action | 🟠 Avoid |
| **Fund ≤ −1** | 🟠 Avoid | 🟠 Avoid | 🔴 Exit / avoid |

Earnings within 7 days override everything with ⚠️ **Earnings risk**.

**Top-pick checklist.** A buy setup becomes a top pick only if it passes all of these:
fundamental score +1.5 or more, technical score +3 or more, RSI under 75, price within 10%
of its 20-day average, past setups like this did no worse than an average day (within 2 points),
at least 3 of the 5 fundamental inputs found, and no earnings in the next 7 days. A buy setup
that fails any check is shown as Watch, with the failed check marked. The best 5 that pass
are the top picks. Thresholds are in `scanner/signals.py`.

**Fundamentals tab.** Each stock also has a full business profile, refreshed weekly: what the
company does, revenue and earnings growth, margins, valuation (with the median for its
category), cash and debt, analyst consensus and price targets, the 52-week range, and the
last six quarters of revenue. This is for reading, not scoring.

**Suggested stop:** 2 × ATR (average true range) below the latest close.

**Past setups (backtest):** for each stock, every day over about 3 years is put in a bucket
(bullish, neutral or bearish technicals), and the scanner measures how often the price was
higher 5 trading days later. The dashboard compares today's bucket with "any day". If a
stock's bullish setups win no more often than any random day, its technical signal isn't
adding much for that stock. Only technicals are tested: free data has no history of analyst
estimates.

### The learning engine

The scanner checks its own rules against history and its own live results.

- **Learning from history (technical side).** About once a month it replays roughly three years
  of daily data for every stock: the five technical parts on each day, and what the stock did over
  the next 10 trading days compared with the average stock in the list. Comparing with the list
  average matters: these are today's AI winners, so in hindsight almost anything looks good.
  A rule only earns credit if it picked the *better* stocks.
- **Re-weighting, not rebuilding.** It adjusts how much each of the five parts counts
  (each between 0.25× and 2×), so every rule stays readable. No black box.
- **Champion vs challenger.** New weights are tested on three 6-month periods they were not trained
  on. They replace the current weights only if they do better on average *and* win at least
  2 of the 3 periods. So it can improve, but can't quietly get worse.
- **Live scorecard.** Every call is logged. Once calls are 10 trading days old, the dashboard shows
  how top picks, buy setups, watch and avoid calls did against the average stock.
- **Fundamental side.** Free data has no history of analyst forecasts, so this side learns from
  live results only. After about 40 scan days it reports whether higher fundamental scores
  actually lined up with better results.

Everything is saved in `data/engine_model.json` (weights, every check and its test results) and
shown in the dashboard's Learning engine section. To retrain on demand, run the scanner with
`--retrain`.

### Tuning
- Signal thresholds: `scanner/signals.py`
- Technical rules: `scanner/technical.py`
- Fundamental rules: `scanner/fundamental.py`
- Run time: the `cron` line in `.github/workflows/daily-scan.yml` (times are UTC)

---

## Troubleshooting

**A red ✗ in the Actions tab.** Click the run, then the failed step, to see what went wrong.
The most common cause is Yahoo Finance briefly refusing requests ("Too Many Requests");
wait an hour and run it again.

**"No data for: XYZ" in the alert.** The ticker is wrong, or the company has been taken over
or delisted. Fix or remove it in `universe.csv`.

**The push step fails with "Permission denied".** Settings → Actions → General →
Workflow permissions → choose **Read and write permissions** → Save. Then run it again.

**If the .github folder didn't upload.** On the repository page click **Add file** →
**Create new file**, type `.github/workflows/daily-scan.yml` as the name (the slashes create
the folders), paste in the contents of that file from the zip, and commit.

**GitHub emails that the scheduled workflow was disabled.** GitHub pauses schedules on
repositories with no activity for 60 days. Open the Actions tab and click **Enable workflow**.

**Fields that change.** yfinance is unofficial, and Yahoo sometimes renames a field. Every
lookup is protected, so the worst case is a fundamental input scoring 0 until it's fixed.
If many stocks suddenly show "no analyst data", update yfinance by changing the version in
`requirements.txt`.

---

## Keeping it private

If you make the repository private, GitHub Pages won't publish the dashboard on a free account.
Everything else still works: you get the phone alert every day, and you can see the dashboard
by opening `docs/index.html` in the repository, clicking **Download raw file**, and opening the
download in your browser. Skip step 5 in that case. Nothing in the repository is personal
either way: it's a list of public stocks and their scores.

## Previewing offline

With Python installed: `pip install -r requirements.txt`, then `python -m scanner.main --demo`.
It builds the dashboard from made-up data and prints the alert text, without touching the internet.
