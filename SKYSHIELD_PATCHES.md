# SkyShieldEdge Patches to OpenAlgo

Tracks local patches applied on top of upstream `marketcalls/openalgo`, per
the modification policy: patch on a dedicated branch, file an upstream issue,
verify in production, then PR upstream.

---

## 2026-12-20 - Upstream sync 2.0.3.5 -> 2.0.4.4 (412 commits), merged into main

- **Files**: whole tree; real conflicts in `.github/workflows/ci.yml`, `broker/zerodha/{api/funds.py,mapping/order_data.py}`, `broker/upstox/mapping/order_data.py`, `services/telegram_alert_service.py`, `utils/db_sessions.py`, `frontend/src/config/navigation.ts`, and the book pages. Rebuilt `frontend/dist`.
- **Kept fork-side**: the Zerodha eventlet lock patch (#1421) in `zerodha_adapter.py`; the CI Docker-push guard on `github.repository`; the `database.pnl_db` entry in `utils/db_sessions.py`; Holdings, OrderBook, TradeBook, Positions and PnLTracker pages (upstream redesigned them on `components/books-a`; the fork's strategy attribution, allocation basis, tagging and filters sit on the old versions).
- **Took upstream**: Zerodha `availablecash` (`live_balance`, same as our earlier patch); Zerodha holdings `quantity` is now the total (free + T1 + pledged), so Holdings.tsx no longer adds `t1_quantity`/`pledged_quantity` on top; `Navbar.tsx` and `navigation.ts` (the Reports dropdown is gone, P&L Analysis is a flat item next to Tradebook).
- **Behaviour change for the bot**: Kotak `availablecash` is now `Net - Collateral`: it includes same-day deposits and falls as margin is used (upstream #2224, #2424). It closes the 2026-10-15 same-day-deposit item.
- **New in this release**: Kotak place-order recovers a lost reply by its tag (#2530); sandbox charges; NFO/BFO close at 15:45 migration; OpenAlgo update check (`OPENALGO_UPDATE_CHECK`, default on); SDK 2.4.1, openscript 0.9.0, new `keyring` stack.
- **Verified on**: local: `tsc`, `npm run build`, pytest subset (zerodha/upstox/kotak/holdings/funds/pnl/navigation) green except `test_telegram_bot`/`test_telegram_startup` (Windows, no asyncio plugin/eventlet) and upstream's own `test_position_read_failure.py` (`KeyError: 'sahi'` at collection). Deployed 2026-12-20 at `b3330360a` to all three production instances (db backup first, `uv` install, 50/50 migrations, clean logs, site answering, Kotak `funds()` unchanged with no margin in use, broker login ran after the upgrade).

## 2026-12-20 - Holdings: Allocation counts the account's cash

- **Files**: `frontend/src/pages/Holdings.tsx`; test `frontend/src/pages/Holdings.test.tsx`; rebuilt `frontend/dist`.
- **Problem**: Allocation weighted each holding against the other holdings only, so a portfolio half in cash still showed 100% across its stocks (user, 20 Dec; same change made in AlgoMirror's Holdings, which sums every shown account's cash).
- **Fix**: the page reads `/funds` in the background on each holdings fetch (never delaying the holdings; a failure or a zero keeps the last cash, none yet leaves allocation over holdings alone, as before) and adds `availablecash` to the base: holding value / (all holdings + cash), on either basis (labels now "Current Value + Cash" / "Invested Value + Cash"). For Kotak `availablecash` is `CollateralValue`, the opening cash balance, which does not drop when a position is opened (see `broker/kotak/api/funds.py`); pledged `collateral` is not added, it is the held shares. A strategy view leaves cash out (a strategy's share of the holdings has no cash of its own).
- **Upstream**: the Holdings page is upstream code and this does not unblock trading, so it is a deliberate exception to the patch rule, made at the user's request (20 Dec). Expect a merge conflict in `Holdings.tsx` on the next upstream sync; no upstream issue (not a bug).
- **Verified on**: `npx tsc --noEmit` clean; `Holdings.test.tsx` 10/10 (2 new: 78,000 cash gives 53.33% / 20.67%; funds failing gives 72.07% / 27.93%). Not yet deployed.

## 2026-12-17 - P&L Analysis: headline cards, folded stats, compact left axes, postable image download

- **Files**: `frontend/src/components/pnl/PnlSummary.tsx`, `PnlCurvePanel.tsx`, `PnlBarChart.tsx`, `PnlBreakdown.tsx`, `frontend/src/pages/PnlAnalysis.tsx`, new `frontend/src/lib/pnlAxis.ts`, `pnlDrawdownText.ts`, `pnlShareImage.ts`; tests `frontend/src/lib/pnlAxis.test.ts`, `frontend/src/pages/PnlAnalysis.test.tsx`; `frontend/src/lib/chart/chartEngine.test.ts` (fork-only exception list gains `lib/pnlShareImage.ts`).
- **Problem**: the page was built for reading, not for posting. Every strategy line was drawn by default, so a screenshot named the strategies; max and current drawdown were two cards with the secondary stats always open; axis ticks read "1,20,000.00"; the image download was the chart alone with the real strategy names. Ported from AlgoMirror's P&L Analysis, changed the same day (user).
- **Fix**:
  - Curve: only Total is on until a legend name is clicked; the legend sits above the chart.
  - Summary: Net P&L (2/5) and one Drawdown card (3/5) with Current beside Max, both red when negative. Win days, profit factor, average and best/worst days are folded behind a chevron in the drawdown card (`localStorage` `pnlAnalysis.moreStats`).
  - Breakdown moved above Strategies; its Day/Week/Month choice is the page's state.
  - Curve and bars: price axis on the left, ticks in thousands below 10 lakh, lakhs below 10 crore, crores above (`lib/pnlAxis.ts`), unit in a rotated axis title.
  - The curve's download icon saves `lib/pnlShareImage.ts`: centred "<Segment> Algo, dates" header, the two cards, the curve with the lines that are on (strategy names as "Strategy 1, 2..."), and the Breakdown bars lined up under it.
- **Fork-only**: P&L Analysis subsystem; no upstream issue.
- **Verified on**: `npx tsc -b` clean; `PnlAnalysis.test.tsx` (new case: one drawdown card, stats folded and remembered, Total only, Breakdown before Strategies), `pnlAxis.test.ts`, every `src/components/pnl` and `src/lib` test pass. Full `vitest run` has failures only in files this change does not touch (`Navbar.test.tsx`, `MarginPositionsFields.test.tsx`, trading-terminal and agent viz tests); Navbar and MarginPositionsFields fail on their own too. The image layout was checked in Chrome on AlgoMirror's identical code the same day.

## 2026-12-17 - acc3 data repair: two EquityBreakoutPositional legs in the strategy book (no code change)

- **Files**: none. Data only, acc3 `db/openalgo.db` (`strategy_positions`, `strategy_order_tags`). Backup of every `db/*.db` taken first: `/var/tmp/acc3-db-bak-20261217/` on acc3.
- **Problem**: AlgoMirror Holdings showed ENGINERSIN and WELSPUNLIV untagged on acc3 because `/pnl/attribution` reported a mismatch for both.
  - ENGINERSIN: the EBP CNC leg was -362 @273.19, realized -6,479.33. The 1 Sep buy of 505 reached the ledger only by CSV import and was never in the book, so the 16 Oct sale of 505 left the leg at -505, and the 9 Dec buy of 143 took it to -362.
  - WELSPUNLIV: the EBP leg was a stale 808 @167.87 from 17 Aug, and the 15 Dec EBP buy of 156 @291.90 (order 261215000829446, tag id 430) was never applied (`applied_quantity` 0). acc3 does not yet run the 2026-11-27 fill replay, so the missed fill stayed missed.
  - acc4 had neither problem: its first trades in both stocks were the 9 Dec and 15 Dec buys, both applied live, and acc4 has the replay.
- **Fix**: guarded updates, applied in one transaction, that changed exactly one row each:
  - ENGINERSIN EBP CNC set to +143 @318.50, realized -2,932.30 (505 sold at an average of 273.19 against a cost of 279.00), trade_date 2026-12-09.
  - WELSPUNLIV EBP CNC set to +156 @291.90, realized 0, trade_date 2026-12-15.
  - Tag 430 set to applied 156 / 45,536.40, so a later replay cannot add the fill twice.
  - The WELSPUNLIV RS leg (332 @256.12) was not changed.
- **Prevention**: acc3 and acc5 brought to fork main (`cd5618de4`) the same day, ~16:35 IST, so they run the fill replay (`4266ba764`): `openalgo.db` and `tradebook.db` backed up to `/var/tmp/acc{3,5}-db-bak-20261217-predeploy/`, the hand-copied `services/pnl_curve.py` restored, `git merge --ff-only fork/main`, service restarted. A preview before the deploy found one unapplied fill on acc5 and none on acc3. One forced pass (`reconcile_strategy_book(force=True)`): acc3 replayed 0; acc5 replayed 1, its own missed 15 Dec WELSPUNLIV EBP buy, now +97 @291.94 (acc5 had no stale EBP leg). acc4 already ran it. The acc2 archive on acc5 is a separate checkout and was not touched.
- **Verified on**: the rows were read back after the commit and hold the values above.

## 2026-12-07 - P&L curve (equity): `/pnl/curve` returns the open FIFO lots behind its last unrealized level

- **Files**: `services/pnl_curve.py` (`build_curve` adds `open_lots`), `test/test_pnl_curve.py` (5 tests).
- **Problem**: AlgoMirror's P&L Analysis built its open Equity rows, and the correction to the curve's last level, from the broker's holdings. Kotak keeps a sold holding in its holdings reply until settlement, so a stock exited that day was counted in unrealized while its gain was already realized from the ledger.
- **Fix**: `build_curve` also returns `open_lots`: the lots still open at the close of the last day, one per symbol, strategy and side, with signed `quantity`, `average_cost` (the cost the curve values from), `price` (the price the last day was valued at, `None` when there was none) and `unrealized_pnl`. These come from the same FIFO as realized, so a lot is either closed or open, never both. Additive: existing fields unchanged. AlgoMirror now takes Equity open lots from here and only compares the broker's holdings with them.
- **Fork-only**: P&L curve subsystem; no upstream issue.
- **Verified on**: `test_pnl_curve.py` 22 pass (5 new). `test_pnl_curve_service.py::test_a_lagging_price_source_does_not_end_the_curve_before_today` fails with and without this change (date-dependent, pre-existing).

## 2026-12-21 - Telegram channel posts return their message id and can reply to an earlier post

- **Files**: `services/telegram_alert_service.py` (`send_channel_sync` returns the id, takes `reply_to_message_id`), `restx_api/telegram_bot.py` (`/notify` accepts `reply_to_message_id`, answers with `message_id` when `wait_for_delivery` is set), `test/test_telegram_channel.py`.
- **Problem**: a channel post gave back only success or failure, so a later post could not be linked to the one it follows (for example an exit to its entry).
- **Fix**: `send_channel_sync` returns the Telegram `message_id` (`None` when nothing was posted; `0` if Telegram accepted it but sent no id, so callers test `is not None`). With `reply_to_message_id` the post is sent with `reply_parameters` and `allow_sending_without_reply`, so a deleted target posts as a plain message instead of failing. A non-integer, boolean or non-positive target is ignored. The reply field survives the Markdown retry. `/notify` with `"channel": true, "wait_for_delivery": true` returns `message_id`; the queued path still returns no id.
- **Fork-only**: extends the channel feature above; no upstream issue.
- **Verified on**: `test_telegram_channel.py` 8 pass (4 new), `test_telegram_api_contract.py` and `test_telegram_alerts.py` pass. **Deployed** acc4 2026-12-21 12:55 IST (`9cb8dc1d4`, git pull, backup `db/openalgo.db.bak-20261221-msgid`, service restarted, answers HTTP 200). No test post made (it would show in the channel).

## 2026-11-29 - Telegram: `/api/v1/telegram/notify` can post to a channel

- **Files**: `services/telegram_alert_service.py` (`send_channel_sync`), `restx_api/telegram_bot.py` (`"channel": true` on `/notify`, `username` no longer required in the model), `test/test_telegram_channel.py`.
- **Problem**: upstream sends Telegram only to users who linked their OpenAlgo login; there is no way to post trade updates to a (private) channel.
- **Fix**: `TELEGRAM_CHANNEL_ID` in `.env` (`-100...` or `@name`, read on every call). `/notify` with `"channel": true` posts there through the configured bot, which must be a channel admin. Same API key check and same stopped-bot gate as user notifications; a failed channel post is logged, never put in the per-user retry queue. Markdown errors retry as plain text.
- **Fork-only**: an addition, not a fix of upstream behaviour; no upstream issue.
- **Verified on**: `test_telegram_channel.py` 4 pass; `test_telegram_api_contract.py` and `test_telegram_alerts.py` pass. **Deployed** acc4 2026-11-29 19:25 IST (`4266ba764`, git pull; backups `db/openalgo.db.bak-20261129-predeploy`, `.env.bak-20261129`), `TELEGRAM_CHANNEL_ID` set; a test post through `/notify` from the bot user returned "Posted to the channel". acc3/acc5: not needed (only acc4 posts).

## 2026-11-27 - Strategy book: fills the order-update feed never delivered are replayed from the ledger

- **Files**: `services/strategy_book_reconcile.py` (new; `plan_replay` pure, `reconcile_strategy_book` I/O, throttled to 60 s, never raises), `database/strategy_book_db.py` (`list_order_tags_since`, `restore_leg_trade_date`), `services/pnl_history_service.py` (`get_strategy_attribution` runs the pass before reading the legs), `services/pnl_capture_service.py` (`run_daily_capture` runs it, forced, after the 15:40 capture), `test/test_strategy_book_reconcile.py`.
- **Problem**: the book tags an order at `order.placed` but books its fills only on `order.update`. On acc4 the Kotak order-update feed missed whole days: 27 Nov the morning login resumed the existing session (token unchanged) and the adapter never started, so none of 10 orders (NDS, VwapOptionSeller) was booked; 23 Nov the feed dropped 15:14:39-15:15:43 IST and the NDS roll filled at 15:15:20. A missed entry made the later exit a new opposite position (25900CE / 26100CE "open" after 25 Nov), and a carried leg closed after a gap read as `mismatch`, so the Positions page (OpenAlgo and AlgoMirror) fell back to Kotak's since-settlement P&L with an asterisk: 27 Nov showed -4,767.75 against -2,557.75 from entry; 25 Nov's two call legs -2,099.50 against -2,141.75.
- **Fix**: replay every tagged order of the last 14 days whose filled quantity (ledger `tradebook_fills` per orderid, else today's broker tradebook) exceeds `applied_quantity`, through the book's own `apply_fill` in first-fill order; untagged orders are never replayed (they would park as pending fills). A fill from an earlier session gets its leg's date back (`restore_leg_trade_date`) so its realized P&L does not land in today's figure. Idempotent. The feed is still the fast path; this makes the book correct without it.
- **Fork-only** (strategy book): no upstream issue for this. The adapter not starting after a session resume is upstream code (`order_update_service` / resume path): not patched, issue draft pending the user's OK.
- **Data repair (acc4, 2026-11-27 ~16:25 IST)**: backup `db/openalgo.db.bak-bookrepair-20261127`; 14 orders replayed by a one-off script with the same rules (23 Nov: 4 NDS; 27 Nov: 6 VwapOptionSeller, 4 NDS); one 26 Nov SENSEX order had no fill. Every other tag in 14 days matched the ledger (RS/EBP, SENSEX included). Positions now -2,557.75, no carried-valuation rows.
- **Verified on**: `test_strategy_book_reconcile.py` 9 pass, attribution + prune tests 48 pass; on acc4 against a copy of the pre-repair db the pass replayed the same 14 orders with a result identical to the manual repair, and a second pass replayed 0. **Deployed** acc4 2026-11-29 (`4266ba764`); acc3/acc5 on their next start-up.

## 2026-11-22 - Upstream sync: origin/main 2.0.3.5 merged into fork main (`2dd3a59b4`, deployed to acc4, acc3, acc5, acc1)

- **Files**: merge of `origin/main` (`c8b2896ca`, 153 commits since `2b52f4661`) into `main`. Hand-resolved: `broker/kotak/mapping/margin_data.py`, `frontend/src/pages/PnLTracker.tsx` (+ test), `frontend/src/config/navigation.ts`; added `database/latency_groups.py` (`PNL_HISTORY` endpoint), `frontend/package.json` (`lightweight-charts`), `frontend/src/pages/PnLTrackerBasis.test.tsx`; `frontend/dist` rebuilt.
- **Conflicts**: 5 files conflicted as whole-file only because our blobs had CRLF and upstream's LF (`kotak/mapping/order_data.py`, `zerodha_websocket.py`, `auth_db.py`, `latency_monitor.py`, `margin_data.py`); a three-way `git merge-file` on LF-normalised versions merged four cleanly. `margin_data.py`: took upstream's `ordMrgn` handling (it replaces our `ordMrgn`-over-`reqdMrgn` patch; a missing `ordMrgn` is now an error, not a fallback to `reqdMrgn`). `PnLTracker.tsx`: upstream moved the chart to `openalgo-charts`; kept our P&L | M2M basis switch on top of it and dropped the old theme re-init effect. `navigation.ts`: kept only `PieChart`.
- **Upstream now carries**: Kotak carried cash leg cost from Holdings `averagePrice`, average rounded to the row's `precision`, holdings matched on `exchangeIdentifier` (overlaps our carried-leg patches, review on acc3/acc4/acc5 Positions after deploy). openalgo SDK 2.0.5 -> 2.4.0 in `requirements-nginx.txt`.
- **Fork-only code kept**: eventlet #1421 `_real_threading` in `zerodha_websocket.py`/`kotak_adapter.py` (marker counts equal to `main`), INDIAVIX handling, P&L History.
- **New dependency**: `lightweight-charts` is used by our `components/pnl/*` charts but upstream removed it from `package.json`; re-added.
- **Verified on**: 859 broker/P&L/margin/holdings/latency tests pass locally (54 files); `tsc -b` clean; P&L tracker vitest 14 pass. Not run: full pytest (hangs in a zmq teardown on Windows), `test_position_read_failure.py` (upstream `KeyError: 'sahi'` at collection), one clock-dependent sandbox test.
- **Deployed**: acc4 2026-11-22 11:49-11:58 UTC (VM was stopped; started it, Cloud NAT egress 34.14.132.45 unchanged). Backup `db/backup_20261122_*_pre_2035/` (health, latency, logs, openalgo, sandbox, tradebook). SDK 2.4.0, certifi 2026.10.19, tornado 6.6.1 in the OpenAlgo venv; migrations OK; bundle `index-DrFGT7TU.js` served on acc4.skyshieldedge.com; no errors in the journal. New env name `TRADEBOOK_DATABASE_URL` is fork-only and defaults to `sqlite:///db/tradebook.db`, no `.env` edit. Bot venv left on SDK 2.0.5. Sanity 48 passed / 2 warnings (no bar cache, Sunday SPAN file) / 0 failed. acc3 and acc5 deployed the same way later the same day (backup `db/backup_20261122_*_pre_2035`, sanity 27 passed / 1 warning / 0 failed on both); acc1 last (disk 95%: removed disabled snap revisions and the apt cache, 0.7 GB free afterwards), sanity 18 passed / 8 warnings / 0 failed.
- **Login break found and fixed (SkyShieldAT `89d4e88`)**: upstream #2337 removed `/auth/broker-config` and makes the callback refuse any broker answer for a login not started on the server (`POST /auth/broker/login`, same browser, within 10 minutes). The bot's Selenium login opened `/broker/kotak/totp` and Kite's connect page directly, so a fresh login would have been refused (acc1's sanity failed on it; acc3/4/5 passed only because their sessions were still live). The bot now starts the login first. Proved on acc4, acc3 and acc5 by ending the broker session, power-cycling the VM and letting the bot's own boot login run: start login -> Kotak TOTP -> dashboard -> sanity green. Zerodha path: start login answered `/dashboard` (live session) on acc1, the Kite OAuth leg itself was not exercised.

## 2026-11-17 - P&L Tracker curve (P&L basis): a carried Kotak leg exited today ends on the strategy book's realized P&L

- **Files**: `services/pnl_tracker_m2m.py` (`strategy_book_pnl`), `test/test_pnl_tracker_m2m.py`
- **Problem**: acc4 (Kotak) AlgoMirror P&L Plot ended at 27 while the Positions page showed 3,246.75, on expiry day after four carried 17-Nov legs were exited. The 2026-10-27 patch fixed flat carried rows on Positions (and in AlgoMirror's `position_cost_basis.py`), but the curve's `strategy_book_pnl` still skipped every row with quantity 0, so those legs kept Kotak's day-slice P&L.
- **Fix**: a flagged flat row takes the sum of `today_realized_pnl` over its strategy-book slices (row present, no mismatch, at least one slice, every slice attributed), same rule as `applyCostBasis`. Other flat rows keep the broker's figure.
- **Fork-only** (P&L Tracker M2M subsystem): no upstream issue.
- **Verified on**: `test_pnl_tracker_m2m.py` 32 pass locally. Commit `e243bba72`, deployed to acc4 only 2026-11-17 15:50 IST (sanity 48 passed / 1 warning / 0 failed). acc3/acc5 have F&O off; acc1 is Zerodha (rows never flagged).

## 2026-11-19 - P&L curve (equity): a lagging price source no longer ends the curve before today

- **Files**: `services/pnl_history_service.py` (`get_pnl_curve`: calendar extended through today, `notes.prices_end`), `test/test_pnl_curve_service.py`. AlgoMirror `38dbc5e` (filler + note display).
- **Problem**: acc3 (also acc5, acc1) read daily closes only from the shared price store (`PNL_HISTORY_FALLBACK_FIRST=1`). The store stopped at 2026-11-17 for two days, so the curve's calendar (taken from the same NIFTY bars) ended on the 17th and the Analysis page showed 2,792 instead of about 5,800 (Equity Breakout +8,905, RS rotation -3,102 at the 19th's close). The 11-17 patch below never ran because it needs the curve's last date to be today.
- **Why the store lagged** (AlgoMirror, not OpenAlgo): the evening filler topped a symbol up only to the last day a page had asked for; nobody opened a page on the 18th, so the 15:45 run found no work and finished in one second. Its summary line was also lost to a logging error (a dict as the only logging argument). The 17th's value was a provisional close (GABRIEL 1503.0, final 1498.9) that nothing corrected.
- **Fix here**: when the range reaches today and the source's last index bar is earlier, the weekdays after it up to today stay in the calendar, so `_price_today` prices today from a live quote; if a finished day is missing, `notes.prices_end` names the last day with a bar (AlgoMirror shows a toast). **Fix in AlgoMirror 38dbc5e**: top-ups run to today for any symbol asked about in the last 5 days, the summary line is logged properly (warning when a run has errors), the page shows the note.
- **Data repair**: acc1 `algomirror.db` backed up to `/var/tmp/algomirror-bak-20261119/`, filler run by hand (`fill_prices.py --now`): 20 symbols ok, 18th and 19th stored, the 17th corrected.
- **Still open**: a store nobody asks about for more than 5 days still lags until a page asks again; there is no alert when a fill stores nothing (AlgoMirror has no Telegram channel); the strategy book's entry price for WELSPUNLIV on acc3 (167.87 against Kotak's 256.17) is wrong and feeds the Open Positions table.
- **Fork-only** (P&L Curve subsystem): no upstream issue.
- **Verified on**: 87 OpenAlgo tests, 27 AlgoMirror tests; live `/pnl/curve` after the store refill ends 2026-11-19 on acc1, acc3, acc4, acc5 (last-day unrealized: acc3 5,803 = EBP 8,905 + RS -3,102; acc4 13,452; acc5 9,365; acc1 2,523). **Deployed 2026-11-19 evening** at `93b1d9496` to acc4, acc3, acc5 (sanity 47/27/27 passed, 0 failed) and acc1 (no sanity: bot disabled); AlgoMirror `38dbc5e` copied to acc1 (files, not git: its working tree is the committed content of later commits, HEAD still `989a6de`; backups in `/var/tmp/algomirror-bak-20261119/`).
- **Found while checking**: acc3's strategy book holds stale legs never closed (EBP WELSPUNLIV 808 @167.87 since 2026-08-17 beside the real RS 332 @256.12, PTCIL, WELCORP -58, expired option legs from Sep/Oct), so the Open Positions table attributes the 332 to the stale leg. Not repaired. The acc1 AlgoMirror git config line `core.filemode` was overwritten by a mistyped diagnostic and restored to `true`.

## 2026-11-26 - acc1 and acc2 ledgers served again by read-only archives (acc1 on acc4, acc2 on acc5)

- **Files**: no OpenAlgo source change. acc4: `/var/python/openalgo-archive-acc1/openalgo/` + `openalgo-archive-acc1.service` (127.0.0.1:5001). acc5: `/var/python/openalgo-archive-acc2/openalgo/` + `openalgo-archive-acc2.service` (10.160.0.9:5002, ufw allows only acc4 10.160.0.8). Code = `git archive HEAD` of each host's own checkout, shares the host's venv. Data from the backups `acc1-20261126/acc1bk.tgz` and `acc2-20261116/acc2arch.tgz`; acc2's db brought to the current schema with `upgrade/migrate_all.py` (37 ok; without it `sm_strategy_run.broker_account` errors every few seconds). AlgoMirror accounts `arsalan` (1) and `iram` (2) re-activated with those host_urls (db backup `/var/tmp/algomirror.db.pre-acc2-on-acc5-202611261619` on acc4).
- **Problem**: acc1's VM (which also ran the acc2 archive) was deleted on 2026-11-26, so the combined P&L curve dropped both accounts.
- **Fix**: same neutralization as the 2026-11-16 archive (broker keys `ARCHIVE_NO_BROKER`, dummy `auth` row, Telegram/WhatsApp off, sessions and `pnl_daily_capture` job removed). New: `WEBSOCKET_PROXY_MODE=external` (no websocket proxy subprocess, no WS/ZMQ ports, about 140 MB less) and unit limits `MemoryHigh=600M`, `MemoryMax=800M`, `OOMScoreAdjust=1000`, `Nice=10`, `CPUQuota=50%` so the archive gives way to the trading services. A `MemoryHigh=300M` trial stalled in swap and never answered: the archive needs about 480 MB.
- **Ledger edits (same day, in the backups too)**: CYIENT exit of 2026-11-25 at 1152: acc1's 28 captured SELL fills (143 sh) tagged `EquityBreakoutPositional`; acc2 got one manual SELL 98 @ 1152.00 at 14:25 (`dedup_key manual:2026-11-25:NSE:CYIENT:SELL:98`, EBP). Originals kept as `*.tgz.orig` on acc4 and locally.
- **Limits**: acc2 shows only while acc5 is up (schedule 14:45-16:15 IST or started by hand); otherwise the combined page reports it as failed. acc4 has about 600-700 MB available with the archive running (e2-small).
- **Fork-only** (P&L History subsystem): no upstream issue.
- **Verified on**: via AlgoMirror's own fetchers: acc1 total realized -177,176.49, open 0, curve 2026-05-05..11-26 142 days, no missing close/base; acc2 -422,345.79 (= 11-16 figure -427,494.39 + CYIENT +5,149), open 0, 142 days, no missing. Both CYIENT exits tagged EBP. acc4 skyshield/openalgo/algomirror/gateway active after.
- **Rollback**: `systemctl disable --now openalgo-archive-acc1` (acc4) / `openalgo-archive-acc2` (acc5), set AlgoMirror accounts 1 and 2 inactive.

## 2026-11-17 - P&L curve (equity): today's open lots are priced at the live quote, not yesterday's close

- **Files**: `services/pnl_history_service.py` (`_price_today`, called from `get_pnl_curve`), `test/test_pnl_curve_service.py` (3 tests)
- **Problem**: acc4 equity (EBP + RS rotation) showed a negative unrealized on P&L Analysis while Holdings showed about +9K. The curve reads one close per day and, for a day with no bar, carries the previous close forward (`_close_on`). Kotak daily history has no bar for today while the market trades, so today's open lots were valued at yesterday's close. Replayed on acc4's real ledger (5 open lots, ledger complete) with the bot's daily closes: +9,042 with 17-Nov's close, -372 without it.
- **Fix**: when the range ends today, every instrument still held is priced at its live quote while the market trades; once it is shut only an instrument with no bar for today is (quotes are not trusted after hours, so the bar wins). A quote that cannot be read keeps the old carried-forward close.
- **Not covered**: whether Kotak's intraday quotes are accurate is still the open item of 2026-10-24 (`TODO.md`). The curve's earlier days still use daily bars.
- **Fork-only** (P&L Curve subsystem): no upstream issue.
- **Verified on**: 86 tests pass (`test_pnl_curve_service`, `test_pnl_curve`, `test_pnl_unrealized_pricing`, `test_pnl_history_fallback`, `test_pnl_tracker_m2m`). Deployed 2026-11-17 (`aa9b2090a`) to acc4, acc3, acc5; on acc3/acc5/acc1 it only takes effect with the 2026-11-19 calendar fix above.

## 2026-11-16 - acc2 archived: ledger served by a read-only OpenAlgo copy on the acc1 VM

- **Files**: no OpenAlgo source change. New on acc1: `/var/python/openalgo-archive-acc2/openalgo/` (code from `09708cf8d` via `git archive`, acc2's `db/openalgo.db` + `db/tradebook.db` copied with the SQLite backup API, acc2's `.env` with ports changed), `/etc/systemd/system/openalgo-archive-acc2.service` (127.0.0.1:5001, eventlet, `MemoryMax=700M`, starts with acc1, shares acc1's venv). AlgoMirror's acc2 account `host_url` is now `http://127.0.0.1:5001` (DB backup `/var/tmp/algomirror-bak-20261113/algomirror.db.pre-acc2-archive`).
- **Problem**: acc2's Zerodha API subscription was cancelled and its VM was to be deleted, but the combined P&L pages call every account's OpenAlgo, so the page reported "Could not fetch data for: iram" and left acc2 out of the totals.
- **Fix**: the combined pages need no code change; acc2 is just another OpenAlgo host, and its copy values lots from the shared AlgoMirror price store (`PNL_HISTORY_FALLBACK_*`, same key as acc1). The copy cannot reach a broker or message anyone: `BROKER_API_KEY/SECRET` replaced with `ARCHIVE_NO_BROKER`, the `auth` row replaced with a dummy token (OpenAlgo needs one `auth` row to accept the API key), Telegram bot and WhatsApp deactivated with the token cleared, saved sessions and the `pnl_daily_capture` job removed, WebSocket/ZMQ on 127.0.0.1 ports 8766/5556. Ports 5001/8766/5556 must stay free on acc1.
- **Data repair done with it**: LTIM, SGLTL, SMLISUZU and HEG closes loaded once into the store from NSE's public daily files for the days held (the broker master contract no longer knows them); TATASTLBSL (merged into Tata Steel 15:1, stale 2021 lot with no ledger conversion) is left unpriced and noted in `price_symbols`.
- **Rollback / safety**: GCP snapshot `iram-skyshield-final-20261116` (deleted later the same day by decision), local copy `C:/Users/Arsalan/SkyShieldBackups/acc2-20261116/acc2arch.tgz` (both DBs + `.env`). The acc2 VM and its static IP were deleted 2026-11-16.
- **Fork-only** (P&L History subsystem): no upstream issue.
- **Verified on**: acc2's own API vs the archive for the same ledger: 3,580 fills, 1,422 closed trades identical on every shared field, `total_realized_pnl` -427,494.39 (2026-01-01 to 2026-11-16) and -206,140.14 (from 2026-05-05), daily series and counts equal; only the newer `mode` field differs. Combined analysis over all five accounts returns no failed accounts for both ranges; the archive curve from 2026-05-05 has 134 days, no `missing_close`, no `missing_base`.
- **Not automated**: Cloudflare DNS and nginx for `acc2.skyshieldedge.com`, and the Kite API app: see `Algomirror/TODO.md`.

## 2026-11-13 - P&L curve: a daily close is asked only for the days a position was held

- **Files**: `services/pnl_curve.py` (`closes_needed_spans`, `symbols_needing_closes` now a wrapper), `services/pnl_history_service.py` (`get_pnl_curve`, `_prefetch_closes`, `_span_range`), `test/test_pnl_curve.py` (+2), `test/test_pnl_history_fallback.py` (19 cases)
- **Problem**: the curve asked every instrument for the whole range (2025-04-01 to today), 456 symbols on acc1, though a closed position needs prices only for the days it was open. That made each cold load about 30 minutes and, once the fallback is a stored price table, would have stored and re-fetched far more than needed.
- **Fix**: `closes_needed_spans` returns, per instrument, the first and last day it is held at a close; `get_pnl_curve` asks for exactly that span plus 5 days before it (so a day without a bar can carry the last close forward). A closed position's span ends at its exit, so it is asked once and never again; only an open position reaches today. The earlier 2026-11-12 changes stay: per-instrument single flight and a 4-worker parallel prefetch (`PNL_CLOSES_WORKERS`). The boot-time warm-up (`pnl-prewarm.service`) was removed: it sent about 456 history calls to the live trading account at every boot. The fallback target becomes AlgoMirror's shared price store (`POST /prices/api/v1/history`, same body and shape), which never calls a broker; AlgoMirror fills it after 15:40 IST.
- **Fork-only** (P&L History subsystem): no upstream issue.
- **Verified on**: all `test/test_pnl*.py` 264 pass, ruff clean. Deployed to acc1 on 2026-11-13 (commit `09708cf8d`) with `PNL_HISTORY_FALLBACK_URL=https://trade.skyshieldedge.com/prices`, its own key, `PNL_HISTORY_FALLBACK_FIRST=1`. After the first backfill (126 wishes: 119 stored, 7 with no data) acc1's curve loads in 3 s. `pnl-prewarm.service` and its script were deleted from acc1. Also deployed 2026-11-14 to acc3 and acc5 (fast-forward 926e85510 to 09708cf8d, same URL and key, FIRST=1, service restarted). acc2 was archived instead (see 2026-11-16); acc4 is the source account, not pointed at the store.

---

## 2026-11-12 - P&L curve / unrealized: daily closes fall back to another OpenAlgo instance when the account's own broker has no history

- **Files**: `services/pnl_history_service.py` (`_fallback_daily_closes`, `_daily_closes`, `import os`, `get_httpx_client`), `test/test_pnl_history_fallback.py` (new, 18 cases)
- **Problem**: the Zerodha Kite Connect API subscription was cancelled for acc1 and acc2, so their broker returns no daily history. `/pnl/curve` and `/pnl/history` value open lots from the broker's daily closes on every call (nothing is stored), so those accounts' unrealized P&L and curve came back unvalued (`missing_close`) and AlgoMirror's combined Equity P&L Analysis read about 1 lakh too low (user, 2026-11-12).
- **Fix**: when the account's own `get_history` returns nothing (or raises), `_daily_closes` asks a fallback instance, `POST {PNL_HISTORY_FALLBACK_URL}/api/v1/history` with `PNL_HISTORY_FALLBACK_API_KEY`, 15 s timeout, shared httpx client. Opt-in: both env vars must be set, so every account without them behaves exactly as before. Daily prices are exchange data, so any broker's bars serve. A failing fallback returns `{}` (the existing `missing_close` note) and never raises; the key is never logged. Nothing is persisted (user, 2026-11-12: no stored history for now). **Measured on acc1**: a Kotak history call takes 1-2 s and a curve from 2025-04-01 needs 456 distinct equity symbols (counted on acc1's ledger; an earlier estimate of 120 was wrong), so a serial cold load is about 30 minutes against AlgoMirror's 30 s timeout. A request that times out keeps running on the server, and each client retry added another copy fetching the same symbols in the same order, so retries did not help (measured 2026-11-12 night: four 295 s attempts, no completion). So `_daily_closes` now keeps one in-memory entry per instrument (12 h, lost on restart) that serves any range inside it, fetches only the missing part (the whole span when the range starts earlier, the last 5 days when it ends later), and refreshes today's bar only once the market is shut. `PNL_HISTORY_FALLBACK_FIRST=1` skips the account's own (failing) broker so each symbol costs one call. While the market trades, today's curve point uses the cached bar (open lots are priced from live quotes then). Two further changes after that measurement: a per-instrument single-flight lock (`KeyedLocks`), so a retry waits for the fetch already in progress instead of repeating it, and `get_pnl_curve` prefetches all instruments through a shared 4-worker pool (`PNL_CLOSES_WORKERS`) before building the curve. acc1 warms the cache at every boot with `pnl-prewarm.service` (systemd, After the OpenAlgo unit, retries every 2 min until the broker login is done and the curve loads; script `/var/python/algomirror/prewarm_pnl_cache.py`; undo: `systemctl disable --now pnl-prewarm`). No cron.
- **Fork-only** (P&L History subsystem): no upstream issue.
- **Verified on**: `test/test_pnl_history_fallback.py` 15 pass; all `test/test_pnl*.py` + `test_kotak_positions_pnl.py` 186 pass; ruff check clean. **Deployed to acc1 only** (2026-11-12 after 15:40 IST): env `PNL_HISTORY_FALLBACK_URL` = acc4, `PNL_HISTORY_FALLBACK_API_KEY` = acc4's key (read from AlgoMirror's encrypted store by script, never printed; `.env` backup `.env.bak-20261112-fallback`), `PNL_HISTORY_FALLBACK_FIRST=1`. acc4 answers a history call (RELIANCE 9 bars). acc4 is up 08:00-16:15 IST, so the fallback and the pre-warm only work in that window. Same key sits in acc1's `.env` as in AlgoMirror's store on the same host.

---

## 2026-11-08 - P&L ledger: live / analyzer mode, and paper fills from the SkyShield client

- **Files**: `database/pnl_db.py` (`tradebook_fills.mode` + `_migrate_add_mode_column`, `MODES`), `services/pnl_history_service.py` (`mode` filter in `_parse_range_and_build_query`, FIFO run per mode in `get_pnl_history`, `mode` on closed trades and raw fills, `add_paper_fill`, row-level `mode` / `strategy` / `source` in `_persist_import_rows`), `restx_api/pnl_history.py` + `restx_api/pnl_history_schema.py` (`mode` query param on `/history` and `/trades`, new `POST /api/v1/pnl/paperfill`, optional `mode` CSV column), frontend `PnlFilterBar.tsx` / `usePnlFilters.ts` / `usePnlAnalysisData.ts` / `api/trading.ts` (Mode select: Live / Paper (analyzer) / Live + paper, `?mode=` in the URL), `test/test_pnl_mode.py`.
- **Problem**: acc1 now paper-trades acc4's signals (SkyShield client). Paper fills need to sit in the same reports as real ones, but always distinguishable, so live and paper results can be analysed apart later (user, 2026-11-07).
- **Fix**: every ledger row carries `mode` (`live` default; existing rows migrate to `live`). The client posts each paper fill to `POST /api/v1/pnl/paperfill` (API key only, not the broker session; ledger row only, nothing goes to the broker; idempotent on tradeid) as `mode = analyzer`, `source = paper`, with its strategy tag. Reports take `mode=live|analyzer|all`, default `live`, so every existing view and the equity curve are unchanged; `all` matches FIFO separately per mode, so a paper fill never closes a live lot. Paper-only reports show no open positions (those come from the live broker). OpenAlgo's own analyzer (sandbox) is not used on acc1: the free Kite key has no quotes and the sandbox refuses MARKET orders without an LTP.
- **Fork-only** (P&L History subsystem): no upstream issue.
- **Verified on**: `test/test_pnl_mode.py` 5 pass; all `test/test_pnl*.py` + `test_kotak_positions_pnl.py` 171 pass; frontend `tsc --noEmit` clean, `PnlAnalysis` / `PnLTracker` tests 9 pass, biome clean. Not yet deployed; `frontend/dist` to be rebuilt at deploy (`git add -f -A frontend/dist`).

## 2026-10-27 - Positions: a carried Kotak leg that was exited today shows its P&L from the strategy book, not Kotak's day slice

- **Files**: `frontend/src/lib/trading/strategyAttribution.ts` (`applyCostBasis`, `hasCarryForwardValuation`), `frontend/src/lib/trading/strategyAttribution.test.ts`
- **Problem**: after the expiry-day exits (ExpiryFade legs) and the NDS roll, the closed legs showed the wrong P&L and the total with them. Kotak's pnl for a leg carried from yesterday is `sell - buy` with the carried quantity at the previous settlement price (the flagged `carry_forward_valuation`), so once the leg is flat it reports only that day's move, not the result since entry. `applyCostBasis` skipped every row with quantity 0, so these rows kept the wrong figure (the 10-09 average fix only handled open legs).
- **Fix**: a flagged row that is flat now takes the sum of `today_realized_pnl` over its strategy-book slices (closing quantity x (exit - book average), i.e. measured from the real entry). Conditions: row present, no mismatch, at least one slice, every slice attributed; otherwise Kotak's figure stays. The row is marked `strategy_book`; average stays 0. `hasCarryForwardValuation` now counts closed rows, so the attribution is fetched when only closed flagged rows exist.
- **Also**: `Positions.tsx` marks the P&L cell of a row still on Kotak's carry valuation (`*` and a tooltip), so a figure the book could not correct is not read as the result since entry.
- **Not covered**: `frontend/dist` not rebuilt and nothing deployed. A leg whose close the book never saw (no slice) keeps Kotak's figure.
- **Upstream**: stacked on the carried-average work in draft PR #2202 (frontend only); fold into it when #2181 merges.
- **Verified on**: `strategyAttribution.test.ts` (36 pass), `tsc --noEmit` clean. AlgoMirror has the same fix (`app/utils/position_cost_basis.py`, 10 tests); full frontend suite 1,284 pass after `npm ci` (the 20 earlier failures were a stale openalgo-charts 2.6.0 install). Deployed 2026-10-28 15:41-15:55 IST to acc3, acc4, acc5 at fork main `1aabf17e3` (pull only, no restart; dist has 0 missing files, index assets served 200 on all three; SkyShieldAT sanity 0 failed: acc3 38 passed/2 warnings, acc4 and acc5 39 passed/1 warning). **Not deployed to acc1/acc2** (still `9a18d2825`): disks at 97%/99%, and Zerodha rows are never flagged, so the change does nothing there. **Lesson**: `frontend/dist/` is gitignored, so `git add -A frontend/dist` skips new hashed bundles - commit `e7d2b38a6` shipped an `index.html` pointing at missing assets (acc3 was broken for ~3 minutes after market close until `1aabf17e3` added them with `git add -f`). Always `git add -f -A frontend/dist` and check every asset in `index.html` is tracked.

## 2026-10-24 - P&L unrealized: open lots priced at the last daily close when the market is shut, not at a quote

- **Files**: `services/pnl_history_service.py` (`_market_is_open`, `_last_closes`, `_live_open_rows`), `test/test_pnl_unrealized_pricing.py` (new), `test/test_pnl_fifo.py` (pins the market open for the live-quote test)
- **Problem**: `/pnl/history` valued open holdings and positions from `get_multiquotes`. On the three Kotak accounts the quotes feed returned prices that were not the session's close on a Saturday (CYIENT 1387.9 against a real close of 1233.0; GABRIEL 1399.8 against 1370.7; its `open`, `high`, `low` were not Friday's either, only `prev_close` was). acc3's unrealized read +28,614 against +6,666 in the Kotak holdings; the Scrip and F&O views of AlgoMirror's P&L Analysis were off for the same reason. Zerodha's quotes were fine. The daily-history curve was already right on every account.
- **Fix**: the market is treated as open on a weekday from 09:15 to 15:30 IST. Open: live quotes, as before. Shut: each symbol's latest daily close on or before today from the broker's history (the price the broker's own app shows), falling back to the quote and then the broker row's own `ltp` when a symbol has no history. Each open row now carries `price_source` (`close`, `quote` or `broker`).
- **Not covered**: exchange holidays that fall on a weekday inside 09:15 to 15:30 are treated as open (quotes). Kotak's quotes have not yet been checked during market hours. Old holdings that are not in the ledger are still left out of the Equity curve's unrealized (a different matter, counted in `/pnl/history`'s total but not in the curve).
- **Not for upstream**: fork-only `/pnl/*` subsystem.
- **Verified on**: `test/test_pnl_unrealized_pricing.py` (10 tests) with the P&L test files (166 pass). Deployed 2026-10-24 evening to acc3, acc4, acc5, acc1, acc2 (fork main `9a18d2825`, bot stopped and restarted around each OpenAlgo restart; no DB or frontend change); SkyShieldAT sanity 0 failed on all five. Live check against Friday's close: acc3 +28,614 -> +6,691 (Kotak holdings +6,666), acc4 -9,219 -> -12,275 (holdings -12,303), acc5 -6,405 -> -8,529 (holdings -8,550), acc1 unchanged and equal to holdings. acc2 moved -494,527 -> -495,557 (holdings -495,099): its closes match TradingView, while its Zerodha holdings snapshot is the stale side (INDIAMART implied 1596.75 against a real close of 1572.80).

## 2026-10-22 - `GET /api/v1/pnl/intraday`: the P&L Tracker curve by API key, for AlgoMirror's P&L Plot

- **Files**: `services/pnl_intraday_service.py` (new), `restx_api/pnl_history.py`, `restx_api/pnl_history_schema.py`, `test/test_pnl_intraday_service.py`
- **Problem**: AlgoMirror's combined intraday P&L Plot rebuilt each account's curve with its own copy of the old upstream tracker (positionbook average as the carried cost, last 1-minute candle as the price, no tie to Positions), so its figure did not match the Positions page. OpenAlgo's tracker already has the right formula (`services/pnl_tracker_m2m.py`, last point = the Positions page's own figure) but is served only to a logged-in browser session, which AlgoMirror does not have.
- **Fix**: a fork-only route that returns the same curve for an API key (`basis=pnl|m2m`, default `pnl`), built from the account's tradebook and positionbook through `build_m2m_tracker_response`. When the builder cannot be exact it returns `data: null` (never a zero curve) so the caller falls back to its own calculation. No change to the tracker blueprint.
- **Not for upstream**: it sits beside the other fork-only `/pnl/*` routes.
- **Follow-up (same day, found by the first live check on acc4)**: the P&L basis ended on Kotak's own P&L for a carried leg, which is only today's move from yesterday's settlement (1,033.50), while the Positions page and the Kotak app showed 2,160.60, measured from the real entry prices in the strategy book. `services/pnl_tracker_m2m.py` now applies the same rule as the Positions page (`strategy_book_pnl`, a port of `applyCostBasis`) to the P&L basis, for the tracker page and the new route alike. The M2M basis was already right (1,033.50). Tests in `test_pnl_tracker_m2m.py`.
- **Verified on**: deployed 2026-10-22 evening to acc1-acc5 (`388395a5e`, then the follow-up `0dca900b7`); SkyShieldAT sanity 0 failed on all five; the P&L Tracker on acc4 (Kotak) ends on the Positions page figure (2,160.60) on the P&L basis and on 1,033.50 on the M2M basis, confirmed by the user. AlgoMirror `66dfebc` deployed the same evening; its plot calls this route.

---

## 2026-10-20 - P&L daily capture: 15:40 IST, an audit row and an alert when a run is skipped or fails

- **Files**: `services/pnl_capture_service.py`, `database/pnl_db.py` (status comment), `test/test_pnl_capture_run.py`, `docs/design/56-pnl-history/README.md`, `services/pnl_history_service.py` and `frontend/src/pages/TradeBook.tsx` (comments). **Upstream**: none (fork-only subsystem).
- **Problem**: 2026-10-08 never reached the ledger on acc1 and acc2 (12 and 10 SENSEX fills, net -4,370 and -5,111) and acc1 also missed 2026-10-07 until a manual run. The job exits quietly when there is no broker session or the token cannot be resolved, and that wrote no audit row and no alert, so a missed day looked the same as a job that never fired. It was found ten days later by comparing against Zerodha Console.
- **Fix**: the job now runs at 15:40 IST (after the 15:30 close) instead of 16:00. A run that stops before fetching writes a `skipped` row in `pnl_capture_runs` with the reason; a skipped, failed or crashed run sends a Telegram and WhatsApp broadcast (best effort, never raised). A market holiday stays silent. The missing 10-08 fills were repaired separately by importing the Console tradebook through the normal import (backups taken first).
- **Not covered**: a day on which the scheduler itself never fires (process down) still leaves no row; that needs a check outside this job.
- **Verified on**: `test/test_pnl_capture_run.py` (7 tests) with `test_pnl_dedup_key.py` and `test_pnl_history_csv_import.py` (25 pass). Deployed 2026-10-20 to acc3, acc4, acc5, acc1, acc2 (fork main af541d6c2); each service active after restart and its `pnl_daily_capture` job now shows cron 15:40 IST. The first real run is the 15:40 close on 2026-10-21; 2026-10-20 is a market holiday, so today's run is a silent skip.

## 2026-10-20 - Sync with upstream 2.0.2.9 (origin/main 2b52f4661)

- **Files**: `broker/kotak/database/master_contract_db.py`, `frontend/src/components/layout/Navbar.tsx`, `frontend/src/config/navigation.ts`, `frontend/src/pages/{Positions,TradeBook}.tsx`, `broker/groww/mapping/order_data.py`, `test/test_kotak_master_contract_guard.py`, `frontend/dist`.
- **Problem**: 59 upstream commits overlapped our fork in 5 files.
- **Fix**: Kotak: kept upstream's atomic `replace_symtoken_table` swap and re-added our `_ensure_synthetic_index_rows()` (INDIAVIX) after it; the upstream guard test now ignores that row. Navbar: our Reports dropdown uses `<Link>` (upstream removed `useNavigate`); `navItems` keep the Reports group and gain upstream's `collapseBelow`. Positions/TradeBook: kept our grouping/strategy code, added upstream `ChartSymbolLink`/`EmptyState`. Groww order_data: taken from upstream (unused broker). `frontend/dist` rebuilt. Upstream's Kotak unique-`ig` fix (#2178) now matches our earlier copy of it; Zerodha status map (#2185) taken as is.
- **Verified on**: local build and 4 Kotak/Zerodha test files (26 pass); deployed 2026-10-20 to acc3, acc4, acc5, acc1, acc2 (fork main 27efd301e; DB backups in db/backup_pre_2029_20261020; services active, no tracebacks, served bundle index-iw91JBm5.js matches; bot-venv openalgo SDK -> 2.0.5).

## 2026-10-16 - Old P&L History and P&L Curve pages retired; P&L Analysis is the one page

**Files:** `frontend/src/App.tsx` (routes), `config/navigation.ts` (menu), `hooks/usePageTitle.ts`,
`hooks/usePnlFilters.ts` (+ test; the tab state is gone), `pages/PnlHistory.tsx` and `pages/PnlCurve.tsx`
(deleted). **Upstream:** none (fork-only pages).

**What.** `/pnl` ("P&L Analysis") replaces both pages: `/pnl-history` and `/pnl-curve` redirect to it (the Flask
routes stay registered so a refresh on an old bookmark still reaches the app), and the Reports menu has the one entry.
Nothing server-side changed: `GET /api/v1/pnl/history`, `/pnl/curve`, `/pnl/trades` and the other `/pnl/*` endpoints
are used as before (AlgoMirror's P&L Analysis calls the same two). The CSV import stays on the Tradebook page.

**Why now.** The merged page was checked against Console month by month and used for a day; the old pages could
only drift from it (their realized numbers came from a different matcher before the 2026-10-15 engine change).

**Rollback.** `git revert` of this commit restores both pages and the menu entries.

---

## 2026-10-15 - P&L Analysis rebuilt as one page: summary, curve, strategies, calendar, breakdown

**Files:** `frontend/src/pages/PnlAnalysis.tsx` (rewritten), `frontend/src/components/pnl/*` (new: PnlSummary,
PnlCurvePanel, PnlStrategiesPanel, PnlCalendarPanel, PnlBreakdown, PnlBarChart, PnlScripBars),
`frontend/src/hooks/usePnlAnalysisData.ts`, `frontend/src/lib/pnlModel.ts`, `pnlBuckets.ts`, `pnlPalette.ts` (+ tests).
**Upstream:** none (fork-only page). The old `/pnl-history` and `/pnl-curve` pages are untouched and still work.

**Why.** The first version only put two pages under tabs, so the headline cards and strategies were stuck inside
the Curve tab, and the strategy chips and the Filters dialog were two separate switches (Untagged was missing from
the dialog, and the Strategies pane kept showing a strategy that had been filtered out).

**What.** `/pnl` is one page, one fetch (`/pnl/history` for every segment, plus `/pnl/curve` for Equity) and one
model (`buildPnlModel`): Filters (with applied tags), Summary (Net P&L split into realized and unrealized, max
drawdown, win days, profit factor, average win/loss, best/worst), Curve (cumulative lines with on-plot toggles,
drawdown pane, PNG, Alt+R), Strategies (chips and table, collapsible), Calendar (heat map, collapsible) and a
Breakdown with Day / Week / Month / Scrip views, each as bars or as a table with CSV export. The Strategies chips and
the Filters dialog's strategy list are one state (an inclusion list; empty means all); Untagged is a strategy
option. Equity unrealized is the open level at each day's close (Console's rule); other segments keep the broker's
live figure for the headline.

**Order.** Calendar first (as on Console), then Summary, Curve, Strategies and the Breakdown.

**Watermark.** The OpenAlgo watermark of the intraday P&L Tracker plot sits behind the curve, the day / week / month bars and the scrip bars, and is drawn into the downloaded curve PNG.

**Drawdown and exports.** The Max drawdown card is split in two: Max drawdown (depth, peak to trough, recovery) and Current drawdown (distance below the running peak on the last date, and how long ago the peak was). The curve's lower pane shows the current drawdown with the deepest drawdown so far as a dashed line. In the Breakdown, the export button saves a PNG of the plot (html2canvas-pro, as on the P&L Tracker) when Chart is selected and a CSV when Table is selected.

**Strategies pane and Alt+R.** The strategy filter is the Filters dialog only; the Strategies pane has no chips or All/None any more and lists whatever the dialog let through, with Realized, Unrealized and Current drawdown columns next to Net P&L and Max drawdown. Alt+R resets the plot scale only (not the filters or the line toggles).

**Known limits.** Exchange and product narrow the Scrip view only for Equity (NSE and BSE are one position). The
Scrip bars use the broker's live unrealized per symbol. Not yet browser-checked.

**Verified on:** type check, lint, 44 frontend tests (model, buckets, filters hook, a render test of the page).

---

## 2026-10-15 - P&L Analysis: the report and the curve under one filter bar

**Files:** `frontend/src/pages/PnlAnalysis.tsx` (new), `frontend/src/hooks/usePnlFilters.ts` (+ test),
`frontend/src/components/reports/PnlFilterBar.tsx` (new), `frontend/src/pages/PnlHistory.tsx` and `PnlCurve.tsx`
(an `embedded` prop; no behaviour change when used on their own), `frontend/src/App.tsx`, `config/navigation.ts`,
`blueprints/react_app.py`. **Upstream:** none (fork-only pages).

**What.** `/pnl` ("P&L Analysis") has one filter bar (Segment, P&L type, date range with presets, Fetch) and two
tabs, Report (the P&L History body) and Curve (the P&L Curve body). Segment and P&L type start with no selection and
Fetch stays disabled until both are chosen. Filters and the tab live in the URL query, so a refresh or a shared link
opens the same view; the range defaults to the last 30 days. Both tabs run on the same matching engine, so the same
filters give the same realized number. `/pnl-history` and `/pnl-curve` still work and are unchanged; the Reports
menu has a new "P&L Analysis" entry next to them while the page is reviewed.

**Filters above the tabs.** The Filters button (symbol, strategy, exchange, product) now sits above the Report / Curve tabs and narrows both. Report uses it as before. Curve: the realized-only lots (non-equity segments) are filtered client-side on all four; the equity curve passes the symbol to `GET /api/v1/pnl/curve` (`symbol_contains`, a pre-filter on the fills, applied before matching) and the strategy list narrows the selection. Exchange and product do not apply to the equity curve (NSE and BSE are one queue, and a product filter would split a position). Needs the endpoint change, so an OpenAlgo restart.

**Deliberately not done yet.** The Report's unrealized card still shows the broker's open positions at the live price;
the plan is to use the curve's last-day number for Equity (Console prices open lots at the close of the last trading
day of the range, verified on the May 2026 statement). The strategy chips stay on the Curve tab and the Report keeps
its Table Filters dialog; both are kept for now and reviewed after use.

**Verified on:** type check, lint, 4 hook tests. Browser check on acc1 after deploy.

---

## 2026-10-15 - P&L: Console's intraday-first matching, and opening lots outside the tradebook

**Files:** `utils/pnl_fifo.py` (`collapse_same_day`, used by `compute_realized_pnl` for equity),
`services/pnl_curve.py` (same helper; NSE and BSE share one queue and one price), `test/test_pnl_fifo.py`,
`test/test_pnl_curve.py`. **Upstream:** none (fork-only subsystem).

**Problem.** acc1 May 2026 equity realized: Console +79,681.32, P&L History -96,792.10. Two causes, found by
diffing Console's own P&L statement against the ledger per symbol (all other symbols matched to the rupee):

1. Shares that never appear in the tradebook (IPO allotments, ESOP, a bonus): the sale read as a short sale.
   IDEAFORGE (IPO 155, ESOP 904 + 562), IRFC (IPO 575), ZOMATO/ETERNAL (IPO 195), RPEL (bonus 6). Fixed in the
   data: `adjustments-UF2453-EQ.csv` (rows with trade id `ADJ-<symbol>-<n>`) imported on acc1 on 2026-10-15
   through the normal P&L History import; backup `db/tradebook.db.bak-20261015-pre-adjustments`. Costs are the
   ones Console's statements imply (IPO prices; ESOP lots from the May statement's IDEAFORGE-T buy value).
2. Console settles each day's round trip first: a day's buys and sells are matched against each other at the
   day's average prices, and only the leftover enters delivery FIFO. Time-order FIFO paired the 7 May FINCABLES
   sell with an older lot (-53.75 against Console's -2,073.35). Equity only; derivatives stay in plain time
   order, which is what reconciled F&O to Console to the paisa.

**Verified on:** the raw Console tradebook CSVs (broker tradebook/UF2453): May 2026 79,681.28 against Console
79,681.32; May 2025 -5,362 against -5,350 (screenshot). Tests: 3 new FIFO cases, one parity test (the curve and
`compute_realized_pnl` give the same realized total for the same fills). Not yet deployed: needs an OpenAlgo
restart, so after the close. Deploying changes P&L History equity figures for old months (the intended effect).

**Not done.** NIFTYBEES (3 shares) and KOKUYOCMLN have no confirmed lot; splits and bonuses on other symbols are
not adjusted (EASEMYTRIP, ADANIPOWER and others in the all-time comparison).

---

## 2026-10-14 - P&L Curve: daily realized + unrealized curve for equity

**Files:** `services/pnl_curve.py` (new, pure), `services/pnl_history_service.py` (`get_pnl_curve`, daily-close cache),
`restx_api/pnl_history.py` (`GET /api/v1/pnl/curve`), `restx_api/pnl_history_schema.py`, `frontend/src/lib/pnlCurve.ts`
(+ test), `frontend/src/api/trading.ts`, `frontend/src/pages/PnlCurve.tsx`, `test/test_pnl_curve.py`,
`test/test_pnl_curve_service.py` (new). **Upstream:** none (fork-only page and endpoint).

**Problem.** The curve was realized-only: a lot appeared on the day it was sold, so a position carried through a
drawdown showed nothing until it closed, and a lot bought before the range dragged its whole earlier gain into the
window.

**Fix.** Equity only. The ledger's fills are replayed by FIFO per day. Realized is booked on the day a lot is closed;
unrealized is the open lots at each day's close (broker daily history). Combined is their sum. Basis "range_start"
(default) values a lot carried into the range from the close before it, so a window holds only what was earned in it
and adjacent ranges add up; "actual_cost" uses the fill price, as the broker's report does. Strategy follows the entry
fill. Other segments keep the realized-only lots; Unrealized and Combined are disabled there.

**Follow-up, same day.** First run on acc1 showed WOCKPHARMA with a phantom open lot (+20,232 on a position that was sold, +174,551 untagged): the ledger holds a 2021 SELL 340 then BUY 340 the same day (an intraday short, product unknown on imports). Dropping an unmatched sell left that buy open at the front of the FIFO queue, so the 2026 sells consumed it and the 2026 buys stayed open. An unmatched sell now opens a short that the same-day buy covers; a short still open after its day (cash equity cannot be carried short) is reported and dropped. The combined view also draws Realized and Unrealized in their own panes above the drawdown.

**Basis, decided same day.** The page always uses actual cost (as Zerodha's report does), so month by month it ties to the broker. The "range_start" basis stays in the endpoint and `services/pnl_curve.py` (tested) but the page no longer offers it; the monthly table and every pane follow the strategy selection, so an excluded Untagged chip leaves its P&L out of the totals.

**UI round, same day (after the first review on acc1).** P&L type is a dropdown; the default range is the last 30 days; the warnings (sells with no earlier buy, no daily price) are one toast per fetch instead of a standing list; Net P&L leads the headline numbers with Realized and Unrealized shown separately; the per-strategy table is merged into a collapsible Strategies card; Total, strategies, Realized and Unrealized are one plot with on-plot toggles (drawdown stays its own pane); the chart downloads as a PNG; Alt+R resets selection, line toggles and zoom.

**Known limits.** No corporate-action adjustment (positions are exited before one today). A cash-equity sell with no
earlier buy in the ledger is reported and left out, not turned into a short. A symbol with no daily close is held at cost and
listed on the page. Trading days come from NIFTY's daily bars (weekdays when the broker returns none).

**Verified on:** local only (12 + 4 backend tests, 13 frontend cases). Check on acc1 against a known range after deploy.

---

## 2026-10-14 - P&L Curve: strategy selection drives every pane

**Files:** `frontend/src/pages/PnlCurve.tsx`, `frontend/src/lib/pnlCurve.test.ts`. **Upstream:** none (fork-only page).

**Problem.** Clicking a name in the legend only hid its line. The total, the drawdown pane, the headline statistics and
the three tables were always computed from every strategy, so a one-strategy view still showed all-strategy numbers.

**Fix.** A Strategies card above the panes (one chip per strategy, plus All and None) sets the selection. The total,
cumulative curve, drawdown, statistics and the monthly, day-wise and per-strategy tables are recomputed from the lots of
the selected strategies only; an excluded strategy leaves the chart. Filtering is client-side on the closed lots, so
FIFO matching is unchanged. The selection survives a refetch. The in-chart legend is gone (the card replaces it).

**Verified on:** local (13 vitest cases incl. two for the selection). Browser check on acc1 after deploy.

---

## 2026-10-14 - Tradebook: tag by order, and a Group by order view

**Files:** `services/pnl_history_service.py` (`set_trade_strategy`), `frontend/src/lib/tradeGroups.ts` +
`tradeGroups.test.ts` (new), `frontend/src/pages/TradeBook.tsx`, `frontend/src/api/trading.ts`,
`test/test_pnl_tag_by_order.py` (new), `upgrade/backfill_pnl_order_tags.py` (new, not in `MIGRATIONS`).
**Upstream:** none. P&L History and the per-fill tag are fork-only subsystems, so this is fixed here directly.

**Problem.** One order is filled by the exchange in many pieces and the broker returns each as its own trade, so
`tradebook_fills` holds one row per piece (a CYIENT buy on 2026-09-30 is 17 rows under one order id). The strategy tag
was set one row at a time, so tagging an order meant clicking every fill, and an order could end up part tagged
(ENGINERSIN 2026-09-01: three fills tagged, one not).

**Fix.** `PATCH /api/v1/pnl/trades/<id>/strategy` now sets the tag on every fill with the same order id and symbol and
returns them in `data.updated_ids`; a row with no order id still tags only itself. The Tradebook page has a Group by
order switch (off by default, so the table still matches the broker's own): one row per order with summed quantity,
weighted average price and the tag, expandable to the fills; the tag edit on a grouped row covers the whole order.
`upgrade/backfill_pnl_order_tags.py` copies an order's tag onto its untagged fills (report only without `--apply`;
`--apply` backs up `tradebook.db` into `db/backups/` first; an order carrying two different strategies is listed and
left alone). It is a data repair, so it is run by hand, never by an update.

**Verified on:** local only (3 backend tests, 7 frontend tests, the script against a scratch database). Not deployed.
After deploy, run the script without `--apply` on each VM and read the report before applying.

---

## 2026-10-09 - Positions page: real entry average for carried Kotak legs

**Files:** `frontend/src/lib/trading/strategyAttribution.ts` (`applyCostBasis`, `hasCarryForwardValuation`),
`frontend/src/pages/Positions.tsx` (feeds the live-price hook with the corrected rows, fetches attribution when a
flagged row exists, a tooltip on the average), `frontend/src/types/trading.ts` (`average_price_basis`),
`strategyAttribution.test.ts` (10 new cases). Frontend only: the Kotak adapter and upstream's `/positionbook` are
untouched. **Upstream:** the behaviour is in upstream code (broker/kotak/mapping/order_data.py): a leg carried over
from a previous day reports the previous settlement price as its "average" (issue marketcalls/openalgo#2061,
closed; its fix uses `upldPrc` where Kotak sends one, and it is 0.00 on our accounts). Kotak's other endpoints are all
current-day, so the cost basis of an overnight leg is not reachable through its API; nothing to patch in the adapter.

**Problem.** acc3 (Kotak) NDS BEAR_CALL carried overnight: the table showed NIFTY13OCT2622800CE -130 at 12.35 and
23000CE at 6.20 (the previous settlement), P&L -559 / -34.8%, against real entries of 59.85 and 22.65 (about +3,478
at the live prices). OpenAlgo's Positions page (flat table) and AlgoMirror both showed it; the by-strategy view was
already right because its slices come from the strategy book.

**Fix.** A row the adapter flags `average_price_basis = carry_forward_valuation` gets the strategy book's quantity-
weighted entry average, and P&L / percent are recomputed from it and the live price (plus what the strategies realized
today on the contract), only when the book fully explains the row: every open slice attributed, all on the broker's
side, adding up to the broker quantity, no mismatch. Any other row (no flag, closed, another broker, unexplained) is
returned as the same object. It runs before `useLivePrice`, which recomputes P&L from `average_price`. A flagged row
that cannot be corrected keeps Kotak's numbers with an asterisk and a tooltip saying what they are. **Verified on:**
unit tests (54 passing with the Positions and M2M page tests, tsc clean, `biome lint` clean for these files). **Deployed
2026-10-10 (Saturday) to acc3, acc1, acc2** at fork `main` `86e795fb7`, served bundle `index-DMyDnP-x.js`, no errors since the
restarts, bot sanity 60 / 61 / 61 passed with 0 failed; DB backups in `db/backup_20261010_pre_costbasis/`. Live data on acc3: the
BULL_PUT carried from Friday is flagged by Kotak with averages 15.45 / 7.75 (Friday's settlement) while the book has 33.05 / 14.50, same
quantities, so the page now shows the book's figures; acc1 / acc2 (Zerodha) rows carry no flag and are untouched. **CI note:** GitHub
Actions created no run for any push or pull request on the fork since 2026-10-08 19:22 UTC, so `frontend/dist` was built locally
(same `npm run build`) and committed as `86e795fb7`; this deploy also shipped the P&L Curve page and the earlier filters/popups commits.

---

## 2026-10-07 - Deployed: upstream-review fix rounds (no new patch)

**Files:** none new. Fork `main` `d2c2feca6` (`ad5825f5a` second review round, `eb8de94ea` types, CI dist bundle) is now on acc1, acc2, acc3
(previously `f5e77130a`). **Verified on:** all three VMs after the close, 2026-10-07 (service active, served bundle
`index-f5kuyd7I.js`, `/api/v1/pnl/attribution` empty POST = 400, no errors since the restart, bot sanity 0 failed). DB backups in
`db/backup_20261007_pre_reviewfixes/` on each VM.

---

## 2026-10-06 - P&L Tracker: P&L | M2M curve, per symbol and product

**Files:** `services/pnl_tracker_m2m.py` (new), `blueprints/pnltracker.py` (33 added lines, nothing removed: a hook
before the original computation), `test/test_pnl_tracker_m2m.py` (new), `frontend/src/pages/PnLTracker.tsx` (a
switch, labels, and the basis sent with the request), `PnLTracker.test.tsx` (new). **Upstream:** the bug is in upstream code. Issue
marketcalls/openalgo#2180 and PR #2181 (branch `fix/pnltracker-product-and-carried-exit` on the fork, cut from upstream
`main`; opened 2026-10-06, widened the same day to 5 commits, 23 files, +3,205 / -27: the per-product tracker curve, the
tracker P&L | M2M switch, `POST /api/v1/pnl/attribution` with docs, Positions grouping by strategy and the P&L | M2M
switch, and the Holdings strategy filter). The fork's hook leaves upstream's code intact as the fallback. **When #2181
merges** (all or in part): take upstream's versions on the next sync, then remove the fork's duplicates: the
`/attribution` route and `get_strategy_attribution` in the fork-only `restx_api/pnl_history.py` and
`services/pnl_history_service.py` (upstream's route has the same URL, so two routes would clash), and re-apply the fork's
extras that the PR does not carry: the Holdings T1/pledged columns and filters, the Positions search box, and the
fork-only strategy-legs API. If #2181 is closed unmerged, or only partly merged, the fork keeps the rest as is.

**Problem.** `get_pnl_data` keys positions and trades by `symbol_exchange` only, with no product. On acc1 on 2026-10-06
IronCondor's MIS trades and ExpiryFade's NRML exit on NIFTY06OCT2622350PE were mixed, and the exit-only SELL of a
position carried from the previous day was valued as a new short marked to the last price (+39) instead of closing the
carried long. The tracker showed 15,489.50 for a day whose fills total 9,834.50 (today's M2M is 10,887.50). For a
carried position closed today it also takes the broker's own `pnl`, which on Zerodha can carry a wrong cost (59.45
instead of the real fill 29.05 on that contract) and rebuilds the entry price from it.

**Fix.** `build_m2m_tracker_response` builds the curve per (symbol, exchange, product) on the chosen basis, as on the
Positions page: `pnl` (default; the broker's own figure, a carried position's cost taken from it so the curve ends on
the Positions P&L) or `m2m` (today's move). The M2M formula is the Positions page's (services/position_m2m.py): fills up to each minute, plus (overnight qty + net fills) x the minute's
close, minus overnight qty x the previous close. The last point is the Positions page's own figure for the same basis, so
"Current" here and "Total" there are the same number. The request carries `basis` (default `pnl`); the page has the same
"Today's M2M" switch as Positions and remembers it. It returns None, and upstream's original code runs, for anything it cannot do
exactly: an exchange with a price multiplier (MCX, CDS), an unreadable fill time, a missing previous close or candle
history, or a failed quotes call.

**Verified (2026-10-06).** 21 unit tests (the exact 22350PE case, two products on one contract, both bases, every
fallback) and 3 page tests. Replayed on acc1 with the real positions, tradebook, quotes and 1-minute candles: P&L basis
ends on 3,906.50 (the Positions P&L; low -4,797.00 at 09:15, peak 3,955.25 at 15:08) and M2M basis on 10,887.50 (the
Positions M2M; low 2,184 at 09:15, peak 10,936.25 at 15:08); 376 points each; the old chart also peaked at 15:08 and
bottomed at 09:15. NOT yet verified in the browser or deployed.

---

## 2026-10-06 - Positions: P&L | M2M switch (today's move, from fills and yesterday's close)

**Files:** `services/position_m2m.py` (new, pure), `services/pnl_history_service.py` (`_m2m_for_positions`, `include_m2m`),
`restx_api/pnl_history.py` + `pnl_history_schema.py` (`m2m` flag on `POST /api/v1/pnl/attribution`),
`test/test_position_m2m.py` + `test/test_strategy_attribution.py`, `frontend/src/lib/trading/strategyAttribution.ts`
(`applyM2m`, M2M basis in `groupByStrategy`), `frontend/src/pages/Positions.tsx`, `Positions.m2m.test.tsx`. **Upstream:**
fork-only, not for upstream; no upstream broker mapping is touched.

**Problem.** Positions shows the broker's `pnl`. On Zerodha that figure uses Kite's own carried cost for an overnight
position, which was wrong on acc1 for NIFTY06OCT2622350PE NRML on 2026-10-06 (carried at 59.45, IronCondor's same-day
MIS buy-back price, instead of the real fill 29.05): Kite P&L -11,544 against -5,616 from the fills. On Kotak the
broker's `pnl` for a carried leg is already the day's M2M (it values the leg at the previous settlement; the entry cost
is not reachable through Kotak's API). The P&L Tracker took the same Kite figure and also mixed IronCondor's MIS and
ExpiryFade's NRML trades on one contract (it keys positions by symbol, not symbol and product): it showed 15,489.50
for a day whose fills total 9,834.50.

**Fix.** `P&L` stays the broker's own number and the default. `M2M` is today's move only:
`(sell value - buy value, today) + end quantity x LTP - overnight quantity x previous close`, from today's tradebook
and the quotes' `prev_close`, computed in the fork-only endpoint so it works for any broker that gives both. The server
returns the price-independent part (`m2m_fixed`); the page adds the live LTP. A row it cannot compute (carried with no
previous close, no live price, or an exchange with a price multiplier: MCX, CDS) keeps the broker figure and is
counted in a notice; a failed fetch is reported, never turned into zeros. Strategy grouping under M2M gives a flat row
to the one strategy that traded it and splits an open row by quantity (the book does not record which part was
carried, so the per-strategy split of a shared row is an approximation; the row total is exact).

**Verified (2026-10-06, real data, read-only).** Computed M2M equals the broker's own figure to the paisa on every row:
acc1 Zerodha 6/6 rows against Kite's `m2m` (total 10,887.50), acc3 Kotak 6/6 rows against Kotak's `pnl` (total
7,211.75), including both carried NRML rows on each; the quotes' `prev_close` equalled the broker's own close on every
row. 50 backend and 34 frontend tests pass. NOT yet verified: in a browser, on a deployed VM.

**Next steps.** Deploy after 15:40 IST. Then the P&L Tracker: file the upstream issue (grouping by symbol only, and a
carried exit treated as a new short), then a logged fork patch to group by symbol and product and use the M2M basis.

---

## 2026-10-06 - Positions grouped by strategy, Holdings filtered by strategy (`/pnl/attribution`)

**Files:** `services/strategy_attribution.py` (new, pure), `services/pnl_history_service.py` (`get_strategy_attribution`),
`restx_api/pnl_history.py` + `pnl_history_schema.py` (`POST /api/v1/pnl/attribution`), `test/test_strategy_attribution.py`
(new), `frontend/src/lib/trading/strategyAttribution.ts` + test (new), `frontend/src/pages/Positions.tsx`,
`frontend/src/pages/Holdings.tsx`, `frontend/src/api/trading.ts`. **Upstream:** fork-only, not for upstream. Upstream's
`/positionbook` and `/holdings` responses are untouched; the two pages are upstream files with additive changes.

**Problem.** The broker nets positions per symbol and carries no strategy, so Positions and Holdings could not show
who owns what. The strategy book (`strategy_positions`, upstream) already keeps net quantity and average price per
(strategy, symbol, exchange, product) and never expires, unlike `strategy_order_tags` (30 days) and the
`tradebook_fills` ledger (16:00 capture), so it is the source, not the ledger.

**Fix.** One pure function decides attribution: each broker row becomes per-strategy slices (quantity, average price,
today's realized P&L) plus an `Unattributed` remainder, so slices never exceed the broker quantity. Strategies
hedging each other on one contract (A long 100, B short 40, broker net +60) keep their gross quantities when their
signed sum reconciles with the broker net. A book that disagrees with the broker (net on the other side, or larger)
is capped and flagged `mismatch` rather than being netted silently. A position the broker shows flat where
exactly one strategy has activity on that contract (a stale open leg in the book, or realized P&L today) names that
strategy as `leftover_owner`, and the realized P&L the slices do not explain goes to it instead of Unattributed; two
or more strategies stay ambiguous. Seen on acc1 2026-10-06: Kite valued ExpiryFade's carried NIFTY06OCT2622350PE
NRML buy at 59.45 (IronCondor's same-day MIS buy-back price on that contract) instead of the real fill 29.05, so
Kite's P&L was 5,928 below the fills; all ExpiryFade orders were tagged and booked in full. A manual exit on
22450PE left a stale IronCondor leg in the book. A flat leg that realized P&L today is a
zero-quantity slice so an intraday exit stays under its strategy. Holdings total = free + T1 + pledged and match
only CNC legs. The endpoint returns 503 when the book is unavailable (never "all unattributed"). Positions gets a
"Strategy" grouping (slice P&L = qty x (LTP - avg) + realized today; the leftover to broker P&L stays on
Unattributed so group totals equal the broker total; Close is hidden on slice rows because it closes the whole
position). Holdings gets a Strategy chip filter; rows and totals are recomputed from the strategy's share.

**Verified (local, 2026-10-06).** 34 attribution tests and 12 frontend tests pass; `tsc` clean; Positions test still
passes. NOT yet verified: against real `strategy_positions` on a VM (plan Phase 0), or in a browser.

**Next steps.** Phase 0 check of the book on each VM; Phase 3 manual assignment for Unattributed (overlay table);
then AlgoMirror reads this endpoint and drops `position_tags`.

---

## 2026-10-05 - Kotak: unique `ig` per order (fixed tag rejected every order after the first)

**Files:** `broker/kotak/mapping/transform_data.py`, `test/test_kotak_order_tag.py` (new). **Upstream:** issue #2177,
PR #2178 — **MERGED upstream 2026-10-06 as `caf19cea4`** (issue closed). Upstream's files are identical to ours, so
nothing to drop: the next upstream sync takes it as-is. PR branch `fix/kotak-unique-order-tag` deleted.

**Problem.** Upstream #2155 (in our 2026-10-04 sync) sends `ig="openalgo"` on every Kotak Place Order. Kotak treats
`ig` (echoed back as `GuiOrdId`) as a client order id and rejects a repeat with `Client Order Id Error Client
OrderID already exists`. On 2026-10-05 acc3 got its first order through (IronCondor's first wing) and every later
order was rejected: IronCondor's other legs and rollback, ExpiryFade's entry, NDS's exit and re-entry.

**Fix.** Each Place Order sends `<prefix>-<uuid4>`: `openalgo`, or a caller `order_tag` capped at 15 chars. Same
shape as the ids Kotak's own apps send (from acc3's order book: `W0BDV-<uuid4>`, `Basket_<uuid>_basket 1`, up to
52 chars). Modify Order unchanged (no `ig`).

**Verified.** All `test/test_kotak_*.py` pass (206, incl. 5 new). Live on acc3, 2026-10-05 ~21:53 IST: two Place
Orders back to back both accepted by Kotak (`stat: Ok`, two `nOrdNo`, distinct `openalgo-<uuid4>` GuiOrdIds); the
exchange then rejected both only because the market was closed. Deployed to acc3 only (Kotak); acc1/acc2 are Zerodha.

---

## 2026-10-04 - CI: Docker image jobs run only on marketcalls/openalgo

**File:** `.github/workflows/ci.yml` (`docker-build`, `docker-manifest`). **Upstream:** fork-only, not for upstream.
Upstream's workflow also runs on our fork. 27 of 29 jobs pass there, but the two Docker image jobs fail at "Login to
Docker Hub" (the secrets exist only upstream) and GitHub emails a failure on every push to the fork's `main`. Both jobs
now carry `github.repository == 'marketcalls/openalgo' &&`, so on the fork they are skipped. Note: CI also auto-commits
a Linux rebuild of `frontend/dist` to `main` (`chore: auto-build frontend dist [skip ci]`); pull it after each push.

---

## 2026-10-04 - Sync with upstream main (`ad2a3f505`, 239 commits) and move to a long-lived branch

**Branch:** merged `origin/main` into `upgrade-main-2026-09-27` -> `sync-2026-10-04`, which becomes the fork's `main`
(the branch the VMs deploy from; see TODO.md). **Upstream issue/PR:** n/a (sync).

**Impact check (skill Step 0).** 640 upstream files vs 68 of ours; 9 changed on both sides, 6 real conflicts.
Nothing changes the response shape of funds / holdings / margin / quotes / orderstatus / optionchain under eventlet.
Upstream's new `gthread` worker is opt-in (`OPENALGO_WORKER_CLASS`, commented out in `.sample.env`); the new
`BrokerBusyError` / 429 path is only reachable under gthread. One behaviour change that matters to SkyShieldAT:
**`placesmartorder` now refuses (instead of proceeding) when the position-book read fails** (Zerodha + Kotak,
`utils/position_read.py`). Dependencies: PyJWT, tornado, urllib3, openscript 0.5.0 -> 0.8.1 (no new packages);
one new migration (`migrate_historify_sequences.py`).

**Conflict resolutions** (each fork patch re-applied on the new upstream content, not a side pick):
- `broker/zerodha/streaming/zerodha_adapter.py`, `zerodha_websocket.py` (#1421): upstream's `a884cc475` routes the
  eventlet check through `utils.runtime` but still uses real OS threads for Timer/Event/Thread, which deadlocks
  `/api/v1/history` and `/expiry`. Kept our design (**real OS mutex for `self.lock` only**), adopted
  `_real_threading = _runtime.original("threading")` for the check.
- `broker/kotak/streaming/kotak_adapter.py`, `kotak_websocket.py` (Kotak counterpart of #1421): same change.
  Upstream's guard test (`test_gthread_foundation_runtime`) forbids `"eventlet" in sys.modules`, so these two
  failed it until converted. Real mutex for `self._lock` only; `_send_lock` stays eventlet.
- `broker/kotak/mapping/order_data.py`: kept our `_normalize_timestamp(...)` and took upstream's new `order_tag`.
- `database/auth_db.py`, `services/holdings_service.py`: line-ending-only whole-file conflicts, three-way merged on
  normalised text; our `*_no_cache` helpers (#1421) and holdings fields intact.
- `frontend/dist`: rebuilt from the merged source (`npm ci && npm run build`, no TS errors, fork features present).

**Verified.** Every line our fork added to the 68 changed files is present in the result (except the guards rewritten
above and an upstream typing import). Merged tree compiles. Full suite (excluding `test_openscript*`, package not
installed locally): 6,831 pass; 27 failed + 3 errors, of which 24 fail identically on pristine upstream `main`
(Windows/Python 3.14/async-plugin/installer-script environment) and the other 3 were the eventlet-guard
regressions above, now fixed (34 related tests pass).

**Deploy note.** Needs `uv pip install -r requirements-nginx.txt`, `migrate_all.py`, restart; no `.env` edit.
Keep `OPENALGO_WORKER_CLASS` unset (eventlet) - our patches assume it.

---

## 2026-10-01 — P&L History CSV import: Kotak "Transaction Statement" format

**Branch:** `upgrade-main-2026-09-27`.
**Upstream issue/PR:** none - fork-only subsystem (see the 2026-09-06 entry).
**Files:** `utils/kotak_statement.py` (new), `services/pnl_history_service.py`,
`restx_api/pnl_history.py`, `test/test_kotak_statement.py` (new).
**Verified:** a real statement (acc3 / Iqbal, 2026-07-01..09-30, 186 lines)
replayed against a stand-in for acc3's ledger (see below).

### Problem

The importer's column aliases only cover Zerodha Console and Kotak's raw API
field names (`trdsym`, `avgprc`). Kotak's back-office "Transaction Statement"
matched none of them: all 186 rows failed validation (no symbol, no price, and
`DD/MM/YYYY` dates that would have been stamped "now"). The statement also has
no trade/order id, labels every F&O row `NSEDERV` (SENSEX included), puts the
instrument in free text (`OPTIDXNIFTY     06OCT2026CE  22850.00`, `Cyient Ltd`)
and has one line per order at the average price, not per fill.

### Fix

- **Detection: by header, guarded by broker.** `is_kotak_statement()` recognises
  the file from its columns (`Security Name`, `Market Rate`, `Transaction Type`,
  `Trade Date`, `Trade Time`). `import_kotak_statement()` then requires the
  account's broker (from the API key) to be `kotak`, so a statement cannot be
  written into a Zerodha ledger (HTTP 400 with a clear message).
- `utils/kotak_statement.py`: F&O name -> OpenAlgo symbol
  (`NIFTY06OCT2622850CE`, exchange NFO; SENSEX/BANKEX -> BFO); equity company
  name -> symbol through the symbol master (names compared after normalising
  `LIMITED`/`LTD`/punctuation, exactly one match or the row is reported, never
  guessed); `DD/MM/YYYY` + `Trade Time` -> ISO. Only options are supported for
  F&O; futures and anything else are counted in `rejected_reasons`.
- **Days the daily capture already holds are skipped**
  (`skipped_covered_by_capture`). The statement has no ids and is order-level,
  the capture stores per-fill rows, so an overlapping day cannot be
  deduplicated and would double-count. Only days the capture never saw import.
- Rows have no tradeid, so the existing composite dedup key applies; re-uploading
  the same statement is a no-op.
- `import_trades_csv` is unchanged for Zerodha; the shared loop moved into
  `_persist_import_rows()`. The Zerodha response keys are unchanged.

### Verified (stand-in ledger: acc3's real capture days, 2026-09-10..10-01)

| Run | Result |
|---|---|
| First upload of both statements (186 lines) | 53 imported, 133 skipped as covered by capture, 0 invalid |
| Imported | equity: 21 Aug, 26 Aug, 31 Aug (x2), 1 Sep; F&O: 1,2,3,7,8,9 Sep (8 lines/day) |
| Same files again | 0 imported, 53 duplicates |

The imported equity rows use the same `symbol`/`exchange` as acc3's captured
rows (`WELCORP`/`NSE`, `CYIENT`/`NSE`), so the 21 Aug Welspun buy and 26 Aug
Cyient buy pair with the 15 Sep / 21 Sep sells already in the ledger (those
sells were previously read as unmatched shorts). 18 tests in
`test/test_kotak_statement.py`.

### Known limits

Statement lines are order-level (average price), so an imported day is coarser
than a captured one. Futures (`FUTIDX`/`FUTSTK`), currency and commodity lines
are not supported - no sample to verify against.

---

## 2026-10-01 — P&L ledger: dedup key was the bare Zerodha `tradeid`, which repeats across days

**Branch:** `upgrade-main-2026-09-27`.
**Upstream issue/PR:** none - fork-only subsystem (see the 2026-09-06 entry).
**Files:** `database/pnl_db.py`, `services/pnl_history_service.py`,
`services/pnl_capture_service.py`, `test/test_pnl_dedup_key.py` (new).
**Verified:** acc2 production log + a real Zerodha Console F&O CSV, replayed
against acc2's actual `tradebook_fills` rows in a scratch DB (see below).

### Problem

`make_dedup_key` used `tid:<tradeid>` and assumed a tradeid is unique on its
own. Zerodha's trade numbers are only unique per exchange per day. A real F&O
export (1,839 rows, Jan-Sep 2026) had five ids each shared by two different
fills months apart (1287080/1287081: 2026-01-22 and 2026-03-05; 401066/7/8:
2026-07-10 and 2026-07-16). Effects:

- **CSV import:** the session has autoflush off, so the clash was invisible
  until commit; `UNIQUE constraint failed: tradebook_fills.dedup_key` rolled
  the whole file back (HTTP 500, nothing imported). Seen on acc2, 2026-10-01.
- **Silent data loss (import and daily capture):** a fill whose id matched an
  already-stored older fill was skipped as a "duplicate" with no error.

### Fix

- `make_dedup_key`: tradeid key is now `tid:<YYYY-MM-DD>:<NSE|BSE>:<tradeid>`.
  `exchange_family()` folds NSE/NFO/CDS/NCO to `NSE` and BSE/BFO/BCD to `BSE`,
  so a Console F&O row (labelled NSE) and the capture job's row (NFO) still
  produce one key. No date available -> the old bare key.
- `fill_exists(session, key, tradeid, timestamp)`: current key, then the legacy
  bare key, but a legacy row only counts when it is from the same day.
- `_migrate_dedup_keys_add_trade_date()` (runs in `init_db()` at every start):
  rewrites legacy `tid:<id>` keys to the dated form. Idempotent; cannot collide
  (legacy keys are unique per id, the new key only adds date/family).
- Import and capture loops keep a `seen_keys` set, because rows added earlier
  in the same batch are invisible with autoflush off.
- Not changed: `parse_trade_timestamp` still dates an unparseable timestamp as
  "now" instead of skipping the row.

### Verified (scratch DB seeded with acc2's real 1,839 rows, real CSVs)

| Step | Before fix | After fix |
|---|---|---|
| F&O CSV (1,839 rows) | HTTP 500, 0 imported | 1,596 imported, 243 skipped (live-captured Sep rows) |
| EQ CSV (1,588 rows) | - | 0 imported, 1,588 skipped (already in) |
| Both files again | - | 0 imported (idempotent) |

Same result with the migration off (fallback lookup) and on (1,839 keys
rewritten, none left in legacy form). 11 new tests in
`test/test_pnl_dedup_key.py`; the existing P&L tests still pass (27 total).

### Deploy note

Needs a service restart (migration runs at startup). Back up `db/tradebook.db`
first. Rows previously skipped as false duplicates are not recovered
automatically: re-upload the Console CSV for the period and the missing fills
import.

---

## 2026-09-28 — Zerodha funds: also return Kite's `opening_balance` (`openingbalance`)

**File:** `broker/zerodha/api/funds.py` (`get_margin_data`), additive only.

**Problem:** `availablecash` is Kite's `live_balance`, which Kite reduces by only
the *cash share* of the margin in use — Zerodha takes margin 50:50 from cash and
collateral (and credits option premium to cash). So a caller cannot rebuild the
account's total or free margin from the five returned fields once positions are
open: `availablecash + collateral + utiliseddebits` double-counts the collateral
half. Seen live 2026-09-28 on acc1 with an overnight NRML iron fly open: that
formula gave total 9,66,741 / free 8,33,877 vs Kite's real 8,92,408 / 7,59,544.

**Fix:** add `openingbalance` = sum of `available.opening_balance` (equity +
commodity), which is static intraday. Then `total = openingbalance + collateral`
and `free = total - utiliseddebits` = Kite's "Available margin" exactly (verified
against the Funds page: 3,83,115.90 + 5,09,292 − 1,32,863.60 = 7,59,544). The
key is omitted, not zeroed, if Kite leaves `opening_balance` out.

**Consumer:** SkyShieldAT `utils.account_capital()` (09:15 capital plan and
entry-time sizing for IC re-entry / ExpiryEve), with a fallback to
`availablecash + collateral + utiliseddebits/2` when the field is absent.

**Upstream:** issue https://github.com/marketcalls/openalgo/issues/2137 (proposes availablecash = live_balance + this field; upstream's availablecash = net + debits - collateral already equals opening_balance, so the field alone adds little there). PR to follow if accepted.

---

## 2026-09-27 — Sync onto origin/main 2.0.2.6 (105 commits), branch `upgrade-main-2026-09-27`

Merged `origin/main` (`e78f2edee`, platform 2.0.2.4 -> 2.0.2.6: openalgo-charts
2.1.8 -> 2.5.0, OpenScript studies/strategies, chart alerts, agent module,
Zerodha MCX units, Kotak history/quotes fixes) into `upgrade-main-2026-09`.

**Impact check (Step 0):** Zerodha `funds.py` `availablecash` untouched upstream
(only an MCX unrealised-P&L multiplier); Zerodha MCX quantity conversion is a
no-op outside MCX (`_resolve_size` returns 1), so NFO orders/margin/positions
are unchanged. Kotak: quotes endpoint now gated on concurrency with 429 retry,
index feed subscribes by Kotak's index name, carried-forward positions valued
at cost. New deps in `requirements-nginx.txt`: `openscript==0.5.0`,
`litellm==1.99.0`, `agno==3.0.5`, `ddgs>=9.16.0`. New migration
`upgrade/migrate_alert_log.py`.

**Conflicts (7 source files):** 6 were whole-file conflicts caused only by
CRLF/LF differences between the two sides; a three-way merge with line endings
normalised merged 5 of them cleanly. Real resolutions:
- `broker/zerodha/api/funds.py` — upstream version + our `live_balance`
  availablecash patch (2026-08-23 entry) re-applied.
- `broker/kotak/streaming/kotak_adapter.py` — kept both module-level blocks:
  our eventlet `_real_threading` patch (Kotak #1421 counterpart) and upstream's
  new `_INDEX_NAMES` map.
- INDIAVIX names: our patch had `["INDIA VIX", "India VIX"]` in
  `broker/kotak/api/data.py`; upstream's new streaming copy has
  `["India VIX"]` and a test (`test_the_rest_map_and_the_feed_map_have_not_drifted`)
  that fails on any difference. Both maps now carry `["India VIX", "INDIA VIX"]`
  (upstream's spelling first, which is what the feed subscribes with; REST tries
  both). We observed "INDIA VIX" resolving where "India VIX" did not (2026-08);
  upstream observed the reverse for quotes — trying both covers either.
- `frontend/dist/` — 333 conflicted build artifacts discarded and rebuilt from
  the merged source (`npm run build`, bundle `index-BciZzTK_.js`).

**Verification:** every line our fork added (vs the merge-base) was checked for
presence in the merged result across all 11 files changed on both sides — none
lost except the deliberate INDIAVIX rewrite. Kotak + Zerodha broker tests:
368 passed after the INDIAVIX alignment (1 drift-test failure before it).

---

## 2026-09-21 — Fix: FIFO keyed on product left imported-then-captured
## holdings unmatched (MINDACORP / WELCORP)

**Branch:** `upgrade-main-2026-09` (direct fix, no sync involved).
**Upstream issue/PR:** none - fork-only subsystem (see 2026-09-06 entry).
**Verified in production:** row-level on acc1's `db/tradebook.db`, read-only.

### Problem

`utils/pnl_fifo.py::compute_realized_pnl` grouped fills by `(symbol,
product, exchange)`. A Console CSV import stores `product=None` (the export
has no product column) while the daily capture job stores the real product
(`CNC`/`MIS`/`NRML`). A holding bought before live capture began and sold
after it therefore split across two groups that never met:

- MINDACORP: 117 bought 2026-05-26 (import, `None`), 117 sold 2026-09-15
  (capture, `CNC`).
- WELCORP: 72 bought 2026-08-21 (import, `None`), 72 sold 2026-09-15
  (capture, `CNC`).

The sells were read as brand-new shorts (117 and 72 unmatched) and the buys
stayed open, so the P&L was never booked. Zerodha Console matches per symbol
regardless of product.

### Fix

`utils/pnl_fifo.py`: grouping key is now `(symbol, grouping_exchange)`;
product is no longer part of it. Each queued fill remembers its own product
and `RealizedLot` / `OpenPosition` report the entry fill's product. Equity
still merges NSE/BSE and F&O still keeps exchange in the key (2026-09-15
entry). Tests in `test/test_pnl_fifo.py`: import-`None` buy vs captured-`CNC`
sell matches, F&O MIS/NRML of one symbol matches, open positions keep their
own product, different symbols stay separate.

### Verified before shipping (old vs new matcher on acc1's live ledger)

| Range / segment | Old | New |
|---|---|---|
| F&O 09-01..09-20 | -4,145.25 | -4,145.25 (unchanged, equals Zerodha xlsx) |
| F&O 09-01..09-21 | -2,390.25 | -2,390.25 (unchanged) |
| Equity 09-01..09-20 | +20,698.75 | +35,409.36 |
| Equity 09-01..09-21 | +20,698.75 | +37,549.51 |

Only MINDACORP (0 -> +9,577.00) and WELCORP (0 -> +5,133.61) changed for
09-01..09-20; the further +2,140.15 through 09-21 is a holding sold on
09-21 (CYIENT). Open positions fall (equity 163 -> 138). The earlier
offline run of the real F&O CSV, which carries no product and so was
already matched per symbol, agreed with Zerodha's xlsx on all 42 symbols.

### Known limitation (unchanged)

Symbol format still differs between imported (`NIFTY2690823500PE`) and
captured (`NIFTY08SEP2623500PE`) F&O rows, so an F&O position spanning the
import/capture boundary still cannot match. Not affected by this change.

### Deploy note

Reads compute P&L on every request, so no data repair is needed - but the
running OpenAlgo service must be restarted (or the VM rebooted) to load the
new matcher.

---

## 2026-09-21 — P&L History CSV import: F&O rows stored with exchange NSE/BSE
## instead of NFO/BFO

**Branch:** `upgrade-main-2026-09` (direct fix, no sync involved).
**Upstream issue/PR:** none - fork-only subsystem (see 2026-09-06 entry).
**Verified in production:** read-only audit of acc1's `db/tradebook.db`:
6,133 imported F&O rows with `exchange='NSE'` (2020-07-06 to 2026-09-01) and
352 with `exchange='BSE'` (2024-07-12 to 2026-09-03); the 124 captured F&O
rows already carry `NFO`/`BFO`.

### Problem

Zerodha Console's tradebook export labels F&O rows with the underlying's
exchange (`NSE` for NIFTY, `BSE` for SENSEX) - same quirk as the 2026-09-14
segment entry. The importer stored that raw value, while the daily capture
job stores the broker feed's `NFO`/`BFO`. The P&L History Scrip-wise table
therefore showed `NSE`/`BSE` beside `NFO`/`BFO` inside one F&O segment view.
Cosmetic for totals: reports filter on the `segment` column (set from the
CSV's own segment field), not exchange, and every imported row for a given
contract shares one exchange, so FIFO grouping was unaffected. Verified on
the real F&O CSV: Sep 1-20 realized stays -4,145.25 before and after.

### Fix

- `database/pnl_db.py`: `normalize_fno_exchange(segment, exchange)` maps
  `NSE -> NFO` and `BSE -> BFO` for `segment == 'fno'` only; every other
  segment/exchange passes through (cash equity really is on NSE/BSE). Built
  from `utils.constants` like the existing segment map.
- `services/pnl_history_service.py::import_trades_csv`: stores
  `normalize_fno_exchange(segment, exchange)`. **`make_dedup_key` still
  receives the raw CSV exchange on purpose** - composite keys (rows without
  a tradeid) were hashed with NSE/BSE, so hashing the mapped value would make
  a re-upload of an already-imported CSV double-count. Checked end to end:
  importing the real F&O CSV twice into a scratch DB imports 133 then skips
  133.
- `test/test_pnl_history_csv_import.py`: three tests for the mapping.
- Not touched: symbol format (imported `NIFTY2690123900PE` vs captured
  `NIFTY01SEP2623900PE`) and the missing product on imported rows - the
  known import/capture-boundary limitation, to be handled with the equity
  product-key fix, not here.

### Data repair (per VM - back up `db/tradebook.db` first)

Re-uploading cannot fix existing rows (`import_trades_csv` skips rows it
already has). Audit first, then update only imported F&O rows:

```sql
SELECT segment, exchange, source, COUNT(*) FROM tradebook_fills
 WHERE segment='fno' GROUP BY 1,2,3;
UPDATE tradebook_fills SET exchange='NFO'
 WHERE source='import' AND segment='fno' AND exchange='NSE';
UPDATE tradebook_fills SET exchange='BFO'
 WHERE source='import' AND segment='fno' AND exchange='BSE';
```

`dedup_key` is a stored column and is not recomputed, so existing keys stay
valid.

---

## 2026-09-15 — Fix: equity FIFO split a cross-exchange position into
## phantom open positions; known limitation on corporate actions/off-market
## credits

**Branch:** `upgrade-main-2026-09`. Found continuing the F&O verification
below into the equity side, same account (`UF2453`), same offline
methodology.

### The bug (fixed)

`utils/pnl_fifo.py::compute_realized_pnl` grouped trades by `(symbol,
exchange, product)`. For cash equity this is wrong: NSE and BSE are the
same depository security under one ISIN, and it's routine to buy on one
and sell on the other in the same demat account. Splitting them into
separate FIFO queues produces phantom open positions and understated
realized loss. Confirmed via ISIN cross-check (`AMARAJABAT` =
`INE885A01032` on both the NSE-tagged and BSE-tagged rows) and a
systematic scan of the account's full equity tradebook: 80 symbols traded
across both exchanges, almost all with exact mirror-image per-exchange
nets - real, routine cross-exchange trading, not a data artifact.

**Fix:** grouping key is now `(symbol, product, grouping_exchange)`,
where `grouping_exchange` is `None` (merged) when `segment == "equity"`,
and the trade's real exchange otherwise. F&O stays segment-separated -
NFO and BFO are different contracts, not one fungible instrument, so
merging them would be wrong the way not-merging equity was. A
missing/`None` segment (pre-migration rows) also keeps exchange in the
key - the conservative default. `services/pnl_history_service.py` now
passes `segment` through to the trade dicts it hands to
`compute_realized_pnl`; `RealizedLot`/`OpenPosition` still report each
fill's own real exchange, not a merged placeholder. Tests:
`test/test_pnl_fifo.py`.

**Quantified impact** (dry run against `UF2453`'s full equity tradebook,
7,354 rows, offline, no VM involved): before the fix, 479 phantom open
positions and realized P&L of -135,294.50; after, 130 open positions and
realized P&L of -234,272.13 - ₹98,977.62 more realized loss than the
buggy grouping reported. Verified the fix is correct by checking which
symbols the corrected run leaves open against the account holder's actual
current holdings (MINDACORP, CAPLIPOINT, WELCORP, CYIENT, ENGINERSIN,
IDEAFORGE) - all 6 appear, and none of the wrongly-still-open symbols the
buggy version produced do.

### Known limitation (not fixed, deferred - same class as the F&O expiry
### gap above)

The corrected run still leaves 8 symbols open that are **not** real
current holdings (`ANTHEM`, `BILNCD2021`, `EASEMYTRIP`, `IRFC`, `RPEL`,
`TATASTEEL`, `TATASTLBSL`, `ZOMATO`). These are not a grouping bug -
they're real shares entering or multiplying in the demat through events
that never produce a tradebook row:

- **Off-market credits with no buy trade at all** - `IDEAFORGE` (ESOP
  exercise/IPO allotment, confirmed with the user: ~10,000 of ~10,085
  shares sold have no corresponding buy trade anywhere in the tradebook)
  and `ANTHEM` (single sell, zero buys). Zerodha's own Tax P&L engine
  knows the real acquisition cost internally; the tradebook export never
  carries it.
- **Bonus issues that double the sellable quantity** - `RPEL` (bought 6,
  sold 12, single exchange) and `EASEMYTRIP` (bought 1,206 on NSE, sold
  2,412 on BSE - a bonus *and* the cross-exchange case compounding on one
  symbol).
- **Symbol renames** - `ZOMATO` traded under the old ticker before the
  2025 rename to Eternal Ltd (`ETERNAL`, same ISIN `INE758T01015`); our
  tradebook rows use whichever ticker was live at trade time, so the two
  never join as one FIFO position. (This confirms the user's original
  hypothesis for the equity mismatch - just for `ZOMATO`, not for the
  `AMARAJABAT` case that triggered the investigation, which was
  cross-exchange, not a rename.)
- **Bond/NCD redemption** - `BILNCD2021`, a redeemed bond credit with no
  buy trade, same shape as the ESOP cases but not an equity corporate
  action per se.

Fixing this properly needs a corporate-actions/off-market-transfer data
source (splits, bonuses, ESOP/IPO allotments, renames, redemptions) -
nothing in the codebase has one today, same scope problem as the F&O
expiry-settlement gap below. Logged here rather than attempted, per this
project's "defer non-urgent findings" convention.

---

## 2026-09-14 — Verified: FIFO P&L logic is correct; known limitation on
## expiry settlements that never appear as a Tradebook row

**Not a patch** - a verification exercise plus one deferred, documented
limitation. Prompted by the user's real F&O CSV import (see the entry
below) not matching a Zerodha Tax P&L report they downloaded separately.

### What was checked

Reconstructed `utils/pnl_fifo.py::compute_realized_pnl` output entirely
offline against `tradebook-UF2453-FO (2020/2021/2022/2024/2025/2026).csv`
(no 2023 file - confirmed with the user: no F&O trading that year) and
compared the total to a real Zerodha Tax P&L export covering
2019-05-01 to 2026-09-14 (`Realized P&L: -467,125.25`, gross of
charges - Zerodha lists charges as a separate line item, never netted
into this figure, matching what the user wanted to compare against).

### Findings

1. **Our FIFO logic is correct.** Per-symbol reconciliation against
   Zerodha's own detail sheet (Buy Value/Sell Value/Open Quantity per
   contract) found 31 symbols, all from the 2024 CSV, each missing
   exactly one leg (the entry or the exit trade present, never both).
   Excluding those 31 symbols from both totals brought our FIFO result
   to within **Rs.90 on ~Rs.450,000 (0.02%)** of Zerodha's own number -
   confirming the matching logic itself, once given the same trades
   Zerodha used, produces the same answer.
2. **Root cause of the 31-symbol gap: not a broken export.** Checked
   against a screenshot of Zerodha Console's own Tradebook UI for the
   same 2024/F&O/full-year filter - it reports the identical row count
   (1,750) our CSV has, so the file isn't missing anything Zerodha's own
   UI would show either. Tracing one symbol
   (`MIDCPNIFTY2472212475PE`) confirmed the real shape: three SELL rows
   opening a short on its own 0DTE expiry day, no BUY row anywhere -
   Zerodha's Tax P&L nonetheless shows a Buy Value (implied cover price
   ~62.2, well above the ~32-60 it was sold at, matching the loss Tax
   P&L reports). This is an options position auto-squared-off/settled by
   the exchange at/near expiry - a real closing transaction that
   Zerodha's Tax P&L engine has visibility into (it can price it off the
   settlement price) but which never lands as a row in the regular
   Tradebook, cash-settled OTM expiries most commonly, ITM
   auto-square-offs sometimes too. **Re-downloading the CSV will not
   close this gap** - the data genuinely isn't in the Tradebook export at
   all, confirmed independently by the Console UI's own row count.
3. **Real limitation, deferred, not urgent to fix:** `PnlTrade` has no
   `expiry_date` column (see `database/pnl_db.py`) and neither the CSV
   import path nor the daily capture job (`services/pnl_capture_service.py`)
   has any source for exchange settlement prices - only broker-tradebook
   trades. Closing this gap for real would need a genuinely new data
   source (a settlement-price feed per contract/expiry) to synthesize the
   missing closing trade, not just a schema change - meaningfully more
   work than the CSV-column fixes done elsewhere in this file, and out of
   scope for what prompted this investigation. Logged here rather than
   attempted, per this project's "defer non-urgent findings" convention.
   A book with more contracts settling via exchange auto square-off
   (vs. manually exited by the trader) will see a larger gap between our
   FIFO number and Zerodha's own Tax P&L than this one did.

---

## 2026-09-14 — P&L History CSV import: F&O trades mis-tagged as equity segment

**Branch:** `upgrade-main-2026-09` (direct fix, no sync involved).
**Upstream issue/PR:** none - this whole subsystem is fork-only (see the
2026-09-06 entry below), never filed upstream.
**Verified in production:** confirmed the bug live on acc1 before fixing -
queried `db/tradebook.db` directly and found all 1,606 rows from a real
F&O tradebook CSV import tagged `segment='equity'`. Fix not yet deployed.

### Problem

`services/pnl_history_service.py::import_trades_csv` set
`segment=derive_segment(exchange)` - deriving segment purely from the raw
`exchange` column. Zerodha's real Console tradebook export sets
`exchange=NSE`/`BSE` for F&O rows too (the actual EQ/FO distinction lives
in a separate `segment` column the importer never read at all). Every
F&O row therefore imported as `segment='equity'` - no error, the trades
were just invisible under any F&O-filtered view and inflated the equity
count instead. Reported by the user as "no error, but no uploaded data
found" after importing a real F&O tradebook CSV on acc1.

### Fix

- `restx_api/pnl_history.py`: added `"segment"` to `_COLUMN_ALIASES` (reads
  the CSV's own segment column) and a `_SEGMENT_ALIASES` map translating
  Zerodha's raw codes (`EQ`, `FO`, confirmed against real files; `CD`,
  `COM`, `MF` inferred, unverified) to this app's `VALID_SEGMENTS`. An
  unrecognized or absent code is dropped rather than guessed, so the
  caller falls back to the exact previous behavior
  (`derive_segment(exchange)`) - this only ever *improves* on the old
  guess, never overrides it with something worse.
- `services/pnl_history_service.py`: `segment=row.get("segment") or
  derive_segment(exchange)` - CSV-provided segment wins when present.
- `test/test_pnl_history_csv_import.py` (new): regression test pinning the
  exact bug (an F&O row with `exchange=NSE` must map to `segment=fno`,
  not `equity`) plus the equity/missing-column/unrecognized-code cases.

### Data repair (acc1 only - the only account this CSV was imported on)

The 1,606 already-imported rows can't be fixed by re-uploading the same
CSV after this patch - `import_trades_csv` dedupes on `tradeid` and skips
rows that already exist rather than updating them. Repaired directly with
a one-time `UPDATE`, using a heuristic confirmed safe against both real
files: Zerodha F&O contract symbols always embed digits (`NIFTY2610625750PE`),
real equity trading symbols never do (`RELIANCE`, `ONESOURCE`) - so
`UPDATE tradebook_fills SET segment='fno' WHERE source='import' AND
segment='equity' AND symbol GLOB '*[0-9]*'` retags only the mistagged F&O
rows without touching the real equity import.

### Batch upload (separate, related change bundled in the same commit)

`frontend/src/pages/TradeBook.tsx`'s import dialog took one file at a
time. Since a broker typically exports equity and F&O as two separate
CSVs, changed the file input to `multiple` and upload sequentially (not
combined into one backend request) - `import_trades_csv` commits an
entire CSV as one transaction, so one bad row in a combined upload would
roll back every file, not just the offending one. Per-file failures are
isolated: successfully-imported files clear from the dialog, failed ones
stay selected for retry. No backend/API change needed - `POST
/api/v1/pnl/import` already only ever took one file.

---

## 2026-09-08 — acc3 sync onto origin/main tip, for Kotak historical data (12 commits)

**Branch:** `acc3-sync-2026-09-08` (from `main-sync-2026-09-05` @ `b9b0c15ccb`
to `origin/main` @ `f29d641b6`, 12 commits). Trigger: Kotak Neo shipped
historical-data support upstream (`44c488c25`) - acc3 needed it, acc1/acc2 are
untouched by this round (Zerodha-only commits in range are irrelevant to them
too; this was scoped to acc3 alone).

**Reconciliation, file by file** (6 real conflicts; every other conflicted
path was `frontend/dist/`'s content-hashed filenames re-renaming themselves,
resolved by deleting `dist/` wholesale and rebuilding fresh rather than
picking a side):

- **Kept wholesale (zero fork-only content beyond the previous sync itself):**
  none of the 6 real conflicts qualified - every one of them had a documented
  fork-only patch from the 2026-09-05 entry above, layered on top of the
  *previous* origin/main content at that sync. The mistake made mid-session
  and caught before deploy: checking `git log <old-merge-base>..<deployed-branch>
  -- <file>` (which only shows `509aff13c`, the old bulk-sync commit, for
  all 6 - looks like "nothing fork-specific here") instead of `git log
  <deployed-branch>..origin/main -- <file>` (which shows the *new* commits
  that actually justify a real per-file diff read). Taking `--theirs` on
  all 6 based on the wrong check dropped five real patches; caught when
  `npm run build` failed on `Holdings.tsx` referencing fields `trading.ts`
  no longer had, then confirmed against every other file by grepping for
  each patch's own marker.
- **Merged (real per-file reconciliation, patch content unchanged from
  2026-09-05, re-applied onto the new origin content):**
  - `broker/kotak/api/data.py` -- `44c488c25`/`0b9fc879e` touched it (Kotak
    historical data + HSM decode/SFeed streaming). Re-applied the INDIAVIX
    quotes-candidate order fix (`["INDIA VIX", "India VIX"]`) - unrelated to
    and not covered by `44c488c25`'s own INDIAVIX handling, which is scoped
    to the historical-data path only, not quotes.
  - `broker/kotak/database/master_contract_db.py` -- `0b9fc879e` touched it.
    Re-applied `_ensure_synthetic_index_rows()` (India VIX SymToken row,
    absent from Kotak's own instrument master).
  - `broker/kotak/streaming/kotak_websocket.py` + `kotak_adapter.py` --
    `0b9fc879e` touched both (the SFeed migration: new `sfeed_websocket.py`/
    `sfeed_protocol.py`/`kotak_feed_config.py`, HSM decode fix). Re-applied
    `_real_threading` (Kotak counterpart to upstream #1421) on both - this
    is the fix for the greenlet crash that wedged acc3 3x in one evening
    (2026-08-31 entry below); losing it silently on a routine sync would
    have been a severe regression.
  - `broker/zerodha/mapping/order_data.py` -- `122390cc5` touched it
    (tradebook `fill_timestamp` fix, unrelated to holdings). Re-applied
    `t1_quantity`/`pledged_quantity` on holdings and `_total_qty()` in
    `calculate_portfolio_statistics` (fix/holdings-pledge-t1-quantity) --
    acc3 doesn't run Zerodha, but this file is shared code that will reach
    acc1/acc2 whenever they next sync, so leaving it dropped here would
    have silently regressed both on their next routine update.
  - `frontend/src/types/trading.ts` -- `bb89272ee` touched it (added
    `GttLeg.triggered_order_id` for GTT order-book history). Re-added
    `Holding.t1_quantity`/`pledged_quantity`/`day_change`/`day_change_percent`
    and `PortfolioStats.totaldaypnl`/`totaldaypnlpercentage` alongside
    origin's new field, rather than losing them to a wholesale pick either
    way.
- **Verified:** `uv run pytest` (95 kotak/zerodha/upstox tests, all pass),
  `uv run ruff check broker/kotak/` (15 pre-existing upstream style findings,
  confirmed identical against origin/main's own unmodified content - not
  introduced by this merge), `npm run build` (clean after the trading.ts
  fix), grepped every patch's own marker in source and (for the frontend
  ones) in the rebuilt `dist/` bundle to confirm each landed.
- **Not carried this round:** the AlgoMirror date-range-preset filter chips
  (`frontend/src/lib/dateRangePresets.ts`, `DateRangePresets.tsx`,
  `PnlHistory.tsx`/`TradeBook.tsx` filter-row changes) sitting uncommitted on
  `upgrade-main-2026-09` (acc1's branch) - unrelated feature, deliberately
  excluded from this acc3-only sync branch.

---

## 2026-09-05 — Sync fork onto origin/main tip (2.0.2.1 -> past 2.0.2.2, ~324 commits)

**Branch:** `upgrade-main-2026-09` (from `main-sync-2026-08-23` @ `b46cd7243`
to `origin/main` @ `d043d8ebc`). Target was originally the literal 2.0.2.2 tag
(`ef1f6b9c2`) but that commit predates two of our own already-merged upstream
fixes (Kotak `funds()` cash-only, `05a137423`; Kotak `get_multiquotes` batch-25
+ isolation, `4152451bf`) -- pinning there would have regressed both on acc3.
Went to `origin/main` tip instead: both fixes are ancestors of it, correctly
credited to us, and there is no clean commit range that includes the new
Kotak fixes (#1971/#1973/#1985) without also crossing deeply-interleaved
`feat(agent)` commits, so stopping short of tip gains nothing. The new
`/agent` module ships with `trading_enabled=True` by default
(`26583156b`) -- left as shipped; SkyShieldAT/Python SDK remains the only
order-placing path, agent unused by policy.

**Reconciliation, file by file** (full fork-local footprint: 48 files vs the
merge-base with `origin/main`; method: direct `diff <(git show A:f) <(git show
B:f)` per file, never ambiguous range diffs after one gave a backwards read on
`order_api.py` mid-session and was caught before landing):

- **Kept wholesale (our fork, zero upstream commits touched them since we
  diverged):** `broker/zerodha/api/funds.py` (net-vs-live_balance formula --
  upstream never touched this file; earlier concern in-session that origin's
  formula might be "newer" was backwards), `broker/zerodha/streaming/
  zerodha_adapter.py` + `zerodha_websocket.py`, `broker/kotak/streaming/
  kotak_adapter.py`, `broker/kotak/mapping/margin_data.py`,
  `broker/zerodha/mapping/margin_data.py`, the 18-broker pledge/T1 table's
  untouched members, `frontend/src/pages/Holdings.tsx` + `Positions.tsx`,
  `frontend/src/types/trading.ts`, `docs/api/account-services/holdings.md`,
  `services/holdings_service.py`, test/script files, `utils/latency_monitor.py`.
- **Merged (real per-file reconciliation):**
  - `broker/kotak/api/data.py` -- origin/main tip already carries #1961's
    batch-25 + failed-sub-batch isolation in full (better than our
    in-progress uncommitted fold-in, which is now moot). Re-applied only the
    `INDIAVIX` case-sensitivity fix (`["INDIA VIX", "India VIX"]`) on top.
  - `broker/kotak/database/master_contract_db.py` -- took origin's
    credential-redaction logging fixes, re-applied our
    `_ensure_synthetic_index_rows()` (India VIX SymToken row) on top;
    origin doesn't have this fix at all.
  - `broker/kotak/streaming/kotak_websocket.py` -- took origin's redacted
    `cn_msg` connect-log line, re-applied our `_real_threading` lock patch
    (Kotak counterpart to #1421) on top.
  - `broker/zerodha/mapping/order_data.py` -- took origin's null-safety
    coercion sweep (`_to_float`/`_to_int`, LTP-not-discarded fix,
    `map_portfolio_data` None-handling; #1917/#1919), re-added
    `t1_quantity`/`pledged_quantity` to the transformed dict and to
    `calculate_portfolio_statistics`'s total-quantity sum (our own
    fix/holdings-pledge-t1-quantity, above -- origin drops these fields
    entirely and would have silently broken
    `strategies/fno/intraday/ironcondor/live/imaginary_collateral.py`'s pledge/T1 reads
    on acc1+acc2 had this been taken wholesale).
  - `frontend/src/hooks/useLivePrice.ts` -- took origin's new
    `day_change`/`day_change_percent` feature, re-added
    `t1_quantity`/`pledged_quantity` + a `totalQuantity()` helper so the
    live-price qty math (P&L weighting, zero-qty gating) covers the full
    held quantity, not just the free portion.
- **Regression caught post-deploy, fixed and filed upstream:** taking
  `broker/kotak/mapping/order_data.py` wholesale (see "Retired" below) dropped
  `average_price` from `transform_holdings_data()` -- verified
  `transform_positions_data` carefully in this same file and wrongly
  generalized that verification to the whole file, missing the OTHER function
  in it. Caught live on acc3 (Holdings page showing "-" for every Average
  Price). Fixed by re-adding `"average_price": round(float(holding.get(
  "averagePrice", 0.0)), 2)` -- Kotak's `/holdings` response carries this
  field directly, no LTP-style backfill needed. Re-verified every function's
  output keys in both `order_data.py` and `order_api.py` against the
  pre-upgrade fork afterward; this was the only dropped field in either file.
  Filed upstream: issue #2000, PR #2001 (fork commit `b9b0c15cc`).
- **Retired (superseded by a better upstream fix, not carried forward):**
  - `broker/kotak/api/funds.py`, `broker/kotak/api/order_api.py`,
    `broker/kotak/mapping/order_data.py` -- our local `_backfill_ltp`/
    realized-pnl/dedup/isinstance-guard patches (referencing our own filed
    issue #1970) are all present in a more complete form upstream now
    (#1971/#1973/#1985) -- verified by direct content read, not just diff
    stat. Took origin wholesale.
  - `websocket_proxy/server.py` and `app_integration.py` taken wholesale
    from origin (both heavily reworked, 680-line and 130-line diffs) --
    the WS proxy is now spawned as a genuine child **process**
    (`_spawn_websocket_subprocess`, upstream's own #1402/#1473/#1569 fix)
    rather than an in-process thread, and our fork's ZMQ
    SUB-binds/PUB-connects fix for the same out-of-process transition is
    already present natively upstream (now a documented CLAUDE.md
    invariant), confirming no functional loss there. `database/auth_db.py`'s
    `verify_api_key_no_cache`/`get_broker_name_no_cache`/
    `get_auth_token_no_cache` (our #1421 mitigation for a real OS thread
    touching the eventlet-patched `auth_cache` TTLCache) were first assumed
    retired for the same reason and dropped -- **wrong**: `broker/zerodha/
    streaming/zerodha_adapter.py` (kept wholesale, its own real OS thread
    per the streaming-is-exempt invariant) still imports
    `get_auth_token_no_cache` directly, caught only by running
    `uv run pytest` and seeing the import error. Re-added all three
    functions; `websocket_proxy/server.py` itself does not call them
    (origin's own version uses the regular cached `verify_api_key`/
    `get_broker_name`, fine for its own now-isolated process) -- the
    Zerodha streaming adapter is the sole remaining caller.
  - `frontend/src/config/navigation.ts` + `.test.ts` -- no SkyShieldAT-specific
    content on either side (confirmed by grep); our fork's copy was simply
    stale. Origin's version also fixes a real bug (`/strategybuilder` matching
    the `/strategy` nav tab via bare `startsWith`). Took origin wholesale.
- **Untouched, unused brokers** (aliceblue, angel, arrow, definedge, dhan,
  dhan_sandbox, flattrade, fyers, groww, iiflcapital, motilal, mstock, nubra,
  samco, tradesmart, upstox, zebu): SkyShieldAT runs Zerodha + Kotak only.
  `broker/dhan/*` in the repo is unrelated to `SkyShieldAT/strategies/
  delta_neutral_ironcondor/backtest/`'s own direct Dhan API scripts (no
  OpenAlgo broker-plugin dependency there). Took origin wholesale throughout,
  including brokers in the pledge/T1 table (motilal, mstock) -- inert for us
  either way.

---

## 2026-07-09 — Pledged/T1 holdings showing quantity=0

**Branch:** `fix/holdings-pledge-t1-quantity`
**Upstream issue:** _not yet filed_
**Upstream PR:** _not yet opened_
**Verified in production:** _not yet — pending live Zerodha (acc1) check_

### Problem

On the Holdings page, stocks pledged as collateral (or held T1/unsettled)
showed quantity `0` instead of the real holding. Root cause: most broker
holdings APIs split a position's quantity across multiple buckets (free,
T1/unsettled, pledged/collateral). OpenAlgo's per-broker `transform_holdings_data`
mappings only read the "free" bucket and silently dropped the others — a
fully-pledged holding (free qty = 0) rendered as 0 even though it was still
held. This was a platform-wide gap: every broker mapping checked had the
same pattern, not just Zerodha.

### Fix

Extended the unified holdings schema with two new fields, mirroring how
Zerodha's own Kite Console displays holdings (separate Qty / T1 Qty / Pledged
Qty columns):

- `t1_quantity` — shares bought but not yet T+1 settled
- `pledged_quantity` — shares pledged as margin collateral

Both default to `0` and are purely additive — existing `quantity` semantics
are unchanged for every broker (see per-broker notes below for the one
exception, Definedge, which already folded T1 into `quantity` and was left
as-is).

**Shared/common files:**
- `services/holdings_service.py` — `format_holdings_data()` rounds the two
  new fields alongside `pnl`/`pnlpercent`.
- `docs/api/account-services/holdings.md` — documents the two new response
  fields and notes which brokers populate them.
- `frontend/src/types/trading.ts` — `Holding` interface gets
  `t1_quantity?`/`pledged_quantity?`.
- `frontend/src/pages/Holdings.tsx` — two new table columns ("T1 Qty",
  "Pledged Qty") next to Quantity.

**Per-broker mapping fix (`broker/<name>/mapping/order_data.py`):**

| Broker | Fields added | Portfolio-value totals also fixed? | Notes |
|---|---|---|---|
| zerodha | `t1_quantity` (`t1_quantity`), `pledged_quantity` (`collateral_quantity`) | Yes | Reference implementation; live-verified pattern for all others. |
| angel | `t1quantity`, `collateralquantity` | No — Angel's stats come from broker-provided `totalholding` aggregate, already correct | |
| arrow | `t1Qty`, `collateralQty` + `brokerCollateralQty` | Yes | |
| aliceblue | `CollateralQty` threaded through `normalize_holding` → `pledged_quantity`; `t1_quantity` only shown when free qty > 0 (avoids double-count with existing Holdqty/HUqty fallback) | Yes | |
| definedge | `pledged_quantity` (`collateral_qty` + `broker_collateral_qty`) only — T1 was already folded into `quantity` via existing `dp_qty + t1_qty` sum | Yes (added collateral to value sum) | No `t1_quantity` field added — would double-count against existing `quantity`. |
| dhan / dhan_sandbox | `t1Qty`, `collateralQty` | No | Dhan's `totalQty` may already be a broker-computed grand total — **unverified**; new fields added as informational breakdown only, existing `quantity` left untouched to avoid a possible regression. |
| flattrade | `btstqty` → `t1_quantity`, `brkcolqty` → `pledged_quantity` | No — existing valuation formula already includes these | |
| upstox | `t1_quantity`, `collateral_quantity` | Yes | |
| zebu | `btstqty` → `t1_quantity`, `brkcolqty` → `pledged_quantity` | No — existing valuation formula already includes these | |
| groww | `t1_quantity`, `pledge_quantity` | No (not verified) | |
| iiflcapital | `t1Quantity`/`t1Qty`, `collateralQuantity`/`collateralQty` | No (not verified) | Existing `_resolve_holding_quantity` fallback chain left untouched. |
| motilal | `btstquantity` → `t1_quantity`, `collateralquantity` → `pledged_quantity` | No (not verified) | |
| mstock | `t1quantity`, `collateralquantity` | No (not verified) | |
| tradesmart | `btstqty` → `t1_quantity`, `brkcolqty` → `pledged_quantity` | No — existing valuation formula already includes these | |
| samco | `collateralQuantity` → `pledged_quantity` only (no T1 field documented) | No — stats use broker-provided `portfolioValue` aggregate | |
| fyers | `qty_t1` → `t1_quantity`, `collateralQuantity` → `pledged_quantity` | No | **Medium confidence** — field names from SDK JSON tags, not a rendered official doc page. Verify against a live response. |
| nubra | `t1_qty` → `t1_quantity`, `pledged_qty` → `pledged_quantity` (threaded through `map_portfolio_data`) | No — stats use broker-provided `holding_stats` aggregate | |

**Not patched — no bug found (quantity already correct):**
- **shoonya** — `transform_holdings_data` already folds `btstqty + brkcolqty + unplgdqty + benqty` into the displayed `quantity` via its existing total formula. No `t1_quantity`/`pledged_quantity` fields added; doing so would risk implying double-countable totals.

**Not patched — separate, unrelated bug (flagged for a future fix, out of scope here):**
- **firstock** — `get_holdings()` calls the wrong endpoint (`/holdings`, which per official docs returns only symbol info, no quantity fields at all). The real data lives at `/holdingsDetails`. This is a pre-existing, broader breakage unrelated to pledge handling specifically.

**Not patched — no confirmed field name / not applicable (per-instruction: skip rather than guess):**
- **deltaexchange** — crypto derivatives exchange, no equity holdings/pledge concept.
- **kotak** — official Kotak Neo SDK docs list only `quantity`/`sellableQuantity`, no pledge/T1 field.
- **fivepaisa** — no pledge field in official docs; `PoolQty` semantics are ambiguous (clearing-pool, not pledge) and unconfirmed.
- **fivepaisaxts, compositedge, wisdom, ibulls, iifl, rmoney** — all on the Symphony Fintech XTS "Interactive API" platform. XTS appears to model T1/collateral status as **separate holding rows per ISIN** (`HoldingType`, `IsCollateralHolding` flags) rather than parallel quantity fields on one row — a structurally different fix (row-grouping) that needs a live sample response to implement safely. Not attempted without one.
- **jainamxts** — the code's two holdings functions (`transform_holdings_data` vs `map_portfolio_data`) appear to target two different response shapes; only doc found described a different endpoint than the code calls. Needs live verification before any fix.
- **pocketful, tradejini, paytm** — no field name confirmable from reachable official documentation.
- **indmoney** — official docs list no pledge/T1 field; existing code already reads undocumented `used_qty`/`t1_qty` fields whose exact semantics (e.g. does `used_qty` mean "pledged"?) could not be confirmed — not guessed.

### Verification

- All 18 touched broker modules import cleanly (`uv run python -c "import broker.<name>.mapping.order_data"`).
- Synthetic fully-pledged holdings sanity-checked for zerodha, angel, upstox, flattrade, arrow — `pledged_quantity`/`t1_quantity` populate correctly and no longer collapse to a `quantity` of 0 with the value silently dropped; portfolio-value totals cross-checked by hand for the brokers where the stats formula was changed.
- `uv run ruff check` — no new lint errors introduced (pre-existing unused-variable/whitespace/deprecated-typing warnings in touched files are unrelated to this patch).
- `uv run pytest test/` — 407 passed, no regressions. Remaining failures/errors (mstock live-credential-gated tests, async-test config issues, eventlet-dependent websocket tests) are pre-existing and reproduce identically on `main`.
- Frontend (`npm run build`) compiles cleanly with the new `Holding` fields and table columns.
- **Verified in production 2026-07-09/10:** deployed to acc1, user confirmed pledged quantities display correctly on real holdings.

---

## 2026-07-10 — Holdings LTP always showing "-"

**Branch:** `main-sync-2026-07-09` (same deploy line as the pledge/T1 fix above)

### Problem

Holdings page LTP column showed `-` for every row (not just pledged ones).
Root cause: several brokers' `transform_holdings_data` never copied the
broker's raw last-traded-price field into the unified `ltp` output key —
it was either unused entirely or only read internally for a P&L%
calculation, never exposed on the transformed row. The frontend's
`useLivePrice` hook falls back to this REST-provided `ltp` outside the
window where live WebSocket/MultiQuotes data is flowing (e.g. after
market close), so with no REST fallback value, LTP had nothing to show.

### Fix

Checked all 17 non-Zerodha brokers patched in the fix above (Zerodha
itself: `holdings.get("last_price")` → `ltp`, fixed 2026-07-09 as part of
frontend redesign work). Of the remaining 17:

**Fixed — broker provides the raw field, it just wasn't mapped:**

| Broker | Raw field | Notes |
|---|---|---|
| angel | `ltp` | Confirmed present in SmartAPI `getAllHolding` schema. |
| aliceblue | `Ltp` (normalized from raw `ltp`) | Already computed as a local var in `transform_holdings_data`, just never put in the output dict. |
| upstox | `last_price` | Already used for the `pnlpercent` calc in the same function. |
| groww | `last_price` | Already extracted by `api/order_api.py::get_holdings` into the raw dict. |
| mstock | `ltp` | Confirmed via mStock Type B docs (mirrors Angel SmartAPI). |
| samco | *(derived)* | No direct price field in the raw response — derived as `holdingsValue / (quantity + pledged_quantity)`, both already-trusted fields used elsewhere in the same function. Not a guess at an unconfirmed raw field name. |

**Not fixed — broker genuinely doesn't provide LTP in the holdings response (confirmed via existing code comments or already-stubbed P&L, not assumed):**
- **definedge** — explicit comment: "Definedge doesn't provide LTP in holdings."
- **flattrade, zebu, tradesmart** — same Noren/Shoonya-family API; Flattrade has an explicit comment confirming the endpoint doesn't return LTP, and Zebu/TradeSmart's `pnl`/`pnlpercent` are correspondingly either broker-precomputed with no local price use or hardcoded `0.0` — same platform, same limitation.
- **motilal** — explicit comment: "P&L calculation would need current LTP, which is not in holdings response."
- **dhan_sandbox** — the real `dhan` adapter gets live pricing via a multiquote-fetch-and-enrich step in its own `map_portfolio_data` (sets a `_ltp` key); `dhan_sandbox`'s `map_portfolio_data` is a much simpler stub with no such enrichment. Fixing this means porting that enrichment logic, not a one-line field-name fix — bigger lift, deferred.

### Verification

- Synthetic per-broker checks for all 6 fixes (angel, aliceblue, upstox, groww, mstock, samco) — `ltp` populates correctly in each.
- `uv run ruff check` — no new lint errors (pre-existing unused-variable warnings in unrelated code, same as before).
- `uv run pytest test/` — 407 passed, identical to the pre-change baseline, no regressions.
- Not live-verified against real accounts for these 6 (only have a Zerodha account) — flag in the eventual upstream PR same as the pledge/T1 fields.

---

## 2026-07-10 — Zerodha margin() undersells required funds for pre-trade sizing

**Branch:** `bugfix/zerodha-margin-premium-credit` (cherry-picked onto `main-sync-2026-07-09` as `78e41a3b`, follow-up fix as `1a82410e`)
**Upstream issue:** [marketcalls/openalgo#1620](https://github.com/marketcalls/openalgo/issues/1620)
**Upstream PR:** [marketcalls/openalgo#1621](https://github.com/marketcalls/openalgo/pull/1621)
**Verified in production:** yes — deployed to acc1 and acc2, sanity-check lot sizing confirmed using `initial_total_margin` on both

### Problem

`IntradayIronFly` sized a 4-leg NIFTY iron fly using `client.margin()` on a
single lot and linearly scaled the lot count. The estimate (~68,339/lot) was
16% below what Zerodha actually required at order time (~79,287/lot),
causing a live entry rejection (`Insufficient funds`) mid-basket, requiring
a rollback of the already-filled legs.

Root cause: `parse_margin_response()` in
`broker/zerodha/mapping/margin_data.py` only returns Zerodha's `final.total`
as `total_margin_required` — a figure that already nets out the option
premium collected from the short legs. That premium isn't actually
available until the sell orders fill, so pre-trade sizing off it is
optimistic by roughly the premium amount.

Note: Shoonya, Flattrade, and Firstock's margin mappings each have
comments claiming Zerodha's `total_margin_required` maps to the
conservative `initial.total` figure — it doesn't (it uses `final.total`).
Those three brokers already behave conservatively; Zerodha is the outlier.
Flagged for maintainers in the PR rather than changing `total_margin_required`'s
existing meaning (see below).

### Fix

Purely additive — `total_margin_required` unchanged, one new field added:

- `initial_total_margin` — the pre-premium-credit total (`initial.total`)

Non-basket (single/aggregated order) responses have no initial/final split,
so `initial_total_margin` falls back to `total_margin_required` in that path.

**Deliberately not done:** changing `total_margin_required` itself to
`initial.total` (which would match Shoonya/Flattrade/Firstock's convention)
— that changes behavior for existing consumers of the field platform-wide;
left as a maintainer decision, noted in the PR.

**`option_premium_credit` field — added then removed (`1a82410e`):** the
initial version of this patch also added `option_premium_credit` (sourced
from `final.option_premium`). `cubic-dev-ai`'s automated review on the PR
flagged that this can come back negative and suggested sourcing it from
`initial.option_premium` instead. Checked against a real production basket
margin response and found neither raw sub-field actually equals "the
credit" — the real credit is the *delta* between `initial.option_premium`
and `final.option_premium` (span/exposure barely move between initial and
final for these strategies, so nearly the entire optimization benefit
shows up as the option_premium component swinging sign). Computing that
delta would just restate `margin_benefit` under a new name, so the field
was dropped entirely rather than "fixed" — `initial_total_margin` (the
field that actually drives sizing) was unaffected throughout.

**Done (SkyShieldAT repo, separate commits):** `_compute_lot_multiplier()`
in `iron_condor.py` and `intraday_ironfly.py` switched from
`total_margin_required` to `initial_total_margin` for sizing;
`sanity_check.py`'s dry-run preview updated to match.

### Verification

- `test/test_zerodha_margin_api.py` — 3 tests (basket response, non-basket
  fallback, error passthrough). All pass.
- `uv run pytest test/test_zerodha_margin_api.py test/test_dhan_margin_api.py -v`
  — 8/8 pass, no regressions in sibling Dhan margin tests.
- `uv run ruff check` / `uv run ruff format --check` — clean.
- Cherry-picked onto `main-sync-2026-07-09` (`78e41a3b`, `1a82410e`) with no
  conflicts.
- Live-verified on both acc1 and acc2: sanity-check lot sizing (IronCondor
  and IntradayIronFly, NIFTY and SENSEX) computed lower, more conservative
  lot counts using `initial_total_margin` on both accounts, matching
  expected values.

---

## 2026-08-02/03 — Kotak scripmaster download fails with "Scripmaster API failed"

**Branch:** `acc3-vm-deploy-2026-08-02` (cherry-picked onto `skyshield-main`)
**Upstream issue:** [marketcalls/openalgo#1729](https://github.com/marketcalls/openalgo/issues/1729)
**Upstream PR:** [marketcalls/openalgo#1730](https://github.com/marketcalls/openalgo/pull/1730)
**Verified in production:** yes — full master contract download succeeds
on acc3 (Iqbal/Kotak), 153,899 records loaded across NSE Cash/F&O, BSE
Cash/F&O, CDS, and MCX.

### Problem

`download_csv_kotak_data()` used a `HEAD` request against Kotak's CDN
(`lapi.kotaksecurities.com`) to check each fallback URL's accessibility
before downloading. That `HEAD` reliably hit an infinite redirect loop
("Exceeded maximum allowed redirects"), even though the identical URL
returns 200 immediately via `GET`. Every fallback URL failed its
accessibility check, `accessible_urls` stayed empty, and the function
raised "Scripmaster API failed" unconditionally — even though the CSV
data was fully downloadable the whole time. Reproduced identically from
two unrelated networks/IPs with a valid, active Kotak session on both, so
not account- or network-specific.

### Fix

Two commits:

1. Swap the accessibility check from `HEAD` to a ranged `GET`
   (`bytes=0-0`) — avoids the redirect loop. Intended to also avoid a full
   duplicate download of each multi-MB file (once for the check, once for
   the real download), though Kotak's CDN currently ignores the `Range`
   header and returns the full body anyway — today this is a correctness
   fix only, not a bandwidth win. Accepts both `200` and `206`.
2. Follow-up from upstream PR review (#1730): the ranged `GET` still
   buffered the entire response body in memory once Kotak's CDN ignores
   `Range` and returns the full multi-MB CSV — doubling peak memory use
   for no reason, since the real download re-fetches the same file right
   after. Switched to `client.stream()`, reading only the status code and
   closing the connection without consuming the body.

### Verification

- `uv run ruff check broker/kotak/database/master_contract_db.py` — clean.
- Full `master_contract_download()` verified end-to-end after each commit:
  153,899 records loaded, no change in downstream behavior.
- Cherry-picked onto `skyshield-main` (`f4beb01a8`, `c0dd6a2c4`) with no
  conflicts.

---

## 2026-08-13 — Known issue (not patched): rare eventlet cross-thread race during heavy startup

**Status:** observed once, not root-caused, not patched — logged here for
future investigation rather than rushed under live-trading time pressure.

### Symptom

During the `main-sync-2026-08-13` deploy restart on acc2, ~43 seconds after
gunicorn boot (overlapping with a 114k-row master-contract bulk insert),
the dashboard became fully unresponsive (`HTTP 524` via Cloudflare, then
`HTTP 000`/timeout on direct localhost checks) for about 4 minutes. Journal
showed:

```
sqlite3.OperationalError: database is locked
  ... database/apilog_db.py:99, async_log_order(), db_session.commit()
...
greenlet.error: Cannot switch to a different thread
  eventlet/hubs/hub.py:471 fire_timers -> eventlet/semaphore.py:147 _do_acquire
```

A plain `sudo systemctl restart` cleared it immediately; it did not recur
on acc2's or acc1's subsequent restart, and the order-update WebSocket
stream (the path that matters for live fills) never dropped throughout.

### Why this isn't the same bug as the 853d74328 eventlet/logging fix

Traced the import order in `app.py` carefully: `websocket_proxy.app_integration`
(which globally monkey-patches `logging.Handler.createLock` to a real OS
`RLock`, plus sweeps and re-patches every already-instantiated handler) is
imported at line 155, *after* `setup_logging()` has already created root's
3 handlers (triggered on first `utils.logging` import, effectively line 2)
but *before* any request is served or any `EventBus`-submitted callback
runs. By the time anything can call `logger.xxx()` from a real OS thread,
root's handlers already carry real OS `RLock`s — confirmed live on the
acc2 VM (fresh interpreter check showed `_thread.RLock`, not an eventlet
Semaphore). So this is very unlikely to be the same `Handler.lock` class
of bug the earlier fix targeted.

### Suspected root cause (unconfirmed)

`database/apilog_db.py`'s module-level `engine`/`scoped_session` is created
once at import time on the main gunicorn worker's OS thread. Order-log
writes are dispatched via `utils/event_bus.py`'s `EventBus`, which runs
callbacks on its own `concurrent.futures.ThreadPoolExecutor` — genuine OS
threads, not eventlet green threads. `scoped_session`'s registry (and/or
some internal SQLAlchemy/DBAPI lock touched during connection setup) likely
relies on `threading.local()`, which eventlet monkey-patches to be
greenlet-local rather than OS-thread-local — a real OS thread from the
executor touching state bound to the main thread's hub is a plausible
mechanism for the same class of "Cannot switch to a different thread"
error, just via a different lock than the logging one. Not confirmed by
live debugging or a controlled reproduction — a guess, not a diagnosis.

### Why not patched now

Applying an unverified threading/locking change to `apilog_db.py` on a
live-trading account under time pressure risks introducing a worse bug
than this rare, restart-clearing race. Needs either a controlled local
reproduction (stress-test the master-contract download racing concurrent
`EventBus` order-log writes) or live debugging before attempting a fix.

### Next steps

- Reproduce locally: trigger a large master-contract bulk insert
  concurrently with several `EventBus`-dispatched `async_log_order` calls,
  under `gunicorn --worker-class eventlet` (not the dev server, which uses
  plain threading and won't reproduce this).
- If reproduced, identify the exact lock object via `py-spy dump` or a
  targeted `sys.settrace`, then apply the narrowest fix (likely: give
  `apilog_db.py`'s executor-submitted path its own real-OS-thread-safe
  session/engine, or route the DB write through `eventlet.tpool.execute()`
  instead of `concurrent.futures.ThreadPoolExecutor`).
- Consider filing upstream once root-caused, same as the other patches
  in this file — this is not SkyShieldEdge-specific, `apilog_db.py` and
  `event_bus.py` are unmodified upstream code.

---

## 2026-05-14 (patched) / 2026-08-23 (documented here for the first time) —
## Zerodha WebSocket adapter: cross-thread greenlet.error under eventlet

**Branch:** carried directly on `skyshield-main`/each `main-sync-*` branch,
never isolated on its own feature branch — this write-up exists only because
the 2026-08-23 sync against `origin/main` (702db205a) needed to reconcile it
by hand and found it undocumented.
**Upstream issue:** #1421 (Lock cross-thread crash), #1419/#1226 (stale
auth-token cache under a separate proxy process)
**Upstream PR:** none opened
**Verified in production:** yes — this is the code currently live on
acc1/acc2, has been through several iterations since 2026-05.

### Problem

Two independent eventlet/greenlet issues in the Zerodha streaming adapter,
fixed together over several commits (`340010caf`, `3e7c92ba9`, `dc6766e4e`,
`1f0f87854`, plus earlier related work: `d077559f0`, `c3564cc8e`,
`c9591ae6e`, `586e5413e`, `a85876013` — `git log` on the files below for the
full sequence, not reproduced commit-by-commit here):

1. **`greenlet.error: Cannot switch to a different thread`** (#1421) —
   `self.lock` in `zerodha_adapter.py`/`zerodha_websocket.py` is acquired
   both from the asyncio WS-proxy thread and the eventlet hub thread.
   eventlet's monkey-patched `threading.Lock` is actually its `Semaphore`,
   which is not OS-thread-safe, and crashes when a cross-thread wakeup fires.
2. **Stale auth token under Docker's separate WS-proxy process** (#1419,
   #1226) — the proxy process has its own `auth_cache` TTLCache, synced only
   by best-effort ZMQ broadcast; a stale entry there builds the adapter with
   yesterday's dead token and 403s.

### Fix

1. `self.lock = eventlet.patcher.original("threading").Lock()` in both
   `zerodha_adapter.py` and `zerodha_websocket.py` — nothing else. **This
   scoping is load-bearing, not a stylistic choice**: an earlier version of
   this patch (`3e7c92ba9`) also switched `Timer`/`Event`/`Thread` to real
   OS primitives, and it broke OpenAlgo — the WebSocket client inside
   `_run_websocket` needs the eventlet hub for socket I/O, so running
   `_ws_thread` as a real OS thread deadlocks every eventlet-patched broker
   call (`/api/v1/history`, `/api/v1/expiry`, etc. hang indefinitely;
   `/api/v1/ping` still returns 200 since it never touches a broker
   adapter). `dc6766e4e` reverted `Timer`/`Event`/`Thread` back to
   eventlet-patched primitives and kept only the `Lock` change — that's the
   fix that's actually live.
2. `database/auth_db.py` gained a dedicated `get_auth_token_no_cache()` that
   queries the DB directly and never touches `auth_cache`'s dict operations
   (`in`, `del`, `[key] =`) at all. `zerodha_adapter.py` calls this instead
   of `get_auth_token(..., bypass_cache=True)` specifically because
   `bypass_cache=True` still performs those same dict operations on the
   TTLCache internally — which still touch the TTLCache's own
   monkey-patched `RLock` from the asyncio thread and can still crash the
   same way. `websocket_proxy/app_integration.py` and `server.py` carry
   related cross-thread TTLCache-access removal from the same investigation
   (`1f0f87854`, `586e5413e`).

**Important for the next sync**: `origin/main` does not yet have any of
this. Its current `zerodha_adapter.py`/`zerodha_websocket.py` still use
`_real_threading` for `Timer`/`Event`/`Thread` too (the exact pattern
`dc6766e4e` reverted) and still call `get_auth_token(...,
bypass_cache=True)` instead of the dedicated no-cache path. **Do not
hand-merge our patch onto whatever `origin/main` has for these files — take
our current file content wholesale instead**, the same way this 2026-08-23
sync ultimately handled it. A first pass of this sync assumed origin's
version was a more-complete independent fix and nearly reapplied the
over-reaching Timer/Event/Thread change on top of it; it isn't independent,
it's the pre-fork original.

### Verification

- Live on acc1/acc2 since 2026-05 (`3e7c92ba9`/`dc6766e4e`) and 2026-08
  (`340010caf` era) respectively — this is the actual code paths currently
  running, not a pending patch.
- Post-restart check specifically for this: `/api/v1/history` and
  `/api/v1/expiry` respond normally (not just `/api/v1/ping`), and
  `journalctl` shows no `greenlet.error` / `Cannot switch to a different
  thread` / deadlock in the minutes after a restart.

---

## 2026-08-23 — Zerodha/Kotak `availablecash` real fix (recovered from uncommitted VM state)

**Branch:** committed directly onto `main-sync-2026-08-23`
**Upstream issue:** #1582 (already "fixed" upstream via `8a5e8700`/
`7f9790ab`, both merged into `origin/main` — that fix is the same broken
formula this patch replaces)
**Upstream PR:** #1955 (against `origin/main`, opened 2026-08-31)
**Verified in production:** yes — this exact content had been live on
acc1/acc2 (`broker/zerodha/api/funds.py`) and acc3
(`broker/kotak/api/funds.py`) as **uncommitted** VM edits since earlier in
this session, found and committed for the first time while preparing this
sync (a plain `git checkout`/`pull` on any of the 3 VMs would otherwise
have silently discarded it).

### Problem

Zerodha: `total_net_margin + total_used_margin - total_collateral`
algebraically always equals `opening_balance` (Kite's own identity is
`net = opening_balance - debits + collateral`, so substituting cancels
debits/collateral out exactly) — never real intraday cash. Verified
against two raw `/user/margins` pulls on the same account six hours apart:
the formula stayed frozen at 408,451.40 in both while real cash moved
21,984.56 -> 411,415.40.

Kotak: `CollateralValue + RmsPayInAmt - RmsPayOutAmt + Collateral` double
counts collateral — it's already reported as its own `collateral` field
in the response.

### Fix

Zerodha: sum `available.live_balance` (commodity + equity) directly —
correct in both verification snapshots, tracks real intraday usage.
Kotak: `RmsPayInAmt - RmsPayOutAmt` only, dropping both collateral terms.

### Verification

- Full write-up and algebraic proof from earlier in this session (see
  session history / the GitHub #1582 comment posted from this repo).
- Live-verified on acc1/acc2/acc3 as uncommitted state before this commit
  formalized it — this is not new/untested code, just newly tracked.

---

## 2026-08-23 — Kotak: ordMrgn margin field + synthetic INDIAVIX SymToken (folded in from acc3)

**Branch:** `fix/kotak-synthetic-indiavix-symtoken` (3 commits: `c9b3c7c05`,
`0a1e94880`, `49972792f`), folded into `main-sync-2026-08-23` since acc3 was
running ahead of `main-sync-2026-08-15` with these and no other sync branch
had them yet.
**Verified in production:** yes, on acc3 (Iqbal/Kotak).

### Fix 1 — `broker/kotak/mapping/margin_data.py`: use `ordMrgn`, not `reqdMrgn`

`reqdMrgn` is the shortfall beyond currently-available margin (0 for a
well-funded account), not the order's actual cost — margin checks always
returned 0 for accounts with enough headroom. `ordMrgn` holds the real
per-order margin; `reqdMrgn` kept as a fallback.

### Fix 2 — `broker/kotak/database/master_contract_db.py`: synthetic INDIAVIX SymToken row

Kotak's own instrument master (`NSE_CM.csv`) never lists India VIX as an
index (confirmed by direct inspection — exactly 4 `NSE_INDEX` rows, no VIX
under any name). Kotak's neosymbol quotes endpoint can still serve VIX by
name, but `services/quotes_service.py`'s `validate_symbol_exchange()`
requires a `SymToken` row to exist first and rejects the request before
any broker code runs. `_ensure_synthetic_index_rows()` inserts one
placeholder row after every `master_contract_download()` refresh (which
otherwise wipes and rebuilds the table from scratch) so the gate passes.

### Fix 3 — `broker/kotak/api/data.py`: correct INDIAVIX neosymbol candidate name

Kotak's neosymbol endpoint is case-sensitive — confirmed live that
`INDIA VIX` (all caps) resolves and `India VIX` does not. Kept the old
form as a second candidate in case Kotak's catalog varies.

### Verification

- `scripts/test_kotak_margin_ordmrgn.py`, `scripts/test_kotak_synthetic_vix_token.py`
  — both pass (re-verified 2026-08-23 after folding into
  `main-sync-2026-08-23`).

---

## 2026-08-24 — Kotak holdings: missing average_price showed as "-", Invested=0

**Branch:** committed directly onto `main-sync-2026-08-23`
**Verified in production:** yes — reported live by the user on acc3
(Iqbal/Kotak), both in OpenAlgo's own Holdings page and in AlgoMirror
(which reads the same OpenAlgo API and inherited the same bug). Went
through two iterations — the first one fixed OpenAlgo's own page but broke
AlgoMirror's LTP in a different way; see below.

### Problem

`broker/kotak/mapping/order_data.py`'s `transform_holdings_data()` never
set `average_price` on the transformed row at all — unlike every other
broker's mapping (see Zerodha's version, the reference implementation,
which always includes it). The frontend has no fallback for a missing
`average_price`, so it rendered `-`, and
`invested = qty * (holding.average_price || 0)` collapsed to 0.

### Fix (final)

Kotak's holdings API does return a genuine per-share `averagePrice` field
directly (confirmed by pulling a live raw response from acc3 — not
documented in the official Kotak-Neo GitHub docs, which only list
`mktValue`/`holdingCost` as row totals, but present in the actual
response). Map it straight across: `average_price = round(averagePrice, 2)`.

### First attempt (reverted) — do not reintroduce an `ltp` field here

The first fix also added a derived `ltp = mktValue / quantity` (Kotak's
holdings response has no dedicated LTP field either). This looked correct
in OpenAlgo's own Holdings page — but OpenAlgo's frontend has its own
live-price overlay (WebSocket/MultiQuotes via `useLivePrice`) that
overrides whatever the backend sends regardless, so it was masking the
problem rather than testing it.

**AlgoMirror caught it**: its holdings route only fetches a live quote to
backfill `ltp` *when the backend's `ltp` is missing or zero*
(`app/trading/routes.py::attach_day_change`, "backfills a missing/zero ltp
... since Kotak never returns one"). Before this patch, Kotak's `ltp` was
always absent, so that live backfill always ran — correctly. Adding a
derived (and effectively stale — it's back-computed from Kotak's own
holdings snapshot, not a live quote) `ltp` field made it non-falsy, so
AlgoMirror silently stopped backfilling and displayed the stale value
as if it were live. User caught this by comparing the two apps side by
side: OpenAlgo showed live LTP 2409.20, AlgoMirror showed 2311.90 (the
stale derived value) for the same holding at the same moment — everything
downstream (Current, PnL, PnL%) was wrong in AlgoMirror as a result, while
OpenAlgo's own page looked fine throughout (its overlay hid the defect).

**Lesson**: don't add a field just because a downstream consumer's naive
`|| 0` fallback would otherwise mask its absence — check whether another
consumer relies on that field's *absence* as a signal to fetch something
better itself. `average_price` was safe to add (nothing else needed it to
stay unset). `ltp` was not.

### Verification

- Synthetic test with WELCORP's real numbers (qty=58, mktValue=134090.2,
  holdingCost=134763.0522, averagePrice=2323.5009): average_price=2323.50,
  pnl=-672.85, pnlpercent=-0.50 (matches Kotak's own snapshot math) — no
  `ltp` key present, confirming AlgoMirror's live-quote backfill will
  fire again.
- `uv run ruff check broker/kotak/mapping/order_data.py` — clean.

---

## 2026-08-31 — Kotak `availablecash` correct field (`CollateralValue`) — supersedes the 2026-08-23 Kotak part

**Status: MERGED UPSTREAM — retire this patch on the next `origin/main` sync.**
Upstream squash-merged our version verbatim; our local `1eb0462f2` will conflict
with `origin/main` `05a137423` on the next rebase/merge — resolve by taking
either side (identical behaviour and text).

**Branch:** committed directly onto `main-sync-2026-08-23` (`1eb0462f2`)
**Upstream issue:** #1582 (CLOSED; PR below cross-references it. Direct comment
with the field mapping was blocked by tooling — text kept in session notes)
**Upstream PR:** #1955 — **MERGED to `origin/main` as `05a137423` on
2026-08-31 09:30 UTC** by marketcalls.
**Verified in production:** yes — mapping identified from acc3's (Iqbal/Kotak)
real `/quick/user/limits` response, before and after pledging two holdings.
Deployed + `funds()`-verified on acc3 (`availablecash '179542.80'`,
`collateral '222565.51'`).

### Problem

The 2026-08-23 patch set Kotak `availablecash = RmsPayInAmt - RmsPayOutAmt`.
That is only the **current day's fund pay-in/pay-out ledger delta** — it is `0`
for any account that was not funded that same day. acc3 has Rs.1,79,543 cash
(Kotak app "Cash balance") and `/api/v1/funds` returned `availablecash: 0.00`.

Upstream `main` has a different bug: `availablecash = CollateralValue +
RmsPayInAmt - RmsPayOutAmt + Collateral`, which equals `Net` (cash + collateral)
and double-counts against the separate `collateral` field (issue #1582,
@sbt987's screenshot).

### Fix

`availablecash = CollateralValue` (cash only). `collateral = Collateral`
unchanged.

Kotak's field names are counterintuitive — identified by comparing the raw
response to the Kotak app's own Funds screen, before and after pledging:

| Kotak app | Value | Raw field | Pre-pledge | Post-pledge |
|---|---|---|---|---|
| Cash balance | 1,79,543 | `CollateralValue` | 179542.8 | 179542.8 |
| Margin from shares | 2,22,566 | `Collateral` | 0 | 222565.5 |
| Available margin | 4,02,108 | `Net` | 179542.8 | 402108.1 |
| Used margin | 0 | `MarginUsed` | 0 | 0.2 |

`CollateralValue` tracks cash (unchanged by pledging); `Collateral` is the
pledged-shares margin; `Net = CollateralValue + Collateral - MarginUsed` exactly.
So `availablecash + collateral` (what SkyShieldAT's `_compute_lot_multiplier`
and OpenAlgo's Telegram `/funds` both do) now sums to `Net`, matching the app.

### Verification

- acc3 raw `/quick/user/limits`: `CollateralValue=179542.8`,
  `Collateral=222565.512`, `Net=402108.112`, `MarginUsed=0.2`.
- Kotak app: Cash 1,79,543 + Margin from shares 2,22,566 = Available 4,02,108.
- Minimal overstatement caveat: `CollateralValue + Collateral` ignores
  `MarginUsed`, so it overstates by open intraday margin (Net subtracts it).
  ~0 for these accounts (positions squared off daily); strategies carry util
  headroom.

---

## 2026-08-31 — Kotak streaming adapter: cross-thread greenlet.error (Kotak #1421)

**Branch:** `main-sync-2026-08-23` (`broker/kotak/streaming/kotak_adapter.py`,
`kotak_websocket.py`)
**Upstream issue:** #1421 is the Zerodha version; this is the Kotak counterpart
(not yet filed).
**Upstream PR:** _pending_
**Verified in production:** pending — deploy + verification bounce on acc3.

### Problem

acc3 (Kotak) OpenAlgo wedged 3x in one evening: `check_openalgo_reachable`
times out on the public URL, skyshield sanity fails, crash loop; each cleared
by an OpenAlgo restart. Root cause is the **Kotak edition of #1421**, never
patched because acc1/acc2 are Zerodha.

`kotak_adapter.py:46` and `kotak_websocket.py:28` both do
`self._lock = threading.RLock()`. Under `gunicorn --worker-class eventlet`
that is eventlet's Semaphore-based RLock, which is **not OS-thread-safe**. The
Kotak order-update WebSocket (`kotak_order_adapter.py`) drops every ~6 min
after-hours; its reconnect / ack-watchdog runs on a real `threading.Thread`
and touches `self._lock` while the eventlet hub thread is in
`fire_timers -> semaphore._do_acquire -> waiter.switch()` (the batch /
reconnect Timer callbacks) -> `greenlet.error: Cannot switch to a different
thread`. The gunicorn worker's greenlet hub is then corrupted and every HTTP
request hangs. Compounded by `sqlite3.OperationalError: database is locked` on
`INSERT INTO order_logs` from the wedged worker (same class as the 2026-08-13
note above).

Market hours have been fine (Aug 27 ran a full day, traded SENSEX IC) because
the WS stays connected with an active session and doesn't churn.

### Fix

Mirror the Zerodha #1421 patch, scoped to `self._lock` only:

```python
if "eventlet" in sys.modules:
    import eventlet
    _real_threading = eventlet.patcher.original("threading")
else:
    _real_threading = threading
...
self._lock = _real_threading.RLock()   # real OS mutex
```

in `kotak_adapter.py` and `kotak_websocket.py`. **`_send_lock` is left as
`threading.Lock()` (eventlet)** on purpose: it wraps the yielding
`ws.hs_send()` and is contended only between green threads on one OS thread --
converting it to a real OS lock risks the same deadlock the Zerodha note warns
about for Timer/Thread. Timer/Thread are also left as eventlet primitives.

### Verification (do on deploy)

- `python -m py_compile` -- clean (done).
- Bounce OpenAlgo on acc3, then within ~5 min confirm `/api/v1/history`,
  `/api/v1/expiry`, `/api/v1/quotes` all respond (not just `/`), the market-data
  WS still delivers a tick, and `journalctl` shows no `greenlet.error` /
  deadlock. A hang on history/expiry = the real-OS-lock deadlock -> revert
  (`git reset --hard 032851ef2` + restart).
- Watch acc3 through a full session for recurrence of the wedge / any new
  deadlock.

---

## 2026-09-01 — Kotak get_multiquotes batch 50 -> 25 (re-applied; caused a missed live entry)

**Branch:** `main-sync-2026-08-23` (`broker/kotak/api/data.py`)
**Upstream issue:** filed 2026-09-01 (Kotak get_multiquotes / option-chain 50-cap).
**Upstream PR:** #1959 was opened 2026-08-31 then closed when this was first
reverted; re-raise or reopen.
**Verified in production:** yes -- the 400 broke acc3's first live IronCondor
entry (2026-09-01, NIFTY 0-DTE): `option_chain_service` requested
`strike_count=all` -> 231 strikes -> 462 symbols -> `get_multiquotes` first
50-batch -> HTTP 400 -> `No short call strike found` -> "Strike selection
FAILED, no trade".

### Why this regressed (it "worked for a month in sandbox")

Not a sandbox-vs-live difference -- quotes are never sandboxed. It's the
OpenAlgo bump: acc3 ran `2.0.2.1` (`main-sync-2026-08-13`) during the sandbox
month; the sync to `2.0.3` (`main-sync-2026-08-23` + ~230 upstream commits)
included a rework of `services/option_chain_service.py` (live greeks, quote
lookup, weighted rate limiting). `SkyShieldAT.fetch_option_chain` calls
`optionchain()` with no `strike_count`, which now resolves to `all` (231 NIFTY
strikes) where the old version returned a bounded ATM window (~40 symbols, one
sub-50 batch). Zerodha (acc1/acc2) is unaffected -- its `BATCH_SIZE = 500`
swallows 462 in one request.

### Fix

`BATCH_SIZE = 25` (was 50). Robust to any chain width. This was originally
applied 2026-08-31 as `63f353139`/PR #1959, reverted the same night ("keep 50,
no error seen"), then re-applied here after it broke the live entry. A
complementary SkyShieldAT-side change (`fetch_option_chain(strike_count=20)`)
would cut load but 82 symbols still needs 2 Kotak batches, so `BATCH_SIZE` is
the load-bearing fix.

### Verification

- `python -m py_compile broker/kotak/api/data.py` -- clean.
- Deploy to acc3, restart OpenAlgo, call `optionchain(NIFTY)` and confirm it
  returns a full strike list with no "Neo symbol max value to 50" in the log.

---

## 2026-09-02 — Kotak positions: no `pnl` reported for fully-closed legs

**Branch:** `fix/kotak-closed-position-pnl` (clean, off `origin/main`; cherry-picked
onto `main-sync-2026-08-23` for `broker/kotak/mapping/order_data.py`)
**Upstream issue:** [#1970](https://github.com/marketcalls/openalgo/issues/1970)
(filed 2026-09-02).
**Upstream PR:** [#1971](https://github.com/marketcalls/openalgo/pull/1971)
(opened 2026-09-02, after live verification below).
**Verified in production:** yes - see below.

### Problem

`transform_positions_data()` never emits a `pnl` key for positions at all
(`transform_holdings_data`, two functions below in the same file, already
does this for holdings - this function just never got the same treatment).
For a fully-closed leg it also falls through every `average_price` branch,
landing on Kotak's raw `avgnetprice` (0.0 once flat) - which per Kotak's own
docs is the *correct* documented value, so that part isn't a bug.

Found while investigating why AlgoMirror showed ₹0.00 P&L for Iqbal's closed
NIFTY option legs. Confirmed against his real account today: 4 fully-closed
SENSEX legs (`cfBuyQty`/`cfSellQty` = 0, `flBuyQty` = `flSellQty` on each) -
OpenAlgo reported no `pnl` field on any of them, while the real combined
realized P&L (hand-computed from the raw `buyAmt`/`sellAmt`) was **+₹988.00**.

### Fix

Kotak's own SDK docs (`Kotak-Neo/kotak-neo-api-v2` `docs/Positions.md`,
"Profit N Loss" section) document:

    PnL = (Total Sell Amt - Total Buy Amt) + Net Qty * LTP * multiplier * (genNum/genDen) * (prcNum/prcDen)
    Total Buy Amt = cfBuyAmt + buyAmt, Total Sell Amt = cfSellAmt + sellAmt

For a fully-closed leg (Net Qty = 0) this reduces to `sellAmt - buyAmt`,
generalized with `cfBuyAmt`/`cfSellAmt` so a position carried forward and
closed today still gets its full realized P&L, not just today's fresh-leg
slice. Added as a fourth branch (only reachable when quantity == 0, since
the existing three branches already exhaust every non-zero case) in
`transform_positions_data()`:

```python
elif buy_qty + cf_buy_qty > 0:
    total_buy_amt = float(position.get("cfBuyAmt", 0)) + float(position.get("buyAmt", 0))
    total_sell_amt = float(position.get("cfSellAmt", 0)) + float(position.get("sellAmt", 0))
    transformed_position["pnl"] = round(total_sell_amt - total_buy_amt, 2)
```

Scoped narrowly to the closed-position case only - open positions are left
for callers (AlgoMirror already does this via its own LTP-based derivation)
to compute unresolved P&L themselves. Two earlier community PRs (#1220,
#1224, April 2026) attempting a broader Kotak P&L fix in `api/funds.py` were
closed unmerged after a maintainer flagged unhandled carry-forward math and
per-position LTP-call performance concerns - this fix avoids both: no new
network calls, and carry-forward is handled via the same fields Kotak's own
docs specify, not a reconstruction.

### Verification

- `python -m py_compile broker/kotak/mapping/order_data.py` -- clean.
- Isolated unit test of the new branch (function body extracted and run
  standalone, no DB dependency) against three cases:
  - Real data (Iqbal's 4 closed SENSEX legs today): individual `pnl` values
    of `169.0`, `-783.0`, `-860.0`, `2462.0` - sum `988.0`, matching the
    hand-computed total exactly.
  - Open position (ENGINERSIN, qty 505): unaffected - no `pnl` key added,
    `average_price` unchanged at `279.0`.
  - Synthetic carry-forward-closed-today case (10 carried forward @
    `cfBuyAmt=450`, 10 sold fresh @ `sellAmt=500`): `pnl = 50.0`, confirming
    `cfBuyAmt` is actually included (the case that stalled #1224).
- Deployed to acc3, restarted OpenAlgo, re-fetched positionbook for the same
  4 SENSEX legs through the actual running service - `pnl` matched the
  isolated test exactly (`169.0`, `-783.0`, `-860.0`, `2462.0`, sum `988.0`).

---

## 2026-09-02 — Kotak positions: no LTP reported at all (open or closed)

**Branch:** `feat/kotak-positions-ltp-backfill` (clean, off `origin/main`;
cherry-picked onto `main-sync-2026-08-23` for `broker/kotak/api/order_api.py`
and `broker/kotak/mapping/order_data.py`)
**Upstream issue:** [#1972](https://github.com/marketcalls/openalgo/issues/1972)
(filed 2026-09-02).
**Upstream PR:** [#1973](https://github.com/marketcalls/openalgo/pull/1973)
(opened 2026-09-02, after live verification below).
**Verified in production:** yes - see below.

### Problem

Found alongside the closed-position `pnl` gap above: Kotak's positions
endpoint never returns a live price field at all, for an open position or a
closed one. Confirmed against the raw `/quick/user/positions` response (no
`ltp`-like field anywhere) and against Kotak's own SDK docs
(`Kotak-Neo/kotak-neo-api-v2` `docs/Positions.md`), whose "Profit N Loss"
formula treats LTP as an external input the caller must supply - not
something the endpoint itself returns. Zerodha's equivalent
`transform_positions_data` already reads `last_price` straight from Kite,
so this is Kotak-specific, and it's missing from OpenAlgo's own Positions
page too, not just AlgoMirror (AlgoMirror already worked around it for open
positions via its own client-side batched `multiquotes()` call - see
`app/trading/routes.py`'s `backfill_missing_ltp()` in the AlgoMirror repo -
but that's a per-consumer patch, not a fix at the source).

### Fix

Added `_backfill_ltp(response, auth_token)` in `order_api.py`, called from
`get_positions()` right after the raw fetch:

1. Resolve each raw position's OpenAlgo symbol/exchange using the same
   `_openalgo_symbol()` helper `map_position_data` already uses for
   orders/trades (read-only - doesn't mutate `trdSym`/`exSeg` on the raw
   dict, since `get_positions()` must keep returning genuinely raw,
   unmapped data for its other caller in the pipeline).
2. One batched `BrokerData(auth_token).get_multiquotes()` call for every
   position needing a price - not one call per position, which is the
   per-symbol-latency concern that stalled the earlier, unrelated Kotak P&L
   PR #1224. `get_multiquotes` already handles Kotak's own <50-symbol batch
   cap internally (see the 2026-09-01 entry above).
3. Stamp a `_ltp` scratch field onto each raw position (not the final `ltp`
   key, since resolution happens before `map_position_data` runs).
4. `transform_positions_data()` reads `_ltp` into `ltp`, matching Zerodha's
   key/shape exactly (`round(value, 2)`, always present, defaults to `0.0`
   if the backfill couldn't resolve a quote for that symbol).

Best-effort and non-fatal by design: any failure (bad auth, quotes endpoint
down, unresolvable symbol) just leaves positions without a price, exactly
as before this function existed - it must never break the positions
endpoint itself.

### Verification

- `python -m py_compile broker/kotak/api/order_api.py broker/kotak/mapping/order_data.py` -- clean.
- Symbol resolution verified against Iqbal's 4 real closed SENSEX legs
  today - all 4 resolved correctly (e.g. `SENSEX2690376900CE` (raw) ->
  `SENSEX03SEP2676900CE` / `BFO` (OpenAlgo-normalized)).
- Full backfill verified end-to-end against the same live account: one
  batched `get_multiquotes` call for all 4 symbols returned real market
  LTPs (`27.9`, `131.75`, `60.6`, `313.6`), all previously showing no price
  at all.
- Deployed to acc3, restarted OpenAlgo, re-fetched positionbook for the same
  4 legs through the actual `services/positionbook_service.get_positionbook()`
  pipeline (not just the isolated test) - `ltp` matched the values above
  exactly, and `pnl` (from the earlier entry) appeared alongside it on the
  same rows.

---

## 2026-09-06 — Tradebook: wrong timestamp field (Zerodha), dropped per-fill tradeid (Zerodha + Kotak)

**Branch:** `fix/tradebook-trade-id-fill-timestamp` (clean, off `origin/main`;
cherry-picked onto this branch for `broker/zerodha/mapping/order_data.py` and
`broker/kotak/mapping/order_data.py`)
**Upstream issue:** [#2006](https://github.com/marketcalls/openalgo/issues/2006)
(filed 2026-09-06).
**Upstream PR:** [#2007](https://github.com/marketcalls/openalgo/pull/2007)
(opened 2026-09-06).
**Verified in production:** not yet - all 3 VMs are off for the weekend as
this lands (Saturday night). See Verification below for why this doesn't
block landing the fix anyway.

### Problem

Found while scoping a consolidated multi-day P&L feature (needs a stable
per-fill dedup key and reliable per-trade dates - see the AlgoMirror
conversation this originated from). Two gaps in `transform_tradebook_data()`:

1. **Zerodha uses `order_timestamp` for a trade's timestamp.** Kite's own
   docs (kite.trade/docs/connect/v3/orders/) document three distinct
   timestamps: `order_timestamp` ("when the order was registered by the
   API" - order-level, identical across every fill under one multi-fill
   order), `exchange_timestamp` ("when the order was registered by the
   exchange"), and `fill_timestamp` ("when the trade was filled at the
   exchange") - the one actually correct for a per-trade record.
   `order_timestamp`'s order-level semantics are very likely the root cause
   of AlgoMirror `KNOWN_ISSUES.md` #2: one account's Trade Book rows showed
   bare `HH:MM:SS` with no date, an identical code path on another account
   showed full datetimes for the same day - not confirmed at the time
   (2026-08-18) for lack of raw-response access, now explained by
   documented field semantics rather than a Kite quirk.
2. **`trade_id` (Zerodha) / `flId` (Kotak) dropped entirely** for both
   brokers - only `orderid`/`nOrdNo` survived, shared by every fill under
   one order, leaving no stable per-fill identity to dedup a repeated
   tradebook pull against.

**Update (same day, before landing):** cubic-dev-ai's review on PR #2007
caught that the first pass emitted this as `trade_id` (underscore), which
isn't the field OpenAlgo's own tradebook contract or existing consumers
expect - see Fix below.

### Corroboration already in the codebase

`blueprints/pnltracker.py` (lines 318-319) already falls back to
`fill_timestamp` when `timestamp` looks wrong:
```python
trade_timestamp = (
    trade.get("timestamp") or trade.get("fill_timestamp") or trade.get("fill_time")
)
```
This is a workaround for exactly this gap, applied at the point of use
instead of at the source - independent evidence the wrong field was already
suspected.

### Fix

Zerodha:
```python
"tradeid": trade.get("trade_id", ""),
"timestamp": trade.get("fill_timestamp") or trade.get("order_timestamp", ""),
```
Kotak (per Kotak-Neo/kotak-neo-api-v2 `docs/Trade_report.md` - two fills
under one `nOrdNo` carry two distinct `flId` values in the documented
sample response):
```python
"tradeid": trade.get("flId", ""),
```
Kotak's existing `timestamp: trade.get("exTm", "")` is already correct
(full-datetime exchange execution time) - no change needed there.

The output key is `tradeid` (no underscore), not `trade_id` - this is
OpenAlgo's own documented tradebook contract
(`docs/prompt/flow-import-format.md`, `docs/design/07-sandbox/README.md`)
and is already read by shipped consumers
(`services/telegram_bot_service_fixed.py`,
`services/telegram_bot_service_v2.py`, `sandbox/execution_engine.py`,
`sandbox/position_manager.py`) and already emitted the same way by
`broker/groww/mapping/order_data.py`. The first pass used `trade_id`
(underscore), which cubic-dev-ai's review on PR #2007 caught as invisible
to all of the above; corrected before landing.

### Verification

- `python -m py_compile` on both files - clean.
- Confirmed `services/tradebook_service.py`'s `format_trade_data()` passes
  every dict key through generically with no allowlist, so `tradeid`
  reaches consumers with zero other code changes needed.
- Confirmed the `tradeid` naming convention directly against the
  codebase (docs + existing consumers + Groww's own adapter) rather than
  taking cubic-dev-ai's review comment at face value.
- Live confirmation against a real account deferred to next market open -
  this fix rests on Kite's/Kotak's own documented field semantics rather
  than a computed value, so (unlike the pnl/LTP fixes above) it doesn't
  need a live numeric check before the reasoning holds; filed upstream
  alongside the fix rather than after, on that basis.
- Next step once a VM is back up: pull a real trade with `flId`/`trade_id`
  set, confirm `tradeid` appears in the API response, and specifically
  check iram's (acc2) Trade Book page for whether the missing-date symptom
  from `KNOWN_ISSUES.md` #2 is actually gone now.

---

## 2026-09-06 — Consolidated multi-day P&L (new fork-only subsystem)

**Branch:** `feature/pnl-history` (off `upgrade-main-2026-09`).
**Upstream issue/PR:** none, deliberately. Upstream permanently rejected an
in-platform "Trade Journal"/persistent-P&L-history feature
([marketcalls/openalgo#1683](https://github.com/marketcalls/openalgo/issues/1683)).
This entire subsystem is fork-only operational tooling and will never be
filed upstream.
**Verified in production:** not yet - implemented and locally smoke-tested
only; not deployed to any VM.
**Design doc:** `docs/design/56-pnl-history/README.md` (full architecture,
data model, and status).

### What

A Zerodha-Console-style consolidated, historical, multi-account realized
P&L report. Storage/capture/computation live per-account inside each
OpenAlgo instance (data locality across our 3 VMs, no shared space);
AlgoMirror will be a thin aggregator calling each account's new
`GET /api/v1/pnl/history`. Compute-on-read throughout - no realized-P&L
value is ever persisted, only the raw fill ledger; FIFO-matched fresh on
every request, same philosophy as the built-in intraday PnL Tracker.

### New files (zero merge risk on future upstream syncs)

`database/pnl_db.py`, `utils/pnl_fifo.py`, `services/pnl_capture_service.py`,
`services/pnl_history_service.py`, `restx_api/pnl_history_schema.py`,
`restx_api/pnl_history.py`, `docs/design/56-pnl-history/README.md`.

### Touched existing files (small, additive, mirrors an existing repeated pattern in each)

- `database/apscheduler_jobstore_db.py`: `PNL_JOBSTORE_TABLE` constant +
  one entry in the serialized init-phase tuple (same shape as
  `FLOW_JOBSTORE_TABLE`/`HISTORIFY_JOBSTORE_TABLE`).
- `utils/db_sessions.py`: one line added to `SCOPED_SESSION_MODULES`.
- `app.py`: one `db_init_functions` entry ("PnL DB"); one
  `try/except: init_pnl_scheduler()` startup block, identical in shape to
  the four that already exist back-to-back for Flow/Historify/strategy
  schedulers.
- `restx_api/__init__.py`: import + `add_namespace(pnl_history_ns,
  path="/pnl")` - a second `Namespace` object sharing `pnl_symbols_ns`'s
  existing `/pnl` path. Verified with a throwaway Flask app that this
  produces `/api/v1/pnl/history`, `/api/v1/pnl/import`, and the pre-existing
  `/api/v1/pnl/symbols` with no route collision.
- `.sample.env`: documents `PNL_DATABASE_URL` default, alongside the other
  five store URLs.
- `frontend/src/api/trading.ts`: one new function, `importPnlHistoryCsv`,
  alongside the existing `getTrades` etc.
- `frontend/src/pages/TradeBook.tsx`: an "Upload" button + dialog next to
  the existing "Export" button (user's explicit choice - "a simple upload
  button in the tradebook page only" - over a dedicated page or API-only).
  Type-checks (`tsc -b`) and lints (`biome`) clean; `npm run build` was run
  once to confirm it compiles, then the `frontend/dist/` output was
  reverted (a full Vite rebuild re-hashes ~124 unrelated chunk filenames,
  which would have buried this review diff in noise) - **run
  `npm run build` again immediately before the deploy commit**, since the
  reverted dist/ does not yet contain this change.

### Why this file/touch-point split

Per `docs/design/18-database-structure` and `20-design-principles`: a new,
indefinitely-growing, real-money persistence domain gets its own isolated
store (mirrors `sandbox_db.py`'s reasoning), NullPool/session-teardown
discipline is followed exactly, and background-service startup is explicit
from `app.py` rather than lazy from request code. Given OpenAlgo's own sync
method here is file-enumeration + wholesale-copy (not a git merge - unlike
AlgoMirror's upstream sync), every touch to an existing file is a permanent,
recurring cost on every future sync; the split above minimizes that surface
to four small, low-churn, easily-reapplied edits and puts everything else in
new files a sync can never silently destroy.

### Key design decisions

- **Dedup key** (`database/pnl_db.py::make_dedup_key`): prefers the
  broker's own per-fill `tradeid` (now correctly emitted - see the
  2026-09-06 tradebook fix above); falls back to a composite key with
  numeric fields normalized to fixed-precision strings before hashing, so
  `100` (capture, typed by the broker mapping) and `"100"` (CSV import,
  typed by the CSV parser) hash identically instead of silently
  double-counting the same fill.
- **Capture job bypasses Analyzer/sandbox mode entirely**
  (`services/pnl_capture_service.py::capture_today_trades` calls
  `get_tradebook(auth_token=..., broker=...)`, never the `api_key=` path):
  the `api_key=` path reroutes into simulated sandbox trades whenever
  Analyzer mode is toggled on, which must never enter a real-money ledger.
- **CSV column mapping is broker-agnostic and case/spacing-insensitive**
  (`restx_api/pnl_history.py::_normalize_csv_row`), including combining a
  split `Trade Date` + `Order Execution Time` pair into one timestamp - the
  exact gap that originally motivated using the tradebook instead of
  Zerodha's raw P&L CSV export in the first place.

### Verification

- `python -m py_compile` on every new/touched file - clean.
- `utils/pnl_fifo.compute_realized_pnl` checked against a hand-computed
  multi-lot, multi-day FIFO scenario (partial fills, a loss on the second
  day) - matched exactly (₹1000 + ₹160 − ₹210 = ₹950).
- `database/pnl_db.py`: schema creation on a throwaway SQLite file, a
  round-trip insert, and `make_dedup_key` producing an identical key across
  `int`/`float`/`str` quantity and price inputs.
- `services/pnl_capture_service.py`: `PnlCaptureScheduler.init()` against a
  throwaway `openalgo.db` - jobstore table created alongside Flow's and
  Historify's, cron job registered with the correct 16:00 IST trigger.
- `restx_api/__init__.py`: full blueprint registered on a throwaway Flask
  app - confirmed `/api/v1/pnl/history`, `/api/v1/pnl/import`, and
  `/api/v1/pnl/symbols` all resolve with no collision.
- Full round trip: CSV rows (Zerodha-shaped headers, split date/time
  columns) -> `_normalize_csv_row` -> `import_trades_csv` -> re-import of
  the same rows is a no-op (dedup) -> `get_pnl_history` -> correct realized
  P&L. This caught and fixed two real bugs before they shipped: a
  leftover-variable `NameError` in `import_trades_csv`, and the CSV header
  normalizer not handling space/hyphen-separated headers or a split
  trade-date/execution-time column pair.
- **Not verified**: against any real broker account or VM (none available -
  fork-only feature built without a live market/VM to test against); the
  CSV column-alias list against a real exported file from either broker
  (Zerodha's shape is remembered from an earlier session, not re-checked
  here; Kotak's has never been checked against a real file at all).

### Update 2026-09-06 (same day): deployed to acc1, then a nav follow-up

Deployed to acc1 (commits `d4fdf061b` feature + `cfe5cbfe2` dist rebuild,
fast-forwarded onto `upgrade-main-2026-09` and pushed to `fork`). VM was
`TERMINATED` (off-hours, Sunday 04:xx IST) - started via `gcloud compute
instances start`, confirmed clean `git status` and no local drift before
fast-forwarding its checkout. Full procedure per
`reference_openalgo_upgrade_skill`/`project_openalgo_versions` memory:
fetch+checkout, `uv pip install` (149 packages, no new deps needed), 28/28
migrations passed, `chown www-data`, service restart - clean, no errors.
Verified live: `db/pnl.db` created with both tables, `pnl_apscheduler_jobs`
has 1 registered job (the daily capture cron), served `TradeBook-*.js`
bundle contains the new import strings.

After seeing it live, user asked for two more things - both built, tested,
and **deployed to acc1** the same day (commits `3f2ae556a` feature +
`572388185` dist rebuild, restarted clean, `PnlHistory-*.js` confirmed
present on disk and in the served bundle):

1. A **Reports** dropdown in the main navbar (next to Tools), mirroring
   Zerodha Console's own Reports menu - Tradebook and P&L as its two
   options. See `docs/design/56-pnl-history/README.md`'s new "Navigation
   and the P&L History page" section for the full breakdown
   (`navigation.ts`'s new `children` field, `Navbar.tsx`'s dropdown
   rendering, the mobile-sheet flattening fix, and why `navItems`' length-9
   test needed no changes).
2. `frontend/src/pages/PnlHistory.tsx` (new): the actual P&L History report
   page this whole feature was building toward - date range in, `GET
   /api/v1/pnl/history` out, summary cards + daily table + closed-trades
   table.

**Same-day follow-up #2**: comparing the live page against Zerodha
Console's own filter row, user asked for the missing **Segment** (Equity /
Futures & Options) and **Symbol** filters. Symbol was already supported
server-side, just never wired to the UI; Segment is new both ends - see
`docs/design/56-pnl-history/README.md`'s "Segment and Symbol filters"
subsection for the exchange-set reasoning (reuses
`utils.constants.FNO_EXCHANGES` rather than a second hand-rolled mapping).
Built, locally verified (a dedicated equity-vs-F&O split test: ₹100
equity + ₹5000 F&O = ₹5100 combined, matching exactly), and **deployed to
acc1** (commits `7353569db` feature + `7998bfd7c` dist rebuild, restarted
clean, served bundle confirmed containing the new filter strings).

**Same-day follow-up #3**: user clarified the original intent - the Upload
feature was meant to make Tradebook itself show historical data, not just
feed a separate P&L report. Tradebook now has the same Segment/Symbol/
Date-range row as P&L History; moving the date range off "today" switches
it from the existing live broker call to a new `GET /api/v1/pnl/trades`
(raw ledger rows, no FIFO - see `docs/design/56-pnl-history/README.md`'s
"Tradebook becomes historical too" subsection for the live-vs-historical
data-source switch and why it's needed - today's trades aren't in the
ledger until the 16:00 IST capture job runs). Also added the previously-
missing **Trade ID** column (already correctly emitted end-to-end since
the tradebook fix, just never rendered). Built, locally verified
(`get_pnl_trades` tested directly - correct rows, correct segment split,
correct descending order; `tsc -b`/`biome`/`npm run build` all clean), and
**deployed to acc1** (commits `6a8682ab5` feature + `c3eefe6a1` dist
rebuild, restarted clean, served bundle confirmed containing the new
"Trade ID"/`pnl/trades` strings).

**Same-day follow-up #4**: two more user-requested changes, landing
together. (1) Segment expands from two query-time-only values
(equity/fno, the latter bundling currency+commodity+crypto) to five real
values matching Zerodha Console's own list - Equity, Futures & Options,
Currency, Commodity, Mutual Funds - and becomes a **stored column** on
`pnl_trades` (`derive_segment(exchange)`, computed once at write time by
both writers) rather than a filter recomputed from exchange on every read.
(2) The store itself renamed `db/pnl.db` -> `db/tradebook.db`
(`PNL_DATABASE_URL` -> `TRADEBOOK_DATABASE_URL`) - it only ever held the
raw fill ledger, never a computed P&L value, so the old name was
misleading. Full reasoning, the exchange->segment mapping, the migration
approach, and the frontend Segment-type sharing all in
`docs/design/56-pnl-history/README.md`'s "Segment and Symbol filters"
subsection (rewritten, not just appended to). Built, locally verified
(migration tested against a simulated pre-existing table - confirmed it
adds the column and index correctly; `derive_segment` checked against
every mapped exchange plus unmapped ones; a three-way equity/currency/
commodity split test summing correctly; schema validation for all five
values), and **deployed to acc1** (commits `2f6a019b5` feature +
`4fe123a32` dist rebuild; the old empty `db/pnl.db` was removed after
confirming 0 rows, `db/tradebook.db` confirmed created fresh with
`segment` already in its schema).

**Same-day follow-up #5 - first real click-test, first real bug**: user
uploaded an actual ~1300-row Zerodha tradebook CSV export and got a
generic "Failed to import CSV" toast. `nginx` access log showed
`POST /api/v1/pnl/import` -> 400, 77 bytes - reproduced locally as
Marshmallow's `{"apikey": ["Missing data for required field."]}` exactly.
Root cause confirmed by reading axios's own source
(`node_modules/axios/lib/defaults/index.js`,`AxiosHeaders.js`): the
`apiClient` axios instance's default `Content-Type: application/json`
header made `transformRequest` `JSON.stringify` the FormData body instead
of passing it through as multipart - the original code comment's
assumption ("axios detects this and lets the browser set the boundary")
was wrong specifically because of that instance-level default. See
`docs/design/56-pnl-history/README.md`'s "Real bug found on first real
upload" subsection for the full trace. Fix: `headers: { 'Content-Type':
undefined }` on that one call, verified against `AxiosHeaders.js`'s merge
logic to actually clear the default (only a literal `false` blocks the
overwrite). Also fixed `TradeBook.tsx`'s import error handler to surface
the real backend message (matching the existing `ActionCenter.tsx`
pattern) instead of a hardcoded string - this bug's own error message
would have pointed straight at the real cause if that had been in place
from the start. `tsc -b`/`biome`/`npm run build` all clean, and
**deployed to acc1** (commits `cf974b60d` fix + `8068fe6ec` dist rebuild,
restarted clean).

**Same-day follow-up #6**: two more small UX asks after the fix landed.
(1) Tradebook's default date range changes from today/today to the last 7
days (start = today-7, end = today) - matching the Zerodha Console
reference, and meaning `isHistorical` is now `true` by default, so the
page opens on the ledger view rather than the live-today view. (2) A
"Fetch" button, matching `PnlHistory.tsx`'s pattern exactly, added next to
the date filters. This changes the auto-fetch behavior too: previously,
editing any filter immediately re-fetched (since the mount effect
depended on `fetchTrades`, whose identity changes on every Segment/
Symbol/date edit) - now data only auto-loads once on mount (effect
depends on `[apiKey]` instead, flagged with a `biome-ignore` comment
rather than silently disabling the rule project-wide), and "Fetch" is the
explicit trigger afterward. The existing header "Refresh" button is
unchanged. `tsc -b`/`biome`/`npm run build` all clean, **deployed to
acc1** (commits `d5bbf157c` fix + `6045c9add` dist rebuild, verified via
`git log`, a `grep -c` hit on the deployed `TradeBook-*.js` bundle, and a
clean `journalctl` with no new errors).

**Same-day follow-up #7**: `PnlHistory.tsx` was showing the Daily
Breakdown table and the Closed Trades table stacked at once. User asked
for a toggle so only one shows at a time - matching Zerodha Console's own
P&L report (Day-wise vs Scrip-wise, never both). Implemented with the
existing `Tabs`/`TabsList`/`TabsTrigger` primitives
(`frontend/src/components/ui/tabs.tsx`, already in the design system,
unused until now) - a `view: 'day' | 'trade'` state var picks which Card
renders, defaulting to `'day'`. Purely a client-side render switch: both
`daily` and `closedTrades` are already in state from the last Fetch, so
no new request fires on tab switch. `tsc -b`/`biome`/`npm run build` all
clean, **deployed to acc1** (commits `4e491b136` fix + `65b4dc890` dist
rebuild, verified via `git log`, a `grep -c` hit on the deployed
`PnlHistory-*.js` bundle for "Day-wise", a 200 from `curl` against
`/pnl-history`, and a clean `journalctl` aside from the same recurring
`InvalidStateError` WebSocket-shutdown noise seen on every restart this
whole session).

**Same-day follow-up #8**: user asked about a heat map seen on a Zerodha
Console screenshot. Confirmed via Zerodha's own support docs (fetched
directly, not guessed) there are two separate ones - the P&L report's
green/red-by-realized-P&L map, and the Tradebook report's blue-by-
trade-count map (the user asked about this second one specifically after
the first). Built both, sharing one new layout component:
`frontend/src/components/reports/CalendarHeatmap.tsx` (new) - takes
`days: {date, value, tooltip}[]` + a `colorFor(value, maxAbs)` function,
handles month enumeration and calendar-grid rendering once. `PnlHistory.
tsx` feeds it `daily` (green/red, always visible above the Day-wise/
Trade-wise toggle - user's explicit placement choice over a third tab).
`TradeBook.tsx` feeds it `sortedAndFilteredTrades` grouped by day via a
new `dateKeyOf` helper (blue, above the Trades Table). See
`docs/design/56-pnl-history/README.md`'s new "Heat maps" subsection for
the full color-scale and timezone-handling detail. `tsc -b`/`biome`/
`npm run build` all clean, **deployed to acc1** (commits `50810e9ef` fix +
`7b510577e` dist rebuild, verified via `git log`, a `grep -c` hit on both
deployed bundles for "Heat Map", confirmed the `/pnl-history` 404-via-curl
is Flask's own deliberate SPA-fallback behavior for unmatched React
routes - not a regression - by reading the `app.py` 404 handler directly,
and a clean `journalctl` aside from the same recurring `InvalidStateError`
noise). VM stopped after, per explicit user request, confirmed safe
(Sunday, market closed).

**Same-day follow-up #9**: user asked to merge P&L History's trade-level
rows by symbol - "I think all the brokers follow this." Confirmed via web
search this is the real Scrip-wise convention (Zerodha's own Tax P&L
equity sheet reports buy value/sell value/P&L per scrip, not per lot).
The second tab (built in follow-up #7 as a flat per-lot list, labeled
"Trade-wise") is now `scripRows` - a `useMemo` aggregation over
`closedTrades` grouped by `symbol|exchange|product`, using each lot's
`entry_action` to know which leg is the buy leg vs sell leg (a `BUY`-entry
lot is a long: buy value = entry, sell value = exit; a `SELL`-entry lot is
a short: reversed) - summed into total quantity, buy value, sell value,
trade count, and net realized P&L per scrip. Tab renamed "Trade-wise" ->
"Scrip-wise"; the table's old per-lot Entry/Exit price columns were
dropped in favor of Buy Value/Sell Value/Trades, since a single price
stops being meaningful once multiple lots merge into one row. `tsc -b`/
`biome`/`npm run build` all clean, **deployed to acc1** (commits
`5012436d6` fix + `cf16ab407` dist rebuild, verified via `git log` and a
`grep -c` hit on the deployed `PnlHistory-*.js` bundle for "Scrip-wise").

**Same-day follow-up #10 - strategy attribution, a correction turned into
a same-day build**: user asked to discuss bringing this feature's tagging
into AlgoMirror too. That discussion is the one documented at length in
AlgoMirror's `KNOWN_ISSUES.md` item #8 - short version: OpenAlgo already
has a real, already-running strategy book
(`database/strategy_book_db.py` + `subscribers/strategy_book_subscriber.py`,
built for Flow, but fed by the **generic** `order.placed`/`order.update`
event-bus topics every order publishes) that tags every SkyShieldAT order
by strategy automatically, right now - an earlier claim in this same
conversation that the strategy name was discarded was wrong, caught and
corrected before any code was written against it, then verified directly
against a real account's `openalgo.db` (54 real `strategy_positions`
rows, real strategy names, persisting across days). The actual gap was
narrower: nothing exposed this data, and `PnlTrade` had no `strategy`
column.

Built the same day, "everything at once" per explicit user direction:
- **`PnlTrade.strategy` column** (`database/pnl_db.py`, same migration
  pattern as `segment`) - backfilled at capture time (and CSV import time)
  by joining each fill's `orderid` against
  `strategy_book_db.get_order_tag()` (already existed, previously only
  called internally by the strategy book's own fill-booking code). Also a
  third pre-filter alongside segment/symbol
  (`_parse_range_and_build_query`) - applied to `PnlTrade` rows before
  FIFO matching runs, so a strategy-filtered `get_pnl_history` response is
  single-strategy by construction with zero changes to
  `utils/pnl_fifo.py` itself.
- **`GET /api/v1/pnl/strategy-legs`** (new) - thin read wrapper over
  `strategy_book_db.get_strategy_legs()`. "Holdings, per strategy"
  already computed server-side (quantity/average price/cumulative
  realized P&L per leg) - not derived from `pnl_trades`/FIFO at all.
- **`PATCH /api/v1/pnl/trades/<id>/strategy`** (new) - manual fallback for
  CSV-imported history and anything placed with no `orderid` to
  automatically join against (a manual buy placed directly in a broker's
  own app, for instance). `PnlHistory.tsx` gained a Strategy filter +
  a "Strategy Positions" table reading the new endpoint; `TradeBook.tsx`
  gained a Strategy filter and a per-row inline tag editor on historical
  rows, `id`/`strategy` added to both the `Trade` type and
  `get_pnl_trades`'s response for the editor to address a specific row.
- Verified: a real backend script (temp SQLite files for both
  `tradebook.db` and `openalgo.db`, seeding a real `record_order_tag`/
  `apply_fill` pair) confirms the migration, the capture-time lookup, the
  strategy pre-filter, the manual tag endpoint, and `get_strategy_legs`
  all work end-to-end against real writes/reads, not just against mocks.
  `tsc -b`/`biome`/`npm run build` all clean. A full Flask app boot
  couldn't be exercised locally (background schedulers block on live
  broker network calls unavailable in this dev environment - same
  limitation hit testing AlgoMirror's `create_app()` earlier), so route
  wiring itself relies on matching the exact `@api.route`/`Resource`
  pattern of three already-working sibling endpoints in the same file,
  not a live HTTP round-trip. **Not yet deployed** as of this edit.
- **Found while verifying against a real account, not a bug**:
  `strategy_positions` already has a `'Holdings'` value (OpenAlgo's own
  Holdings page hardcodes `strategy="Holdings"` on a manual Add/Exit
  click, `frontend/src/pages/Holdings.tsx:1011`) and a real diverging
  `DonchianSwing`/`CREDITACC` quantity (a manual top-up placed outside
  OpenAlgo's own order flow - confirmed by the user, not a data bug).
  Both are exactly the class of gap the "reconciliation, not replacement"
  framing in AlgoMirror's `KNOWN_ISSUES.md` #8 exists for.
- **AlgoMirror side, same round**: `ExtendedOpenAlgoAPI.strategy_legs()`/
  `set_trade_strategy()`, `compute_combined_strategy_legs()` (merges legs
  by strategy+symbol+exchange+product across accounts with weighted-
  average cost - same merge shape as the existing Scrip-wise merge, keyed
  by strategy too), two new routes
  (`/trading/api/strategy-legs-combined`, `/trading/api/set-trade-strategy`),
  a new "Strategy Positions" section on `pnl_history.html`, and a Strategy
  filter + manual-tag column on `tradebook.html`. A real unit test
  confirms two synthetic accounts' `DonchianSwing`/`INFY` legs merge into
  one row with correctly weighted-averaged cost - the exact
  same-symbol-two-accounts case originally discussed. Full detail in
  AlgoMirror's own `KNOWN_ISSUES.md` item #8 and its git history.

### Next steps

1. User review of this round's diff before committing it (standing rule) -
   the nine rounds above are already committed and deployed; this is the
   next, still-pending piece, on both repos.
2. Deploy this round to acc1 (VM currently stopped - start it first) -
   OpenAlgo backend/frontend and AlgoMirror both need the deploy.
3. Have the user retry the real CSV upload that originally failed under
   the multipart bug - still the first genuine end-to-end click test of
   the whole feature, still unconfirmed as of this edit.
4. Once upload succeeds, click-test the Reports dropdown, the P&L History
   page (Day-wise/Scrip-wise toggle + its heat map + the new Strategy
   filter/Strategy Positions table), all five Segment values in both
   filter rows, Tradebook's historical mode + Trade ID column + its own
   heat map + the new Strategy filter/manual tag editor, the 7-day
   default, and the Fetch button, against the newly-imported real data.
5. Re-run `npm run build` immediately before this round's deploy commit
   (reverted from the working tree after confirming it builds, same reason
   as every prior round).
6. Verify one real daily capture run end-to-end on acc1, then acc2, then
   acc3 (Kotak) - acc3 first exercises the Kotak CSV-import column mapping
   for real, and is the only account with a real commodity/currency
   segment likely to appear given Kotak's broader instrument access.
   Monday market open, by explicit user decision (Sunday deploy,
   fix-if-needed live rather than delaying further). Also the first real
   chance to confirm the strategy backfill picks up real fills as they're
   captured, not just the synthetic seed data the verification script used.
7. Confirm the deployed `PnlTrade.strategy` migration runs cleanly against
   each account's already-populated `tradebook.db` (same
   `_migrate_add_segment_column` pattern, but never yet run against a real
   non-empty table on a live VM - only tested against a fresh temp DB).
