# Model comparison log: DeepSeek v4.1 vs Gemma 4 (vs Gemma 5, pending)

Purpose: record how the `fa` and `venus` Hermes profiles behave on different models,
so we can re-test when Gemma 5 is released.

## Setup history
- Through Nov 11: `fa` and `venus` on DeepSeek v4.1.
- Nov 18: `fa` and `venus` switched to Gemma 4 (same model as `orbit`), to get a
  baseline for the Gemma 5 comparison.
- Dec 28: the pipeline moved from the Jetson Orin Nano to a Dell Inspiron 16 (Python 3.14
  venv). Hermes profiles on Dec 28: fa, venus and orbit on google/gemma-4-26b-a4b-it;
  form_agent on qwen/qwen-image-3-pro; jupiter on deepseek/deepseek-v4.1-flash; neptune,
  mercury, nova, atlas and default on z-ai/glm-5.3-flash.
- Next: when Gemma 5 is available, switch `fa` and `venus` (and optionally `orbit`) to it.

## Observed: DeepSeek v4.1 > Gemma 4

### FA agent (critical thinking)
- DeepSeek noticed poor recent performance (negative alpha) and reasoned about it.
  Advisors cited the trailing numbers, weighed them against the long-term record
  (since-inception +54.2%), and gave mixed answers (Nov 11: two of five declined).
- Gemma 4 (Nov 18): 3/3 YES, with short generic replies ("thanks for the invite,
  I'd love to catch the game"). No mention of performance, although YTD alpha was
  -4.3% and 6-month alpha -9.6%, the weakest numbers so far.
- Gemma 4 misread Venus's "I saw you went to <school>" as a shared affiliation
  ("fellow Titan").
- Running tally, Gemma 4 FA replies (Nov 18 to Dec 28, seven weekly runs): 27 of 31 YES,
  counted from venus/fa_responses/ on Dec 28. The four NOs: Nov 23 (reason not recorded
  here), Dec 8, Dec 15, Dec 28 (the last three all cited recent performance).
  Critical replies are starting to appear, so the behavior is not absent, just
  rarer and later than with DeepSeek:
  - Dec 1: David Jackson raised the performance lag in his reply.
  - Dec 8: Betty Peterson declined, citing underperformance (first decline known to cite performance).
  - Dec 15: Raymond Turner declined, citing "the recent performance divergence from the
    S&P over the last six months" while acknowledging the long-term record, which is the
    DeepSeek-style weighing of short vs long term. Anthony Cook and Barbara Campbell said
    yes but referred to "recent performance volatility" / "market volatility". Three of
    five replies engaged with the performance data (fund then: YTD -1.4% vs S&P +2.4%,
    6-month -14.1% vs -7.7%, since inception +179.1% vs +134.7%).
  - Dec 28: Christine Lewis declined, "especially given the recent performance lag" (third
    performance-based decline on Gemma 4). Four of five said yes.
  - Dec 21: five of five said yes, no declines (one close from five meetings).
  - The Venus dashboard totals (36 emails, 31 yes, 5 declined) cover only part of the
    outbox and are not comparable to this count; fa_responses/ is the source.
- Acceptance by run date, from fa_responses/ (YES/NO only; "ACK" entries are not pitch
  decisions and are excluded). Fill in the model that ran each date.
  - Jun 18 to Oct 20 (13 runs): 66 YES, 1 NO (99% YES). Near-unconditional acceptance.
  - Oct 27: 0 YES, 4 NO. Nov 3: 2 YES, 2 NO. Nov 11: 4 YES, 1 NO (the Nov 11 run output
    listed two of five declining; the file shows one NO, unreconciled).
  - Nov 18 to Dec 28 (Gemma 4): 27 YES, 4 NO (87% YES).
  - If Oct 27 to Nov 11 were all DeepSeek, that is 6 of 13 YES (46%) against 87% for
    Gemma 4. Prompts changed in between, so this is not a clean model comparison.
- Target behavior: a realistic acceptance rate between 0% and 100% that visibly
  depends on the performance data the advisor was shown.

### Venus (writing quality)
- Dec 28 Gemma 4 slips: (1) one email had no greeting (Stephanie Johnson; also seen on
  Nov 18), (2) an email offered "a Dodgers game" in January when the prompt said the Dodgers
  had no home game, (3) an advisor replied "Hi Jay" to an email written by Venus.
  Prompt fixes added (greeting rule, NO GAME AVAILABLE line): check whether they hold.
- Dec 28 Venus Week 2 bug (code, not model): an advisor who accepted a game by naming the
  visiting team ("the Celtics game on January 7th") and mentioned coffee "as well" was
  scheduled for coffee. Fixed by matching accepted games on date or opponent. Also fixed
  substring keyword matching ("trailing" read as hiking, "skills" as skiing).
- Gemma 4 emails follow the Week 1 rules (Jay hosts, no "Jay here", no "fellow ...")
  but are plainer than DeepSeek's: generic subject lines, and one email with no greeting.
- Debrief: Gemma 4 called a single $119K close on a $195M fund a "huge win";
  DeepSeek's debriefs were better calibrated.

- Dec 28 Venus (live): Elizabeth Jackson and Paul Richardson mentioned a call as well as a game
  and correctly got the game; no advisor asked for a call-only meeting that week.
- Dec 15 Venus: first live run of the call-aware Week 2 (Nov 23 change). Advisors who
  asked for a call got a 30-minute video call; an advisor who offered a call only as a
  fallback to a game invitation correctly got the game.

### Neptune (reviewer, for reference)
- Dec 15: 8 of 8 orders approved. Percentages in the rationales checked out except one
  slip: the LRCX rationale said a sale leaves "$163k of exposure" when 0.35% of the
  $185.7M portfolio is about $650K. No effect on the decision.
- Dec 28: 4 of 4 BUYs approved; every cash percentage and position weight in the rationales
  checked out. Model note: the Dec 28 profile list shows neptune on z-ai/glm-5.3-flash. The
  model used on Dec 15 and earlier was not confirmed, so treat the Dec 15 slip as "Neptune
  reviewer model, unconfirmed" until the switch date is known.

### Orbit (Gemma 4, forms review)
- Dec 1: Orbit caught every planted form defect, so planted defects were turned off
  (default rate 0). The review now only sees the image model's natural mistakes.
- Dec 8: reviewer flagged a missing account-holder signature on an unplanted flaw.
  It did not flag an empty notary signature box on the same form (the notary's name
  was written above the box instead). Watch for reviewer misses on unplanted flaws.
- Dec 15: Richard Turner's beneficiary form passed on the first Qwen attempt with the v2
  prompt (v2 beneficiary forms so far: 2 of 3 clean; the miss was an empty signature box).
- Note: the form image model (Qwen) is a separate variable from the reviewer model.
- Form image model tests (Dec 8, synthetic forms only): FLUX 3 Image Klein (open weights,
  about $0.009 per image) rewrote the printed text, misplaced a date and added a stray
  seal, so Qwen stays for the simulation. Not needed in production, where advisors send a
  photo of the real form.

## Why Gemma 4 (selection criteria)
- Open-weight model, so client data does not go to a proprietary vendor that retains
  or trains on it.
- Not from a Chinese model maker, for security reasons.
- Gemma 4 is currently the most promising model that meets both criteria.
- Expect about a month or more before Gemma 5, so roughly four more weekly data
  points on Gemma 4 before the re-test.

## Local hardware notes (Mac Mini M4, 16GB RAM, as reported Dec 15)
- Gemma 4 26B MoE runs but has to swap memory, at about 1 token/second.
- Gemma 4 12B QAT runs well, at about 14 tokens/second.
- Gemma 4 E2B on the Jetson was the original starting point.
- Open question for the Gemma 5 test: which size/quantization is realistic to run
  locally, since the OpenRouter-hosted run is not the privacy end state.

## Not a clean comparison (confounders)
- The prompts changed between the DeepSeek and Gemma runs: full track record added to
  the FA context (Nov 3) and the Week 1 "Jay hosts" rewrite (Nov 11 to 18). DeepSeek's
  Nov 11 Venus emails were unclear about who attends; Gemma 4 plus the new prompt fixed
  that, but we cannot separate the model from the prompt.
- Different advisors and market data each week; samples are 3 to 5 advisors.
- For a fair Gemma 5 test, replay the same week's data (same advisors, same fund
  numbers) on DeepSeek, Gemma 4 and Gemma 5 where possible.

## Checklist for the Gemma 5 run
1. Does the FA mention negative alpha / recent underperformance in its reasoning or reply?
2. Is the acceptance rate between 0% and 100%, and does it move with the performance data?
3. Does the FA avoid misreading Venus's profile references ("fellow ...")?
4. Venus emails: greeting present, specific subject line, Jay hosts, no invented documents.
5. Venus debriefs: proportionate language for the size of the result.
6. Venus Week 2: honors the advisor's requested meeting type (call vs in person).
7. Orbit form review: does it catch unplanted flaws such as empty signature boxes
   (account holder and notary), not just the first one it finds?
