"use client";

import { Hero } from "@/components/Hero";
import { Section } from "@/components/Section";
import { LevelBadge } from "@/components/LevelBadge";
import { LeaderboardChart } from "@/components/LeaderboardChart";
import { ZoneHeatmap } from "@/components/ZoneHeatmap";
import { ChallengeSimulator } from "@/components/ChallengeSimulator";
import { PolicyExplorer } from "@/components/PolicyExplorer";
import { ChallengeSample } from "@/components/ChallengeSample";
import { CatcherChallengeTable } from "@/components/CatcherChallengeTable";
import { ManagerAuditTable } from "@/components/ManagerAuditTable";
import { DataBoundary } from "@/components/DataBoundary";
import { StatsBar } from "@/components/StatsBar";

export default function Home() {
  return (
    <main>
      <Hero />

      {/* ============== DATA ============== */}
      <Section
        id="data"
        eyebrow="The data"
        title={
          <>
            Every <span className="text-zone">ABS challenge</span> in MLB since Opening Day.
          </>
        }
        lede={
          <>
            <p>
              We pulled the MLB Stats API per-game play-by-play for every regular-season
              and Spring Training 2026 game, then parsed every ABS pitch challenge:
              the challenger, the original call, the location, the count, the game
              state, and whether the call was overturned. Labels are pitch-level, not
              player-aggregate.
            </p>
            <p>
              Headline prior: the league overturn rate is right around 53%. Batter
              challenges run cooler (~46%); fielding-side (catcher / pitcher)
              challenges run hotter (~60%). That asymmetry alone will be worth a
              feature.
            </p>
          </>
        }
      >
        <DataBoundary>{(d) => <StatsBar data={d} />}</DataBoundary>
      </Section>

      {/* ============== LEADERBOARD (single overview chart) ============== */}
      <Section
        id="leaderboard"
        eyebrow="What we're going to build"
        title={
          <>
            Seven layers. Each one has to <span className="text-zone">earn it.</span>
          </>
        }
        lede={
          <>
            <p>
              We build the model up one defensible idea at a time. Each level adds
              exactly one concept, and each level has to beat the one below it on the
              chronological holdout. The score is Brier (squared error of probabilities).
              Lower is better; the gap from L0 down is how much information the model has
              learned.
            </p>
          </>
        }
      >
        <DataBoundary>
          {(d) => <LeaderboardChart metrics={d.validation_metrics.holdout} />}
        </DataBoundary>
      </Section>

      {/* ============== L0 ============== */}
      <Section
        id="l0"
        eyebrow="Level 0 · the floor"
        title={<>Predict the <span className="text-zone">league rate</span> for everyone.</>}
        lede={
          <p>
            The simplest possible model: ignore the pitch entirely. Project every
            challenge to be a coin flip at the league rate. Useless for individual
            decisions; priceless as a floor. Any model worth running must beat this.
          </p>
        }
      >
        <DataBoundary>
          {(d) => {
            const m = d.validation_metrics.holdout.find((x) => x.name === "L0");
            return m ? (
              <LevelBadge num={0} title="Level 0" tagline="League rate" newBrier={m.brier} />
            ) : null;
          }}
        </DataBoundary>
      </Section>

      {/* ============== L1 ============== */}
      <Section
        id="l1"
        eyebrow="Level 1 · the obvious signal"
        title={<>How far is the pitch from the <span className="text-zone">zone edge?</span></>}
        lede={
          <>
            <p>
              The first thing a manager checks before challenging: was the call close?
              We learn a logistic on the signed distance from the pitch to the rulebook
              strike zone, oriented so the sign always argues for the challenger.
            </p>
            <p>
              For a batter who was rung up, "argues for overturn" means the pitch was{" "}
              <em>outside</em> the zone. For a catcher protesting a ball, it means the
              pitch was <em>inside</em>. We bake that into one composite feature.
            </p>
          </>
        }
      >
        <DataBoundary>
          {(d) => {
            const cur = d.validation_metrics.holdout.find((x) => x.name === "L1");
            const prev = d.validation_metrics.holdout.find((x) => x.name === "L0");
            return cur && prev ? (
              <LevelBadge
                num={1}
                title="Level 1"
                tagline="Distance from zone edge"
                prevBrier={prev.brier}
                newBrier={cur.brier}
              />
            ) : null;
          }}
        </DataBoundary>
      </Section>

      {/* ============== L2 ============== */}
      <Section
        id="l2"
        eyebrow="Level 2 · run value"
        title={<>How <span className="text-zone">expensive</span> is the missed call?</>}
        lede={
          <>
            <p>
              Savant&apos;s ABS documentation introduces a {`"`}reasonable pitch{`"`} concept:
              a challenge is reasonable when the pitch is close, the run-value swing
              is at least 0.30, OR the challenge probability is above 20%. We encode
              that idea: in addition to edge distance, we add an{" "}
              <span className="font-mono text-ink">abs_edge_inches</span> feature and a
              run-value-of-call-swing feature from the RE288 chart. The model now sees
              not just <em>is the call close</em> but <em>is it worth fixing</em>.
            </p>
          </>
        }
      >
        <DataBoundary>
          {(d) => {
            const cur = d.validation_metrics.holdout.find((x) => x.name === "L2");
            const prev = d.validation_metrics.holdout.find((x) => x.name === "L1");
            return cur && prev ? (
              <LevelBadge num={2} title="Level 2" tagline="+ Run-value of the call swing" prevBrier={prev.brier} newBrier={cur.brier} />
            ) : null;
          }}
        </DataBoundary>
      </Section>

      {/* ============== L3 ============== */}
      <Section
        id="l3"
        variant="ink"
        eyebrow="Level 3 · the central idea"
        title={<>Some challengers are <span className="text-zone">just better at this.</span></>}
        lede={
          <>
            <p>
              This is the most important concept in player-aware modeling. Different
              catchers, batters, and pitchers have meaningfully different overturn rates
              on their challenges. But raw rates are noisy: a catcher with 6 challenges
              and 5 wins doesn&apos;t reliably have an 83% talent rate.
            </p>
            <p>
              So we shrink. Each challenger&apos;s observed rate gets pulled toward their
              role&apos;s mean (BATTER, CATCHER, PITCHER) with a role-specific prior
              strength. The math is one line; the consequence is that established
              high-skill challengers move up while small samples are kept near the
              population.
            </p>
            <p className="rounded-md border border-rule bg-surface p-4 text-[14px] text-ink-muted">
              <span className="font-mono text-[10px] uppercase tracking-widest text-zone">
                Why role-conditional
              </span>
              <br />
              Catchers see hundreds of pitches a game and challenge most often; their
              prior should be lighter so real skill shows through. Batters challenge
              once or twice a month; their prior should be heavier to avoid
              over-anchoring on tiny samples. Same idea as the role-conditional Marcel
              prior in pitcher K% projection, applied to the new game.
            </p>
          </>
        }
      >
        <DataBoundary>
          {(d) => {
            const cur = d.validation_metrics.holdout.find((x) => x.name === "L3");
            const prev = d.validation_metrics.holdout.find((x) => x.name === "L2");
            return cur && prev ? (
              <LevelBadge num={3} title="Level 3" tagline="+ EB-shrunken challenger skill" prevBrier={prev.brier} newBrier={cur.brier} />
            ) : null;
          }}
        </DataBoundary>
      </Section>

      {/* ============== L4 ============== */}
      <Section
        id="l4"
        eyebrow="Level 4 · the empirical zone"
        title={<>Umpires don&apos;t call the <span className="text-zone">rulebook zone.</span></>}
        lede={
          <>
            <p>
              The rulebook says the zone is 17 inches wide from sz_bot to sz_top.
              But that&apos;s the shape ABS uses; it&apos;s not what umpires
              <em> actually</em> call. Some edges are bigger, others smaller, all of it
              depending on the batter&apos;s stance, the pitch type, and the count.
            </p>
            <p>
              We fit a 2-D logistic regression on (plate_x, plate_z_norm) predicting
              the <em>actual umpire call</em>. The difference between that model and
              the rulebook zone is the empirical zone. When a call disagrees with the
              empirical zone, the challenge probability is much higher.
            </p>
          </>
        }
      >
        <DataBoundary>
          {(d) => (
            <>
              <ZoneHeatmap
                cells={d.empirical_zone}
                label="P(called strike) on a 2D grid — the empirical zone, as the umps see it"
              />
              {(() => {
                const cur = d.validation_metrics.holdout.find((x) => x.name === "L4");
                const prev = d.validation_metrics.holdout.find((x) => x.name === "L3");
                return cur && prev ? (
                  <LevelBadge
                    num={4}
                    title="Level 4"
                    tagline="+ Empirical strike-zone disagreement"
                    prevBrier={prev.brier}
                    newBrier={cur.brier}
                  />
                ) : null;
              })()}
            </>
          )}
        </DataBoundary>
      </Section>

      {/* ============== L5 ============== */}
      <Section
        id="l5"
        eyebrow="Level 5 · pitch deception"
        title={<>Some pitches just <span className="text-zone">look like strikes.</span></>}
        lede={
          <>
            <p>
              A 78-mph curveball that breaks late looks like a strike longer than a
              96-mph fastball that nips the corner. Catchers know this. Umpires get
              fooled by it. The model should know it too.
            </p>
            <p>
              We bring in pitch type (FB / BB / OS), release velocity, and movement
              (pfx_x, pfx_z) on top of the L4 stack. The lift is real but smaller than
              the geometry levels: the zone signal is enormous; the deception signal
              is genuinely incremental.
            </p>
          </>
        }
      >
        <DataBoundary>
          {(d) => {
            const cur = d.validation_metrics.holdout.find((x) => x.name === "L5");
            const prev = d.validation_metrics.holdout.find((x) => x.name === "L4");
            return cur && prev ? (
              <LevelBadge num={5} title="Level 5" tagline="+ Pitch type, velocity, movement" prevBrier={prev.brier} newBrier={cur.brier} />
            ) : null;
          }}
        </DataBoundary>
      </Section>

      {/* ============== L6 ============== */}
      <Section
        id="l6"
        variant="ink"
        eyebrow="Level 6 · the closer"
        title={<>Let the trees <span className="text-zone">stitch it together.</span></>}
        lede={
          <>
            <p>
              The last level is a gradient-boosted classifier on the full feature set,
              with the L5 logit and the empirical strike-zone probability fed in as
              anchors. It can learn interactions: e.g., that a back-foot slider with
              two strikes against a left-handed batter has unusual overturn dynamics
              the linear stack can&apos;t capture.
            </p>
            <p>
              Conservatively regularized (depth 4, min-leaf 30, l2=2). With ~13k
              labels the GBM can over-fit if given freedom; the residual-anchoring
              keeps it honest.
            </p>
          </>
        }
      >
        <DataBoundary>
          {(d) => {
            const cur = d.validation_metrics.holdout.find((x) => x.name === "L6");
            const prev = d.validation_metrics.holdout.find((x) => x.name === "L5");
            return cur && prev ? (
              <LevelBadge num={6} title="Level 6" tagline="+ Gradient boosted" prevBrier={prev.brier} newBrier={cur.brier} />
            ) : null;
          }}
        </DataBoundary>
      </Section>

      {/* ============== STRATEGIC LAYER · POLICY ============== */}
      <Section
        id="policy"
        eyebrow="The strategic layer"
        title={
          <>
            Knowing P(overturn) is half the answer. <br />
            <span className="text-zone">When should you spend the challenge?</span>
          </>
        }
        lede={
          <>
            <p>
              Each team starts with 2 challenges. A successful challenge is retained.
              So the real resource is at most 2 <em>failed</em> challenges per game.
              The decision rule isn&apos;t {`"`}is P(overturn) &gt; 50%?{`"`} &mdash;
              it&apos;s a Bellman problem: <em>is challenging now worth more than
              saving the challenge for a future opportunity?</em>
            </p>
            <p>
              Tom Tango published the closed-form myopic answer:{" "}
              <span className="font-mono">breakeven = 0.2 / (0.2 + RV_swing)</span>.
              That formula assumes single-shot use and ignores the option value of
              waiting. We compute the dynamic policy by simulating from the empirical
              opportunity pool: at each (challenges_left, remaining_pitches) state,
              we find the threshold that maximizes EV.
            </p>
          </>
        }
      >
        <DataBoundary>
          {(d) => <PolicyExplorer cells={d.policy_surface} tango={d.tango_breakeven} />}
        </DataBoundary>
      </Section>

      {/* ============== PITCH LAB ============== */}
      <Section
        id="pitch-lab"
        eyebrow="Pitch Lab"
        title={<>Drag a pitch. <span className="text-zone">Watch the policy think.</span></>}
        lede={
          <p>
            The headline interactive: drop a pitch anywhere on the strike zone and
            see the L6 overturn probability, our policy&apos;s break-even threshold
            for the configured game state, and the verdict. Try the corners,
            try late innings with one challenge left.
          </p>
        }
      >
        <DataBoundary>
          {(d) => (
            <ChallengeSimulator sample={d.challenges_sample} policySurface={d.policy_surface} />
          )}
        </DataBoundary>
      </Section>

      {/* ============== EXPLORE REAL CHALLENGES ============== */}
      <Section
        id="explore"
        eyebrow="Try it"
        title={<>Pick a challenge. <span className="text-zone">Watch the levels disagree.</span></>}
        lede={
          <p>
            Search any 2026 challenge by player name. The bars show the predicted
            P(overturn) at each of the seven levels for that exact pitch. The
            verdict at the top is whether the umpire&apos;s call survived.
          </p>
        }
      >
        <DataBoundary>{(d) => <ChallengeSample sample={d.challenges_sample} />}</DataBoundary>
      </Section>

      {/* ============== CATCHER CHALLENGE SKILL ============== */}
      <Section
        id="catchers"
        eyebrow="The new framing"
        title={<>Catchers <span className="text-zone">aren&apos;t framing anymore.</span></>}
        lede={
          <>
            <p>
              ABS killed traditional pitch framing as a difference-maker; if the umpire
              gets it wrong, the catcher just challenges. But a new catcher skill
              emerged on the same day &mdash; <em>knowing when</em> to challenge. The
              best at it add real runs every game. The worst burn challenges in the
              second inning and watch their pitcher walk a guy in the eighth.
            </p>
          </>
        }
      >
        <DataBoundary>{(d) => <CatcherChallengeTable rows={d.catcher_skill} />}</DataBoundary>
      </Section>

      {/* ============== MANAGER AUDIT ============== */}
      <Section
        id="audit"
        variant="ink"
        eyebrow="Manager audit"
        title={<>Which teams are <span className="text-zone">leaving runs</span> on the table?</>}
        lede={
          <p>
            For every challenge issued in our holdout, we record what our policy would
            have said. Teams above the line consistently challenged pitches that beat
            our threshold; teams below the line burned challenges on losing positions
            and ran out of credits late in close games.
          </p>
        }
      >
        <DataBoundary>{(d) => <ManagerAuditTable rows={d.manager_audit} />}</DataBoundary>
      </Section>

      {/* ============== METHOD ============== */}
      <Section
        id="method"
        eyebrow="In one breath"
        title="What we did, why it&rsquo;s defensible"
      >
        <div className="grid gap-10 md:grid-cols-2 text-sm leading-relaxed text-ink-muted">
          <div className="space-y-3">
            <p className="text-ink font-medium">Data</p>
            <p>
              MLB Stats API <span className="font-mono">feed/live</span> for every
              Spring Training and regular-season 2026 game. Each play&apos;s
              <span className="font-mono"> reviewDetails</span> exposes the challenger,
              the team, and whether the original call was overturned. The challenged
              pitch is the most recent called ball/strike in the play. Plate
              coordinates are 2026-aligned: middle-of-plate, the same frame ABS uses.
            </p>
            <p className="text-ink font-medium">Model</p>
            <p>
              Seven layered levels. The biggest single-step lift comes from L1 &mdash;
              the rulebook-zone distance signal is enormous. L3 (challenger
              empirical-Bayes) and L4 (empirical zone) add second-order corrections
              that matter most at the margins. L6 GBM adds non-linearities, anchored
              on the L5 logit so it doesn&apos;t over-shrink.
            </p>
            <p className="text-ink font-medium">Policy</p>
            <p>
              The decision layer is a finite-horizon dynamic program. State:{" "}
              <span className="font-mono">(challenges_left, remaining_pitches)</span>.
              At each state we simulate from the empirical opportunity pool to find
              the threshold that maximizes EV. Tango&apos;s myopic formula is the
              single-shot limit; ours generalizes it to the multi-opportunity case.
            </p>
            <p className="text-ink font-medium">Validation</p>
            <p>
              Chronological holdout: train on Spring Training 2026 + April; test on
              May onward. Headline metric is Brier score and AUC. The pitch-level
              model output, summed per player, can be compared directly to MLB&apos;s
              published <em>Expected Challenges</em> leaderboard.
            </p>
          </div>

          <div className="space-y-3">
            <p className="text-ink font-medium">Limitations</p>
            <ul className="list-disc pl-5 space-y-2">
              <li>
                We use post-overturn call codes from the API and recover the original
                call by inversion. If MLB ever stops shipping{" "}
                <span className="font-mono">isOverturned</span> on the play, this
                recovery breaks.
              </li>
              <li>
                Triple-A 2023-25 has ~50k more ABS challenges but with a different
                ump pool and pitch-quality distribution. We don&apos;t pretrain on it
                in v1.
              </li>
              <li>
                The opportunity-pool simulation samples i.i.d.; a more careful
                version would model serial correlation within games (a hitter
                doesn&apos;t see two challengeable pitches back-to-back at random).
              </li>
              <li>
                The "challenges_left at issue" estimate in the manager audit is
                generous to managers (assumes 2 left); a per-game state tracker would
                be the next refinement.
              </li>
            </ul>

            <p className="text-ink font-medium pt-2">Sources</p>
            <ul className="list-disc pl-5 space-y-2 text-xs">
              <li>
                <a className="underline" href="https://baseballsavant.mlb.com/abs-metrics-documentation">
                  Savant ABS metrics documentation
                </a>
              </li>
              <li>
                <a className="underline" href="https://baseballsavant.mlb.com/leaderboard/abs-challenges">
                  Savant ABS challenge leaderboard
                </a>
              </li>
              <li>
                <a className="underline" href="https://tangotiger.com/index.php/site/article/the-math-behind-a-challenge">
                  Tom Tango, &ldquo;The math behind a challenge&rdquo;
                </a>
              </li>
              <li>
                <a className="underline" href="https://statsapi.mlb.com">
                  MLB Stats API
                </a>{" "}
                feed/live (challenge labels at play level)
              </li>
            </ul>
          </div>
        </div>

        <div className="mt-12 border-t border-rule pt-8 text-xs text-ink-faint">
          Full reproducible pipeline:{" "}
          <span className="font-mono">
            python/01_eda.py → 02_fetch_challenges.py → 02b_fetch_savant_expected.py
            → 03_features.py → models.py → policy.py → export_app_data.py
          </span>
          . App data flows in as a single static{" "}
          <span className="font-mono">app_data.json</span>; no API required.
        </div>
      </Section>

      <footer className="border-t border-rule bg-surface-2 py-10">
        <div className="mx-auto max-w-5xl px-6 text-xs text-ink-faint flex flex-wrap justify-between gap-4">
          <span>A 2026 ABS quant project · Cary, May 2026</span>
          <span className="font-mono">
            MLB Stats API · public data only · static-site build
          </span>
        </div>
      </footer>
    </main>
  );
}
