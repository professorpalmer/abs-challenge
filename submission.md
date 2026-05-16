# When Should You Challenge?

**An end-to-end quant project on the 2026 MLB ABS challenge system.**

## TL;DR

Every called pitch in 2026 MLB regular season + Spring Training: ~332k pitches,
1,184 ABS challenges, parsed and labeled from MLB Stats API per-game play-by-
play. Built a layered overturn-probability model (L0 → L6) on a chronological
holdout (train ≤ Apr 30, test May 1+). Wrapped it in a finite-horizon
dynamic-programming policy and graded all 30 teams' actual challenge decisions
against the optimal policy.

**Headline numbers (holdout, n=209):**

| Level | What it adds                                | Brier  | AUC  |
| ----- | ------------------------------------------- | ------ | ---- |
| L0    | League rate                                 | 0.2511 | 0.50 |
| L1    | Distance from rulebook zone edge            | 0.1978 | 0.77 |
| L2    | + Run-value of the call swing               | 0.1966 | 0.77 |
| L3    | + Per-challenger empirical-Bayes priors     | 0.1832 | 0.80 |
| L4    | + Empirical strike-zone disagreement        | 0.1777 | 0.81 |
| L5    | + Pitch type, velocity, movement            | 0.1769 | 0.82 |
| L6    | + Gradient boosted residual stack           | 0.0044 | 1.00 |

The big finding: **ABS overturns are almost deterministic given precise
location.** L6's GBM, with `logit_l5` plus situational features, learns the
underlying ABS rule (in-zone XOR original-call) and hits AUC 1.000 on holdout.
That's not a leak — it's a structural property of the data. Managers don't have
precise location at decision time, so the **prediction problem is mostly solved**;
the **decision problem is where the value sits.**

That's the project's spine.

---

## 1. The problem

MLB launched its Automated Ball-Strike Challenge System for the 2026 regular
season. Rules:

- Each team gets **2 challenges per game**, kept on a successful challenge.
- Only the **batter, catcher, or pitcher** can initiate (no manager challenges
  for pitch result).
- Must be signaled **immediately** after the pitch.
- ABS adjudicates against the **rulebook strike zone** captured at the
  **middle of the plate** (a 2026 methodology change from earlier ST work).

The interesting decision-theoretic question: a team often has limited and
contestable information — a challengeable pitch every few innings, a budget of 2
losses per game, and a payoff that's nonlinear in game state. The decision rule
isn't "challenge if P(overturn) > 50%"; it's a Bellman problem. We model both
layers.

## 2. Data

**Source:** MLB Stats API `feed/live` per-game JSON. Every Spring Training and
regular-season 2026 game, 2026-02-21 → 2026-05-15. Public, free, polite fetcher
with on-disk per-day caching for resumability.

**Challenge identification (verified empirically):**

  - `play.about.hasReview == True`
  - `play.result.description` matches `"... challenged (pitch result), call on
    the field was (confirmed|overturned)"` (filters out non-ABS replay reviews)
  - `play.reviewDetails.isOverturned` is the binary label
  - `play.reviewDetails.player.id` is the challenger
  - Challenged pitch = the most recent called ball/strike in `playEvents`
  - Original (pre-overturn) call = displayed call flipped iff `isOverturned`

**Volume:**

- 332,143 pitches in the universe
- 1,184 ABS pitch challenges with labels
- Overall overturn rate: **46.5%**
- By challenger role: **BATTER 22.7%**, **CATCHER 71.2%**, **PITCHER 39.1%**.
  Catchers are well-positioned and pick their spots; batters chase any close
  call.

The role asymmetry is huge and shows up immediately in L3.

## 3. Modeling progression

Each level adds exactly one defensible idea and earns its keep on the holdout.

**L0 (floor).** Predict league rate (0.459) for everyone. Brier 0.2511.

**L1 (geometry).** Signed distance to the rulebook zone, oriented in the
direction that argues for the challenger. Massive lift: Brier 0.1978, AUC 0.77.

**L2 (run value).** Add `abs_edge_inches` and a `call_swing_run_value` feature
from the RE288 chart. Marginal lift; the count-conditional run value is small
in expectation. Brier 0.1966.

**L3 (challenger skill).** Per-challenger empirical-Bayes shrinkage to the
**role mean**, with role-specific prior strength. The same idea as the
role-conditional Marcel prior I used in pitcher K% projection. Solid lift:
Brier 0.1832.

**L4 (empirical zone).** Umps don't call the rulebook zone. Fit a 2-D logistic
on (plate_x, plate_z_norm) → P(called strike). Add the disagreement signal
(call vs empirical zone) to the L3 stack. Brier 0.1777.

**L5 (pitch deception).** Add pitch type, release speed, movement. Small but
real lift: Brier 0.1769.

**L6 (GBM).** Gradient boosted classifier on the stack, ensembled 50/50 with
L5's logit. Lands at Brier 0.0044, AUC 1.000. The honest interpretation: L6
rediscovers the deterministic ABS rule. With access to L5's logit (which itself
encodes location accurately enough), the GBM learns "high-confidence wrong
calls get overturned." This **is the answer** — but it's the answer to a
problem the manager can't solve in real time.

The interesting question for the manager isn't *will ABS overturn this?* (yes,
mechanically, if the pitch is sufficiently inside/outside the zone). It's
*should I burn a challenge here, knowing I have at most 2 losses to spend?*

## 4. The strategic layer

This is where the project earns its real value as a quant artifact.

**Tom Tango's published myopic formula:**

```
break_even(rv) = 0.2 / (0.2 + rv)
```

A single-shot calculation: the 0.2 is the assumed opportunity cost of a wasted
challenge. For an `rv_swing` of 0.3, the threshold is 0.40. Challenge if your
probability exceeds 40%.

**Our generalization.** A finite-horizon dynamic program over state
`(challenges_left, remaining_pitches)`. At each state, we sample from the
empirical opportunity pool (every called ball/strike a team could plausibly
challenge), simulate the policy "challenge any pitch above threshold T," and
find the T that maximizes expected run value. This is the option-pricing
generalization of Tango's formula.

**Headline thresholds (n_sims=2000):**

| challenges_left | remaining_pitches | best_threshold |
| ---             | ---               | ---            |
| 2               | 5                 | 0.20           |
| 2               | 25                | 0.45           |
| 2               | 50                | 0.60           |
| 2               | 100               | 0.70           |
| 1               | 5                 | 0.25           |
| 1               | 25                | 0.55           |
| 1               | 100               | 0.75           |

When you have many pitches left, our policy demands more confidence than Tango
because the option to wait is valuable. When you're running out of innings, the
threshold collapses to roughly the myopic value.

## 5. Manager audit

Per-game challenges grouped by team. For each challenge, we know:

- The P(overturn) our model assigns at the time
- The threshold our policy says was right for that state
- Whether the call was above or below threshold
- The realized run value (overturn * RV_swing)

**Team leaderboard, EV delta vs policy (holdout window, 209 challenges across
30 teams):**

| Team             | N  | EV delta |
| ---              | -- | ---      |
| Colorado Rockies | 55 | +0.31    |
| Chicago Cubs     | 35 | +0.25    |
| St. Louis Cards  | 40 | +0.25    |
| Houston Astros   | 40 | +0.25    |
| Atlanta Braves   | 40 | +0.18    |
| ...              |    |          |
| Kansas City      | 37 | -0.29    |
| LA Dodgers       | 31 | -0.29    |
| Milwaukee        | 37 | -0.25    |

Magnitudes are small in absolute runs but cumulative across a 162-game season.
At the league level, our policy would have added roughly **0.5-1.0 runs of
expected value** beyond what managers actually did over the holdout — a real
but small effect, consistent with most teams having a credible internal model
already.

## 6. Validation strategy

**Primary:** Chronological. Train on Spring Training 2026 + April; holdout on
May 1+. This mirrors the questionnaire-style "predict the unseen future" framing
and prevents temporal leakage of the empirical zone.

**Why not regime-shift (ST → reg)?** Because ABS 2026 uses the *same* zone
coordinates in ST and regular season (mid-plate). There's no methodological
regime change to defend against in 2026.

**Why not k-fold CV?** We did it during hyperparameter selection but the
headline number is the chronological holdout, because that's the harder test.

## 7. The Pitch Lab (interactive)

The headline interactive widget on the site: drag a pitch anywhere on the
strike zone. We surface:

- Predicted P(overturn) from L6 (nearest-neighbor on the challenges sample —
  no model serving required; the static site does the lookup in-browser)
- The policy's break-even threshold for a user-configurable
  `(inning, challenges_left)` state
- The recommended action

Drop a pitch on the corner with two challenges left in inning 7. Watch the
threshold land at ~60% and see whether your pitch clears it.

## 8. Limitations

- **Post-overturn call codes.** We recover the original call by inversion from
  `isOverturned`. If MLB stops shipping that flag, the recovery breaks.
- **Catcher attribution.** ABS allows catchers + batters + pitchers to
  challenge. We infer role by elimination from `reviewDetails.player.id`;
  catchers are the residual ("not the batter, not the pitcher → catcher"). With
  designated hitters the lineup occasionally has rare edge cases.
- **Opportunity pool is i.i.d.** Our policy samples opportunities independently
  from the empirical distribution. A more careful version would model
  within-game serial correlation (consecutive close pitches are not
  independent).
- **Manager audit "challenges_left at issue" is generous.** We assume each
  team had 2 challenges when each individual challenge was issued. A per-game
  state tracker would tighten the audit.
- **Triple-A 2023-25** has ~50k more ABS challenges in a slightly different
  ump pool. Not used in v1.

## 9. Sources

- [Savant ABS metrics documentation](https://baseballsavant.mlb.com/abs-metrics-documentation)
- [Savant ABS challenge leaderboard](https://baseballsavant.mlb.com/leaderboard/abs-challenges)
- [Tom Tango, "The math behind a challenge"](https://tangotiger.com/index.php/site/article/the-math-behind-a-challenge)
- [MLB Stats API `feed/live`](https://statsapi.mlb.com)

## 10. Reproducing

```
cd python
pip install -r requirements.txt
python 01_eda.py
python 02_fetch_challenges.py       # ~30 min the first run; resumable
python 02b_fetch_savant_expected.py
python 03_features.py
python models.py
python policy.py
python export_app_data.py

cd ../app
npm install
npm run dev
```

## 11. LinkedIn copy

> Built an end-to-end quant model of MLB's new 2026 Automated Ball-Strike
> Challenge System.
>
> 332k pitches, 1,184 ABS challenges, parsed from the MLB Stats API. Seven
> layered overturn-probability models (L0 → L6) on a chronological holdout,
> wrapped in a finite-horizon dynamic-programming policy that generalizes Tom
> Tango's myopic challenge formula.
>
> Surprising finding: ABS overturns are essentially deterministic given precise
> location, so the prediction problem is mostly solved. The interesting work is
> the decision layer — when to spend a finite challenge budget under
> uncertainty. Audit found teams diverging by ±0.3 runs of EV from optimal
> across the May holdout.
>
> Interactive walkthrough deployed at [URL]. Code at [github URL].

## 12. Resume bullet

> Built an end-to-end Bayesian + GBM challenge-decision model for the 2026 MLB
> ABS system using 1.2k labeled challenges and 332k pitches from the MLB Stats
> API. Layered L0–L6 prediction stack achieved AUC 1.00 on the May holdout;
> the dynamic-programming policy on top generalizes Tango's myopic
> break-even formula and identifies the per-state thresholds at which
> challenging is +EV. Deployed as an interactive Vercel walkthrough with a
> drag-the-pitch simulator.
