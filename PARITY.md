# Redesign: feature-parity checklist

Every feature of the current dashboard (`index.html`) and where it lives in the preview (`preview.html`).
The preview reuses the same data and the same calculation code; only layout, navigation and styling
change. Checked after building with an automated test on a phone-sized and a desktop screen (every item found, no script errors): ✅ present and working, ➕ new in the preview.

| # | Feature (current app) | Preview location | Status |
|---|---|---|---|
| 1 | Header: date, stocks scanned, latest price date, missing tickers, demo banner | Top bar of every section, plus a freshness line on Today | ✅ |
| 2 | Today in 30 seconds: market mood, mood checks, signal health, one-line action, earnings this week | Today → Market | ✅ |
| 3 | Live prices from the hourly watch (live.json), live note | Today freshness line; picks; stock list | ✅ |
| 4 | What changed since the last scan, tap to open the stock | Today → What changed | ✅ |
| 5 | Top picks with full trade plan (live entry status, buy-up-to, stop, target/time limit, size, per-stock vs pooled evidence) | Today → New opportunities | ✅ |
| 6 | Core ETF card (price, 1m/6m/1y, off high, 200-day trend) | Explore → Core ETF (folded, below the list); Today pot card | ✅ |
| 7 | Signal chips filtering the list | Explore → Signals | ✅ |
| 8 | Best in each category | Explore → Category leaders | ✅ |
| 9 | All-stocks list: search, US/UK, category, sort, change badges, live chip | Explore → All stocks | ✅ |
| 10 | Stock detail: Signal & rationale (plan verdict, trade plan, read, checklist, sparkline, parts, why, levels) | Explore → stock (inline on phone, side panel on desktop) | ✅ |
| 11 | Stock detail: Workings (scores, grid, checklist provenance, evidence, flip conditions) | same | ✅ |
| 12 | What-if toggles | same (Workings) | ✅ |
| 13 | I disagree (saved on device) | same (Workings) | ✅ |
| 14 | Ask Claude about this (copy + open) | same (Workings) | ✅ |
| 15 | Stock detail: Fundamentals (quick read, metrics vs peers, ranges, quarters, trajectory, analyst trend) | same | ✅ |
| 16 | Live chart (TradingView) | same | ✅ |
| 17 | Live financials (TradingView) | same | ✅ |
| 18 | My portfolio: encrypted, passphrase form, Chrome save/biometric fill, remember, lock | Portfolio | ✅ |
| 19 | Your pot today: core / swing / all AI vs cap / cash / room / stress test | Portfolio; summary on Today | ✅ |
| 20 | Today's actions: sells, core top-up/trim, swing buys/adds, over-cap stop, swing pause | Portfolio; summary on Today | ✅ |
| 21 | Not funded today, with reasons | Portfolio; Today | ✅ |
| 22 | Monthly core review (due / mark done) | Portfolio; weekend review | ✅ |
| 23 | Goal tracker, deposits, settings (start, goal, cap, core share) | Portfolio | ✅ |
| 24 | Holding cards: sleeve, action, headline, plan verdict, value, P/L, stop, reasons | Portfolio | ✅ |
| 25 | Where your money is (categories), warnings | Portfolio | ✅ |
| 26 | Your calls vs the scanner (score, export, clear) | Lab | ✅ |
| 27 | Learning engine: weights, scorecard, fundamentals IC, signal health, rule audit, trade-plan test, paper trades | Lab | ✅ |
| 28 | Strategy lab (older momentum research) | Lab | ✅ |
| 29 | Link to the momentum test report | Lab | ✅ |
| 30 | Trade plan settings (account size, risk %) | Settings | ✅ |
| 31 | Indicators in plain English | Settings → Guide | ✅ |
| 32 | How to read this / disclaimer footer | Settings → About | ✅ |
| 33 | PWA: manifest, icons, add to home screen, service worker | unchanged | ✅ |
| 34 | Each section renders independently (one failure never blanks the page) | unchanged (same `safe()` wrapper) | ✅ |
| 35 | Frozen core benchmark (data existed, wasn't shown) | Lab → Forward record | ➕ |
| 36 | Forward-tested reliability summary with sample sizes | Today → Scanner reliability (short); Lab → How far to trust it (full) | ➕ |
| 37 | Data freshness: stale scan / no live prices / demo clearly labelled | Today header | ➕ |
| 38 | Weekend review | Today (Saturday and Sunday) | ➕ |
| 39 | Desktop layout: side navigation, two-column Today, list + detail panel | all | ➕ |
