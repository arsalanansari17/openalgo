# OpenAlgo (SkyShieldEdge fork) - TODO

The single place for open OpenAlgo work. Convention: one line per item with the
date it was added and the **next action**; when finished, move it to **Done**
with the date. Bugs/limitations that are not yet scheduled work go in
`SKYSHIELD_PATCHES.md` ("Known limits") - link them here, don't copy them.

Deployed and local branch: the fork's `main` (= upstream + our patches; all 3 VMs run the same commit). `openalgo/` is the
only local checkout. Sync = merge upstream into `main` (never a new dated branch). Push to the `fork` remote only,
never `origin` (upstream). Rollback branch on the fork: `upgrade-main-2026-09-27`.

## Open

### Do next

- [ ] **Port the fork's book pages onto upstream's new design** (2026-12-20). The 2.0.4.4 sync kept our Holdings, OrderBook, TradeBook, Positions and PnLTracker pages as they were; upstream rebuilt them on `components/books-a` (phone rows, stat strips). Our strategy attribution, allocation basis, tagging and filters live on the old versions, and the Reports dropdown was dropped (P&L Analysis is a flat nav item). Next action: re-apply each fork feature onto the new page, one page at a time, then delete the old copies.

- [ ] **Holdings allocation should include cash** (2026-12-20, user). `frontend/src/pages/Holdings.tsx` weights each holding by holdings value only; make it value / (holdings value + account cash from funds). Same rule as AlgoMirror (which sums all accounts' cash in the combined view; Algomirror TODO 2026-12-20). Cash = funds `availablecash` (Kotak: `CollateralValue`, the opening cash balance, not reduced by open positions; pledged `collateral` excluded). Next action: patch, log in SKYSHIELD_PATCHES.md, deploy to every VM.

- [x] **Deploy the fill replay to acc3 and acc5** (2026-12-17). DONE 2026-12-17 ~16:35 IST: both at `cd5618de4` (backups `/var/tmp/acc{3,5}-db-bak-20261217-predeploy/`), restarted, one forced pass: acc3 replayed 0, acc5 replayed 1 (its missed 15 Dec WELSPUNLIV EBP buy of 97). See SKYSHIELD_PATCHES.md 2026-12-17.
- [ ] **Migrate P&L Analysis charts off lightweight-charts** (2026-11-22). Upstream removed the package and added `chartEngine.test.ts` to keep it out; our fork-only `components/pnl/PnlBarChart.tsx` and `PnlCurvePanel.tsx` still use it, so the dependency was re-added and the test allow-lists those two files. Also stale on `main` before the sync: `navigation.test.ts` (2) and `Navbar.test.tsx` (3) still expect the retired P&L / P&L Curve menu items. Next action: port the two charts to `openalgo-charts` (`buildChartTheme`), delete the allow-list and dependency; update the nav tests to `P&L Analysis`.
- [ ] **Strategy book holds stale legs; Open Positions attributes holdings to them** (2026-11-19). acc3 `strategy_positions` had EBP WELSPUNLIV 808 @167.87 (2026-08-17; repaired 2026-12-17, with ENGINERSIN) beside the real RS 332 @256.12, and still has PTCIL 6 @20,566, WELCORP -58, and expired NIFTY option legs from Sep/Oct, so `/pnl/history` open_positions shows WELSPUNLIV at 167.87 with unrealized +32,579 (Kotak avg 256.17). Check acc4/acc5/acc1 for the same. Next action: with the user's go, back up `db/*.db`, list every leg whose quantity the broker no longer holds, and zero those legs (or add a reconcile that drops legs the broker has no position for).
- [ ] **Shared price store: alert when a fill stores nothing** (2026-11-19). `Algomirror` `38dbc5e` tops held symbols up to today and logs the summary, but a run that stores nothing, or a store nobody asks about for more than 5 days, still lags silently (the curve now shows `notes.prices_end` and prices today from a quote). Next action: decide the alert channel (AlgoMirror has none; Telegram from acc1's OpenAlgo?).
- [x] **P&L plot / Analysis wrong on acc3 and acc4** (2026-11-17..19): carried legs closed today (`e243bba72`), today priced at the live quote (`aa9b2090a`), stale shared price store and a calendar that ended early (`93b1d9496`, AlgoMirror `38dbc5e`). Deployed to acc1/3/4/5; see SKYSHIELD_PATCHES.md 2026-11-19.

- [ ] **Deploy the daily-close fallback to acc1** (2026-11-12; patch in `SKYSHIELD_PATCHES.md` 2026-11-12, tests pass, not committed or deployed): acc1/acc2 have no Zerodha history since the Kite API cancel, so AlgoMirror's combined Equity P&L reads about 1 lakh low (`missing_close`). Next action: after the user approves, make an API key on a Kotak instance (acc4 or acc3) for history, put `PNL_HISTORY_FALLBACK_URL` / `PNL_HISTORY_FALLBACK_API_KEY` in acc1's `.env`, commit, pull `main` to acc1 after 15:40 IST, restart, check `missing_close` is empty. Then AlgoMirror "archived account" for acc2 (frozen ledger from `backups/acc2/tradebook_fills.csv`) before acc2's VM is deleted.

- [x] **P&L ledger live / analyzer mode + `POST /api/v1/pnl/paperfill`** (2026-11-08). DONE: committed 926e85510 (fork main), deployed 2026-11-08 to acc1, then acc3 -> acc4 -> acc5 (each: db/tradebook.db.bak-20261108-mode, 'Added tradebook_fills.mode', all rows live, dist 0 missing, site 200). Sanity after deploy: acc3 24/2w/1f, acc4 42/5w/1f, acc5 24/2w/1f; the one failure everywhere = Kotak funds() empty at ~03:00 Sun (overnight maintenance, also seen before the deploy). acc2 not updated (switched off). See SKYSHIELD_PATCHES.md 2026-11-08.
- [ ] **Check Kotak quotes in market hours** (2026-10-24). `/pnl/history` now prices open lots at the last daily close when the market is shut and at the live quote while it trades (`services/pnl_history_service.py`, `_market_is_open`). Kotak's quotes were wrong on a Saturday (CYIENT 1387.9 against 1233.0); their intraday quality is unverified. Next action: Monday after 09:20 IST compare the acc3/acc4/acc5 rows with `price_source=quote` to the Kotak app; if they are off, price Kotak from daily history or holdings all day. An exchange holiday on a weekday counts as open (quotes).
- [ ] **Equity unrealized leaves out holdings that are not in the ledger** (2026-10-24). The curve-based Net P&L unrealized (+18,063 across the five accounts) omits old holdings with no fills in the ledger (IDEAFORGE -2.17L on acc1, about 18 legacy stocks on acc2, roughly -7.25L), so it does not tie to Holdings (-7.07L). Next action: decide with the user, then show them as an `Untracked` line on the page (OpenAlgo `pnl-model` and AlgoMirror) or state the exclusion.
- [ ] **P&L capture: event-driven capture + scheduler-never-fired check** (2026-10-20). The daily job now runs at 15:40 IST and writes a `skipped`/`failed` audit row with a Telegram/WhatsApp alert (see SKYSHIELD_PATCHES.md, 2026-10-20). Still open: a day on which the scheduler never fires leaves no row, so nothing alerts; and capturing each fill as it arrives (order-update event, tradebook as the source) instead of once a day, keeping this job as the reconcile. Next action: user to decide the order; check what Kotak's order stream gives us before designing the event path.
- [ ] **2026-10-15 Kotak `availablecash` ignores same-day deposits.** `broker/kotak/api/funds.py` maps `availablecash` to `CollateralValue` (opening cash); a same-day deposit shows only in `RmsPayInAmt` and `Net` until the next start of day (observed on acc4: app/Net 2,50,000, CollateralValue 1,20,000, RmsPayInAmt 1,30,000; same on 10-11). Reported to Kotak: https://github.com/Kotak-Neo/kotak-neo-python/issues/51 (the v2 repo is archived). **Next:** wait for their answer on the intended formula; then file the OpenAlgo upstream issue, and patch only if it blocks trading (candidate: cash = `Net - Collateral + MarginUsed`). Today's effect: SkyShieldAT sizes NDS from the stale figure on funding days.
- [ ] **Check the AlgoMirror P&L Plot against Positions on the next trading day** (2026-10-22). It now takes each account's curve from OpenAlgo's `GET /api/v1/pnl/intraday` (default basis `pnl`), deployed to all VMs; only acc4's own tracker page was checked live. Also open: acc1/acc2 disks at 95% (about 1.2 GB free), and the Kotak EOD parquet update logging "History fetch failed ... 'dict' object has no attribute 'empty'" on acc3-acc5 (bot side, not looked into). See SKYSHIELD_PATCHES.md 2026-10-22.
- [ ] **P&L Analysis follow-ups** (2026-10-16). The merged page (`/pnl`) is live on acc1-acc4 and the old P&L History and P&L Curve pages are retired (redirect to `/pnl`; files deleted). Still open: (1) the Scrip view's unrealized still uses the broker's live figure, not Console's close-of-last-trading-day rule (verified on the May 2026 statement); (2) F&O unrealized / expiry settlement and corporate-action adjustment are not built (Equity only today); (3) opening lots with no tradebook fill (IPO / ESOP / bonus) are added by hand as `ADJ-` rows: NIFTYBEES 3 shares and KOKUYOCMLN are unchecked, and other symbols differ in the all-time comparison (EASEMYTRIP, ADANIPOWER, YESBANK, COFORGE, CAMS, MUKKA: splits/bonuses). Check more months against Console. See SKYSHIELD_PATCHES.md 2026-10-14 to 2026-10-16.
- [ ] **Tradebook tag-by-order: deployed to all VMs, backfill not run** (2026-10-16). Tagging one fill tags every fill of the order; Group by order switch on Tradebook. Next action: per VM run `upgrade/backfill_pnl_order_tags.py` without `--apply`, read the report, then with `--apply` (it backs up `tradebook.db` first).
- [ ] **GitHub Actions create no runs on the fork** (2026-10-10). Pushes to `fork/main` and the probe PR started no
  workflow runs, so CI (and the `commit-dist` bot that rebuilds `frontend/dist`) is not running; fork `main` carries a
  locally built dist meanwhile. Next action (user): check the fork's Actions tab (workflows enabled?), Settings ->
  Billing / Actions minutes, and GitHub emails about disabled Actions; then push a trivial commit and confirm a run.
- [ ] **Upstream draft PR #2202** (Kotak carried-leg average on Positions, frontend only) is stacked on #2181 and waits
  for it (2026-10-10). Next action: when #2181 merges upstream, rebase `fix/kotak-carry-forward-average` onto `main`
  (only its last commit is new), mark #2202 ready, drop the matching fork patch note once upstream has it.
- [ ] **Gunicorn's eventlet worker is deprecated** (warning at every start: "will be removed in Gunicorn 26"; our pin
  is `gunicorn>=25.0,<26`). Our #1421 patches and eventlet assumptions depend on it. Plan before Gunicorn 26 / upstream
  dropping eventlet: evaluate `OPENALGO_WORKER_CLASS=gthread` (opt-in, upstream guide `docs/gthread/README.md`) on one
  account in a market-off window. Not urgent.

- [ ] After a few trading days on `main`: delete the dated branches on the fork
  (`main-sync-*`, `upgrade-main-*`) and the 17 stale local fix branches (check each is contained first).
- [ ] The 24 test failures that also fail on pristine upstream (Windows / async plugin / installer scripts) are
  environment noise on this machine; install `openscript==0.8.1` locally to run `test_openscript*`.
- [ ] **Re-upload Console CSVs to recover rows the old dedup key silently dropped**
  (2026-10-01). Any fill whose Zerodha trade id matched an older fill was skipped
  with no error, in both import and daily capture. Fixed going forward; past
  losses are not auto-recovered. Next action: per Zerodha account (acc1, acc2),
  upload the full Console tradebook for the period captured so far and compare
  row counts. acc2 F&O + equity already done 2026-10-01 (ledger 3,435 rows).
- [ ] **Delete the pre-change DB backups on each VM** (user: later, not now) -
  `/home/arsalanansari17/retag_work/`: `tradebook.pre-dedupfix-20261001.db` and the
  `*.pre-retag-20261001` copies (`openalgo.db`, `sandbox.db`, `tradebook.db`).
  The retag ones contain credentials. Run `ls -la` there first and delete only
  those names.

### Strategy view on Positions / Holdings (added 2026-10-06)
Plan: `~/.claude/plans/let-s-first-make-a-tingly-wreath.md`. Source of truth is the strategy book
(`strategy_positions`), via `POST /api/v1/pnl/attribution`. See SKYSHIELD_PATCHES.md 2026-10-06.
- [ ] **Phase 1+2 built locally on `main`, uncommitted, not deployed** (2026-10-06). Next action: user reviews the
  diff, commit, then deploy to acc1, acc2, acc3 only after 15:40 IST (never in market hours; VMs stop 16:15).
- [ ] **Phase 0: check the book on each VM** (read-only): do `strategy_positions` legs match live holdings and
  positions, and do legs still carry the old name `DonchianSwing` (the 10-01 retag may have missed
  `strategy_positions` / `strategy_order_tags`)? Needs approval inside 08:30-15:30 IST.
- [ ] Browser check after deploy: Positions > Filters > Grouping "Strategy"; Holdings > Filters > Strategy chips;
  totals vs the broker's own; 390px width.
- [ ] **P&L | M2M switch on Positions built locally, uncommitted, not deployed** (2026-10-06). P&L = the broker's own
  figure (default); M2M = today's move from fills and yesterday's close, verified exact against Zerodha (acc1) and
  Kotak (acc3) on real rows. Next action: user reviews the diff, commit, deploy after 15:40 IST, then check in the
  browser (Positions > P&L | M2M).
- [ ] **P&L Tracker with the P&L | M2M switch, deployed to acc1** (2026-10-06; acc2 and acc3 not yet): `services/pnl_tracker_m2m.py` + a 33-line hook in
  `blueprints/pnltracker.py` + a switch on the page; replayed on acc1 with real data (P&L basis ends on 3,906.50, M2M on
  10,887.50, each equal to the Positions page). Reviewed by the user on acc1. Next action: acc2 and acc3 after 15:40 IST,
  and watch PR #2181.
  Upstream: issue marketcalls/openalgo#2180 and PR #2181 (widened 2026-10-06 to the tracker, the attribution
  endpoint, Positions and Holdings; CI running, mergeable). Next action: watch the PR and the maintainers' review; see
  SKYSHIELD_PATCHES.md for what to remove and re-apply when it merges.
- [x] **Flow Position Check (`pnl_above` / `pnl_below`) stays on the broker's P&L, by decision** (2026-10-06): it is a
  risk rule that other people's flows rely on, so the P&L | M2M switch must not change it.
- [ ] **Other places that show a position P&L, not yet decided** (2026-10-06): Telegram `/pnl` and WhatsApp `/pnl`
  (broker figure; could show M2M too) and the trading terminal blotter (not yet looked at). Holdings, Tradebook and P&L
  History do not need it.
- [ ] Open question for the strategy book: a manual exit (22450PE, 2026-10-06) leaves a stale open leg (IronCondor -65)
  in `strategy_positions`. Phase 3 manual assignment should be able to close such a leg.
- [ ] Phase 3: manual assignment for Unattributed (manual / pre-OpenAlgo holdings) via a fork-only overlay table
  with an `upgrade/` migration. Decision pending.
- [ ] Phase 4: AlgoMirror reads `/pnl/attribution` per account and drops its `position_tags` (see Algomirror/TODO.md).

### Mobile friendly (added 2026-10-01, user request)
- [ ] Make the OpenAlgo web UI usable on a phone. Static audit done 2026-10-02: viewport tag is set
  and every daily-use page (Holdings, Positions, OrderBook, TradeBook, PnlHistory, OptionChain) already
  has a horizontal-scroll wrapper; 18 admin/monitoring pages (Telegram, Holidays, FreezeQty, Latency/
  Security/Traffic dashboards, Health, Arbitrage, Download, chartink, strategy Detail, ...) have tables
  with none. What is NOT known is how it looks: needs a phone-width visual pass. Next action:
  open the pages we use daily at ~390px width (P&L History incl. the CSV import
  dialog, Holdings, Positions, Orderbook, Tradebook, Funds, Dashboard) and list what
  breaks (wide tables, dialogs, filters, navbar) in this file; then fix the worst
  first. The frontend is React in `frontend/`; rebuild `frontend/dist` and compare the
  served bundle hash on each VM after deploying, as in the usual update procedure.
  Fork-only pages (P&L History) are ours to change freely; upstream pages are
  patched only as a logged fork patch.

### Known limits (see SKYSHIELD_PATCHES.md)
- [ ] Imported vs captured F&O symbols differ for Zerodha (`NIFTY2690123900PE` vs
  `NIFTY01SEP2623900PE`), so a position spanning the import/capture boundary does
  not match; 69 single-sided legs from expired contracts leave Jun/Jul ranges wrong
  (2026-09-21).
- [ ] `parse_trade_timestamp` dates an unparseable CSV timestamp as "now" instead of
  skipping the row (2026-10-01). Decide: skip + report, or leave.
- [ ] Kotak statement import: futures/currency/commodity lines are rejected as
  unsupported (not traded here). Revisit only if that changes.
- [ ] Optional: a note on the P&L History page that today's trades appear after
  16:00 IST and Zerodha Console lags a day (2026-09-21).

### Upstream (marketcalls/openalgo)
- [ ] #2137 (`openingbalance`) and #2131 (chart drawings per pane): both still OPEN, 0 comments as of
  2026-10-02; the fix PR #2138 for #2131 was closed unmerged. Re-check later; patch only if blocking.
- [ ] Holdings pledged/T1 quantity fix: live since July, upstream issue/PR not yet
  raised (verify-in-production period is long over).
- [ ] MARKET order near the upper circuit: cap at the circuit in the Zerodha adapter
  (`broker/zerodha/api/order_api.py`) and PR upstream. Deferred - the bot's own
  `_poll_fill` fix already prevents phantom fills.
- [ ] `websocket_proxy/server.py` `authenticate_client()` calls `adapter.connect()`
  synchronously inside a coroutine (latent bug, shows up when `threading.Event`
  is monkey-patched). Issue still "to file".
- [ ] **Charges and brokerage in P&L (backlog, 2026-10-08; parked by the user as complex).** Net-of-charges P&L: a
  Gross / Net toggle, a Charges column and card, and a charges figure per order in Trade Book. Plan agreed in
  conversation: `utils/charges.py` (pure, computed on read from fills grouped by order id) with a dated rate table
  (STT/CTT, exchange, SEBI, stamp duty, GST, DP); Console's method (net realized = gross minus the charges on all fills
  in the period, by trade date). Zerodha (acc1, acc2) charges brokerage on API and manual orders alike; Kotak (acc3,
  2026 only) charges brokerage only on manual orders, so a new `origin` column (api / manual / unknown) on
  `tradebook_fills` is set at the 16:00 capture from the Kotak `GuiOrdId` (`openalgo-` prefix), `order_latency`
  order ids and strategy tags, with a per-account "API since" date and a manual override. Zerodha history back to 2019
  needs per-year rate periods checked against Console's charges figure; Kotak from 2026 only. Related gap to fix with
  or before it: options held to expiry have no closing fill, so Realized misses their settlement. Next action: when
  picked up, Phase 1 = read acc3's trade rows and compare `GuiOrdId` on API vs manual orders, and check which order
  endpoints write `order_latency`. Needs from the user: Kotak manual-order brokerage and a 2026 statement, a Console
  P&L report with the charges summary per FY (start FY 2025-26), the Kotak API-since date.

## Done
- 2026-10-07 fork `main` `d2c2feca6` (the two upstream-review fix rounds on top of `f5e77130a`, CI dist bundle
  `assets/index-f5kuyd7I.js`) deployed to acc1, acc2, acc3 after the close (15:59-16:07 IST; acc2 and acc3 in parallel to
  finish before the 16:15 auto-stop). Per VM: DB backup in `db/backup_20261007_pre_reviewfixes/` (openalgo.db +
  tradebook.db), fast-forward merge, restart, service active, served bundle = expected, empty POST to
  `/api/v1/pnl/attribution` = 400, no errors since the restart (acc3: Kotak order-update WS lost its first connection
  26 s after the restart and reconnected within 1 s, the same first-connect pattern as the 08:00 boot). Bot pinned to
  `e45851e` (margin change), sanity 0 failed on each; acc2's first boot sanity failed once on "ExpiryFade daily history:
  0 daily bars" right after the OpenAlgo restart (the bot exited), a second restart passed (60 passed, 0 failed). Rollback
  = `git checkout f5e77130a` and restart OpenAlgo. VMs stopped (TERMINATED), 08:00 schedule unchanged.
- 2026-10-04 CI on the fork: Docker image jobs now run only on marketcalls/openalgo (no more failure emails); the CI
  dist-rebuild commit `84fdb199d` pulled in and deployed to the VMs.
- 2026-10-04 fork `main` (`bbbab68ec` = upstream `ad2a3f505` + our patches) deployed to acc1, acc2, acc3 (previous
  HEAD `b7bf553dc`, rollback = `upgrade-main-2026-09-27`; DB backups in `db/backup_20261004_pre_main_sync/` on each VM).
  Verified per VM: service active, no errors, migrations OK, served bundle = local build, https 200, ledger intact
  (14,236 / 3,435 / 319, 0 legacy keys). Not yet seen: the SkyShieldAT bot running against the new OpenAlgo (see
  SkyShieldAT/TODO.md Monday check).
- 2026-10-02 acc3 ledger verified after the Kotak upload: 319 rows = 266 captured + 53 imported
  (2026-08-21..09-09); equity nets match the statements (WELCORP flat, CYIENT 125, ENGINERSIN 505).
- 2026-10-02 `openalgo/` folder decision: leave it on the old branch (rollback copy), work only in
  superseded 2026-10-04: `openalgo/` is on `main` and is the only checkout.
- 2026-10-02 Kotak statements uploaded to acc3 by the user. Result figures not checked by us
  (VM was off afterwards); expected acc3 ledger = 266 captured + 53 imported = 319 rows. Check
  next time the VM is up, together with any other acc3 read.
- 2026-10-01 P&L ledger dedup key fixed (date + exchange family + tradeid) - `2037ae4be`,
  all 3 VMs, 14,236 / 1,839 / 266 legacy keys migrated.
- 2026-10-01 Kotak "Transaction Statement" import (header-detected, broker-guarded) -
  `b7bf553dc`, all 3 VMs.
