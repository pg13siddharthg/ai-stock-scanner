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

**Suggested stop:** 2 × ATR (average true range) below the latest close.

**Past setups (backtest):** for each stock, every day over about 3 years is put in a bucket
(bullish, neutral or bearish technicals), and the scanner measures how often the price was
higher 5 trading days later. The dashboard compares today's bucket with "any day". If a
stock's bullish setups win no more often than any random day, its technical signal isn't
adding much for that stock. Only technicals are tested: free data has no history of analyst
estimates.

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
