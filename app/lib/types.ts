export type LevelKey = "L0" | "L1" | "L2" | "L3" | "L4" | "L5" | "L6";

export type LevelMetric = {
  name: string;
  n: number;
  brier: number;
  log_loss: number;
  auc: number;
  base_rate: number;
};

export type ChallengeRow = {
  game_pk: number;
  game_date: string;
  inning: number;
  balls: number;
  strikes: number;
  outs: number;
  plate_x: number;
  plate_z: number;
  sz_top: number;
  sz_bot: number;
  original_call_code: "B" | "C";
  challenger_role: "BATTER" | "CATCHER" | "PITCHER" | "UNKNOWN";
  challenger_name: string | null;
  batter_name: string | null;
  pitcher_name: string | null;
  overturned: 0 | 1;
  split: "train" | "holdout";
  p_L0?: number;
  p_L1?: number;
  p_L2?: number;
  p_L3?: number;
  p_L4?: number;
  p_L5?: number;
  p_L6?: number;
};

export type PolicyCell = {
  challenges_left: number;
  remaining_pitches: number;
  best_threshold: number;
  best_value: number;
};

export type EmpiricalZoneCell = {
  plate_x: number;
  plate_z_norm: number;
  p_strike: number;
};

export type CatcherSkill = {
  player_id: number;
  name: string;
  team_abbr: string | null;
  n_challenges: number;
  n_overturns: number;
  overturn_rate: number;
  challenge_value_runs: number;
  framing_value_runs: number | null;
};

export type ManagerAuditRow = {
  team_id: number;
  team_name: string;
  n_challenges: number;
  n_overturned: number;
  avg_p_overturn: number;
  pct_above_threshold: number;
  realized_runs: number;
  ev_delta_vs_policy: number;
};

export type AppData = {
  meta: {
    n_pitches: number;
    n_challenges: number;
    train_end: string;
    holdout_start: string;
    train_range: [string, string];
    holdout_range: [string, string];
    overall_overturn_rate: number;
    overturn_rate_by_role: Record<string, number>;
  };
  validation_metrics: {
    train: LevelMetric[];
    holdout: LevelMetric[];
  };
  // Sample of challenges with predictions, for the Pitch Lab + the scatter
  challenges_sample: ChallengeRow[];
  // 2D empirical zone heatmap from L4's spatial logistic
  empirical_zone: EmpiricalZoneCell[];
  // Policy threshold surface
  policy_surface: PolicyCell[];
  tango_breakeven: { rv_swing: number; threshold: number }[];
  // Catcher challenge-skill leaderboard
  catcher_skill: CatcherSkill[];
  // Team / manager audit
  manager_audit: ManagerAuditRow[];
};

export const LEVEL_INFO: Record<
  LevelKey,
  { title: string; tagline: string; idea: string }
> = {
  L0: {
    title: "Level 0",
    tagline: "The league rate",
    idea: "Predict 53% for every challenge. Our floor; anything worth running must beat it.",
  },
  L1: {
    title: "Level 1",
    tagline: "Distance from the zone edge",
    idea: "One feature: how far is the pitch from the rulebook strike zone, signed in the direction that argues for overturn.",
  },
  L2: {
    title: "Level 2",
    tagline: "Run value of the call swing",
    idea: "Add the 'reasonable pitch' insight: edge proximity in inches plus how many runs the call flip is worth.",
  },
  L3: {
    title: "Level 3",
    tagline: "Empirical-Bayes challenger skill",
    idea: "Some catchers are great at picking; some batters chase any close call. Shrink per-player overturn rates toward their role mean.",
  },
  L4: {
    title: "Level 4",
    tagline: "The empirical strike zone",
    idea: "Umpires don't call the rulebook zone. Fit a 2D logistic on (plate_x, plate_z) for what they actually call.",
  },
  L5: {
    title: "Level 5",
    tagline: "Pitch deception",
    idea: "Breaking balls and high-velo pitches are visually deceptive. Bring in pitch type, velocity, movement.",
  },
  L6: {
    title: "Level 6",
    tagline: "Gradient boosting",
    idea: "Let trees find the non-linear interactions the linear stack missed. Conservatively regularized to avoid overconfidence.",
  },
};
