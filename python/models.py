"""
models.py · The seven-level overturn-probability leaderboard.

Each level adds ONE defensible idea on top of the last, and each level has
to earn its keep on the holdout. Mirrors the structure of the K% project's
models.py.

  L0  Constant: every challenge has P(overturn) = league rate (~53%)
  L1  Logistic on distance from rulebook zone edge (the "obvious physics" signal)
  L2  + Encode the Savant "reasonable pitch" idea: a feature for being close
        to the edge, and a feature for run-value of the call swing
  L3  + Role-conditional empirical-Bayes prior on a per-batter / per-catcher
        "challenge accuracy" rate (shrinkage toward role mean)
  L4  + 2-D logistic over (plate_x, plate_z) -- learn the *empirical* strike
        zone, not the rulebook one. With sz_top/sz_bot batter-normalized.
  L5  + Pitch characteristics (type group, velocity, movement). Breaking
        balls and high-velo pitches are visually deceptive.
  L6  Gradient-boosted residual on top of (L4 + L5 blend). Anchored on L4
        so the tree only carves where it has genuine signal.

Validation:
  Primary holdout: chronological. Train on everything <= APR_CUTOFF, test
  on everything >= MAY_CUTOFF. Headline metric: Brier score (lower better),
  log loss, and AUC.

Outputs:
  data/predictions.parquet         per-challenge predicted P(overturn) at every level
  data/validation_metrics.json     leaderboard
  data/models.pkl                  fitted models (for inference on the policy
                                   counterfactual)
"""
from __future__ import annotations

import json
import pickle
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss, roc_auc_score
from sklearn.preprocessing import OneHotEncoder, StandardScaler

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"

# Holdout split — chronological. The cut is the day MLB regular season had its
# one-month mark in 2026. Training: everything before. Holdout: everything on
# or after.
TRAIN_END = "2026-04-30"
HOLDOUT_START = "2026-05-01"

# Empirical-Bayes prior strength, in number of challenges, by role.
# Batters challenge less often than catchers but each has its own population
# mean. Lighter prior = let real talent show through faster.
EB_N_BY_ROLE = {"BATTER": 30, "CATCHER": 30, "PITCHER": 15, "UNKNOWN": 30}


# ---------------------------------------------------------------------------
# Data loading + split
# ---------------------------------------------------------------------------

def load_features() -> pd.DataFrame:
    df = pd.read_parquet(DATA / "features.parquet")
    # Defensive type cleanups
    df["game_date"] = pd.to_datetime(df["game_date"])
    return df


def train_holdout_split(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    train = df[df["game_date"] < pd.Timestamp(HOLDOUT_START)].copy()
    holdout = df[df["game_date"] >= pd.Timestamp(HOLDOUT_START)].copy()
    return train, holdout


# ---------------------------------------------------------------------------
# Level 0: League rate
# ---------------------------------------------------------------------------

@dataclass
class L0Model:
    rate: float

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        return np.full(len(X), self.rate, dtype=float)


def fit_l0(train: pd.DataFrame) -> L0Model:
    return L0Model(rate=float(train["overturned"].mean()))


# ---------------------------------------------------------------------------
# Level 1: Logistic on signed distance to rulebook zone
# ---------------------------------------------------------------------------

@dataclass
class L1Model:
    coef: float
    intercept: float

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        z = self.intercept + self.coef * X["dist_to_edge_signed"].values
        return 1.0 / (1.0 + np.exp(-z))


def fit_l1(train: pd.DataFrame) -> L1Model:
    """The key idea: pitches FAR from the zone edge (in either direction) are
    overturn slam-dunks. We learn a sign on `dist_to_edge_signed` that
    INTERACTS with the original call.

    Pitch inside the zone (dist<0) and called a ball → overturn likely (P high)
    Pitch outside the zone (dist>0) and called a strike → overturn likely
    So the "challenge worthiness" feature is:
       worthiness = -dist_to_edge_signed if call=strike else +dist_to_edge_signed
    i.e., the signed distance in the direction that argues for overturn.
    """
    # Compute worthiness as the signed argument-for-overturn distance:
    worthiness = np.where(
        train["original_call_code"] == "C",
        -train["dist_to_edge_signed"],
         train["dist_to_edge_signed"],
    )
    X = worthiness.reshape(-1, 1)
    y = train["overturned"].values
    lr = LogisticRegression(max_iter=1000)
    lr.fit(X, y)
    return L1Model(coef=float(lr.coef_[0, 0]), intercept=float(lr.intercept_[0]))


def predict_l1(model: L1Model, X: pd.DataFrame) -> np.ndarray:
    worth = np.where(
        X["original_call_code"] == "C",
        -X["dist_to_edge_signed"].values,
         X["dist_to_edge_signed"].values,
    )
    z = model.intercept + model.coef * worth
    return 1.0 / (1.0 + np.exp(-z))


# ---------------------------------------------------------------------------
# Level 2: + "Reasonable pitch" + run-value-of-call-swing features
# ---------------------------------------------------------------------------

@dataclass
class L2Model:
    coefs: dict[str, float]
    intercept: float
    feature_names: list[str]


def _l2_features(df: pd.DataFrame) -> pd.DataFrame:
    """Worthiness + a 'closeness to edge in inches' feature + run-value swing."""
    worth = np.where(
        df["original_call_code"] == "C",
        -df["dist_to_edge_signed"].values,
         df["dist_to_edge_signed"].values,
    )
    abs_edge_inches = np.abs(df["dist_to_edge_signed"].values) * 12  # ft->in
    swing_rv = df["call_swing_run_value"].values
    return pd.DataFrame({
        "worthiness": worth,
        "abs_edge_inches": abs_edge_inches,
        "swing_rv": swing_rv,
    })


def fit_l2(train: pd.DataFrame) -> L2Model:
    X = _l2_features(train)
    y = train["overturned"].values
    lr = LogisticRegression(max_iter=2000)
    lr.fit(X.values, y)
    return L2Model(
        coefs={f: float(c) for f, c in zip(X.columns, lr.coef_[0])},
        intercept=float(lr.intercept_[0]),
        feature_names=list(X.columns),
    )


def predict_l2(model: L2Model, X: pd.DataFrame) -> np.ndarray:
    feats = _l2_features(X)
    z = model.intercept + sum(model.coefs[f] * feats[f].values for f in model.feature_names)
    return 1.0 / (1.0 + np.exp(-z))


# ---------------------------------------------------------------------------
# Level 3: + per-batter / per-catcher EB shrinkage prior on overturn rate
# ---------------------------------------------------------------------------

@dataclass
class L3Model:
    l2: L2Model
    role_means: dict[str, float]
    challenger_rates: dict[int, float]   # challenger_id -> shrunk rate
    role_prior_strength: dict[str, float]
    # Logistic combining L2 logit + (shrunk challenger rate - role mean)
    final_intercept: float
    final_coefs: dict[str, float]


def _shrunk_rates(train: pd.DataFrame) -> tuple[dict[int, float], dict[str, float]]:
    """For each challenger_id, compute the EB-shrunk overturn rate using
    role-conditional prior strength and role-mean prior."""
    role_means = train.groupby("challenger_role")["overturned"].mean().to_dict()
    overall = float(train["overturned"].mean())
    role_means = {r: float(v) for r, v in role_means.items()}

    grp = train.groupby("challenger_id").agg(
        n=("overturned", "size"),
        wins=("overturned", "sum"),
        role=("challenger_role", "first"),
    )
    rates: dict[int, float] = {}
    for cid, row in grp.iterrows():
        role = row["role"]
        prior_mean = role_means.get(role, overall)
        n_prior = EB_N_BY_ROLE.get(role, 30)
        n = float(row["n"])
        wins = float(row["wins"])
        rates[int(cid)] = (wins + n_prior * prior_mean) / (n + n_prior)
    return rates, role_means


def fit_l3(train: pd.DataFrame, l2: L2Model) -> L3Model:
    rates, role_means = _shrunk_rates(train)
    overall = float(train["overturned"].mean())

    # Features: L2 logit + (shrunk_rate - role_mean), as a single additional
    # offset that captures challenger-specific skill.
    def features(df: pd.DataFrame) -> np.ndarray:
        p_l2 = predict_l2(l2, df)
        # Convert L2 probs to logits to feed back into a fresh logistic
        eps = 1e-6
        p_l2 = np.clip(p_l2, eps, 1 - eps)
        logit_l2 = np.log(p_l2 / (1 - p_l2))
        # Per-row shrunk rate minus role mean = the "skill above role"
        role_arr = df["challenger_role"].fillna("UNKNOWN").values
        skill_offset = np.array([
            rates.get(int(cid), role_means.get(r, overall)) - role_means.get(r, overall)
            for cid, r in zip(df["challenger_id"].fillna(-1).astype(int), role_arr)
        ])
        return np.column_stack([logit_l2, skill_offset])

    X = features(train)
    y = train["overturned"].values
    lr = LogisticRegression(max_iter=1000)
    lr.fit(X, y)
    return L3Model(
        l2=l2,
        role_means=role_means,
        challenger_rates=rates,
        role_prior_strength=EB_N_BY_ROLE,
        final_intercept=float(lr.intercept_[0]),
        final_coefs={
            "logit_l2": float(lr.coef_[0, 0]),
            "skill_offset": float(lr.coef_[0, 1]),
        },
    )


def predict_l3(model: L3Model, X: pd.DataFrame) -> np.ndarray:
    eps = 1e-6
    p_l2 = predict_l2(model.l2, X)
    p_l2 = np.clip(p_l2, eps, 1 - eps)
    logit_l2 = np.log(p_l2 / (1 - p_l2))
    overall = float(np.mean(list(model.role_means.values())))
    role_arr = X["challenger_role"].fillna("UNKNOWN").values
    skill_offset = np.array([
        model.challenger_rates.get(int(cid), model.role_means.get(r, overall)) - model.role_means.get(r, overall)
        for cid, r in zip(X["challenger_id"].fillna(-1).astype(int), role_arr)
    ])
    z = (
        model.final_intercept
        + model.final_coefs["logit_l2"] * logit_l2
        + model.final_coefs["skill_offset"] * skill_offset
    )
    return 1.0 / (1.0 + np.exp(-z))


# ---------------------------------------------------------------------------
# Level 4: 2-D empirical zone model + L2 + L3 stacked
# ---------------------------------------------------------------------------

@dataclass
class L4Model:
    l3: L3Model
    # Spatial model coefficients (logistic on a polynomial expansion of plate_x, plate_z_norm)
    spatial_intercept: float
    spatial_coefs: np.ndarray
    spatial_feature_names: list[str]
    # Final blender (logit_l3, spatial_argument_logit) -> p
    final_intercept: float
    final_coefs: dict[str, float]


def _normalize_plate_z(plate_z: pd.Series, sz_top: pd.Series, sz_bot: pd.Series) -> np.ndarray:
    """Map plate_z to [0..1] within batter's zone: 0=bottom, 1=top.
    Pitches above 1 are above the zone; below 0 are below."""
    return ((plate_z - sz_bot) / (sz_top - sz_bot)).values


def _spatial_feats(df: pd.DataFrame) -> tuple[np.ndarray, list[str]]:
    """Polynomial features on (plate_x, plate_z_norm) for the empirical zone model."""
    px = df["plate_x"].values
    pz = _normalize_plate_z(df["plate_z"], df["sz_top"], df["sz_bot"])
    feats = np.column_stack([
        px,
        pz,
        px**2,
        pz**2,
        px * pz,
        np.abs(px),
        np.abs(pz - 0.5) * 2,  # vertical distance from zone center
    ])
    names = ["px", "pz_norm", "px2", "pz_norm2", "px_pz", "abs_px", "abs_pz_norm_dev"]
    return feats, names


def fit_l4(train: pd.DataFrame, l3: L3Model) -> L4Model:
    """Step 1: fit a logistic predicting `original_call_is_strike` from spatial
    features. This is the EMPIRICAL strike zone (what umps actually call).

    Step 2: convert spatial prediction to a "wrong-call" signal: |spatial_p
    - is_strike| -- high when the actual call disagrees with the empirical
    zone. This is a strong overturn signal.

    Step 3: stack the L3 logit + the wrong-call signal in a fresh logistic.
    """
    # Step 1: fit empirical zone (no L3 input here; just spatial -> P(strike))
    X_sp, names = _spatial_feats(train)
    y_strike = train["original_call_is_strike"].values
    lr_zone = LogisticRegression(max_iter=2000)
    lr_zone.fit(X_sp, y_strike)
    spatial_intercept = float(lr_zone.intercept_[0])
    spatial_coefs = lr_zone.coef_[0].copy()

    def wrong_call_logit(df: pd.DataFrame) -> np.ndarray:
        X_sp, _ = _spatial_feats(df)
        z = spatial_intercept + X_sp @ spatial_coefs
        p_strike = 1.0 / (1.0 + np.exp(-z))
        # "Disagreement with the call" -- positive when call=strike and zone
        # says ball (overturn-worthy), positive when call=ball and zone says
        # strike. Take signed disagreement, then convert to a logit-ish scale.
        # call=C means is_strike=1: disagreement = p_ball = 1 - p_strike
        # call=B means is_strike=0: disagreement = p_strike
        is_strike_call = (df["original_call_code"] == "C").astype(int).values
        disagreement = np.where(is_strike_call == 1, 1 - p_strike, p_strike)
        # Convert to logit
        eps = 1e-6
        disagreement = np.clip(disagreement, eps, 1 - eps)
        return np.log(disagreement / (1 - disagreement))

    # Step 3: stack
    p_l3 = predict_l3(l3, train)
    eps = 1e-6
    p_l3 = np.clip(p_l3, eps, 1 - eps)
    logit_l3 = np.log(p_l3 / (1 - p_l3))
    wc = wrong_call_logit(train)
    X_stack = np.column_stack([logit_l3, wc])
    y = train["overturned"].values
    lr_stack = LogisticRegression(max_iter=1000)
    lr_stack.fit(X_stack, y)

    return L4Model(
        l3=l3,
        spatial_intercept=spatial_intercept,
        spatial_coefs=spatial_coefs,
        spatial_feature_names=names,
        final_intercept=float(lr_stack.intercept_[0]),
        final_coefs={
            "logit_l3": float(lr_stack.coef_[0, 0]),
            "wrong_call_logit": float(lr_stack.coef_[0, 1]),
        },
    )


def predict_l4(model: L4Model, X: pd.DataFrame) -> np.ndarray:
    X_sp, _ = _spatial_feats(X)
    z = model.spatial_intercept + X_sp @ model.spatial_coefs
    p_strike = 1.0 / (1.0 + np.exp(-z))
    is_strike_call = (X["original_call_code"] == "C").astype(int).values
    disagreement = np.where(is_strike_call == 1, 1 - p_strike, p_strike)
    eps = 1e-6
    disagreement = np.clip(disagreement, eps, 1 - eps)
    wc = np.log(disagreement / (1 - disagreement))

    p_l3 = predict_l3(model.l3, X)
    p_l3 = np.clip(p_l3, eps, 1 - eps)
    logit_l3 = np.log(p_l3 / (1 - p_l3))

    z = (
        model.final_intercept
        + model.final_coefs["logit_l3"] * logit_l3
        + model.final_coefs["wrong_call_logit"] * wc
    )
    return 1.0 / (1.0 + np.exp(-z))


def predict_empirical_strike_prob(model: L4Model, X: pd.DataFrame) -> np.ndarray:
    """Expose the underlying empirical strike-zone P(called strike) -- used by
    the policy + the web app's zone heatmap."""
    X_sp, _ = _spatial_feats(X)
    z = model.spatial_intercept + X_sp @ model.spatial_coefs
    return 1.0 / (1.0 + np.exp(-z))


# ---------------------------------------------------------------------------
# Level 5: + pitch characteristics (FB/BB/OS, velo, movement)
# ---------------------------------------------------------------------------

@dataclass
class L5Model:
    l4: L4Model
    feature_names: list[str]
    pitch_dummies: list[str]
    means: dict[str, float]
    stds: dict[str, float]
    final_intercept: float
    final_coefs: np.ndarray


def _l5_pitch_features(df: pd.DataFrame, pitch_dummies: list[str] | None = None) -> tuple[pd.DataFrame, list[str]]:
    """Pitch-type one-hots + scalar pitch features."""
    if pitch_dummies is None:
        pitch_dummies = sorted(df["pitch_type_group"].dropna().unique().tolist())
    out = pd.DataFrame(index=df.index)
    out["release_speed"] = df["release_speed"].fillna(df["release_speed"].median())
    out["pfx_x"] = df["pfx_x"].fillna(0.0)
    out["pfx_z"] = df["pfx_z"].fillna(0.0)
    for g in pitch_dummies:
        out[f"is_{g}"] = (df["pitch_type_group"] == g).astype(int)
    return out, pitch_dummies


def fit_l5(train: pd.DataFrame, l4: L4Model) -> L5Model:
    pitch_feats, pitch_dummies = _l5_pitch_features(train)

    # Stack with L4 logit
    eps = 1e-6
    p_l4 = np.clip(predict_l4(l4, train), eps, 1 - eps)
    logit_l4 = np.log(p_l4 / (1 - p_l4))

    means = {c: float(pitch_feats[c].mean()) for c in pitch_feats.columns if c not in pitch_dummies}
    stds = {c: float(pitch_feats[c].std() or 1.0) for c in pitch_feats.columns if c not in pitch_dummies}

    X_pitch = pitch_feats.copy()
    for c in means:
        X_pitch[c] = (X_pitch[c] - means[c]) / stds[c]

    X = np.column_stack([logit_l4.reshape(-1, 1), X_pitch.values])
    y = train["overturned"].values
    lr = LogisticRegression(max_iter=2000, C=0.5)
    lr.fit(X, y)
    return L5Model(
        l4=l4,
        feature_names=["logit_l4"] + list(X_pitch.columns),
        pitch_dummies=pitch_dummies,
        means=means,
        stds=stds,
        final_intercept=float(lr.intercept_[0]),
        final_coefs=lr.coef_[0].copy(),
    )


def predict_l5(model: L5Model, X: pd.DataFrame) -> np.ndarray:
    pitch_feats, _ = _l5_pitch_features(X, pitch_dummies=model.pitch_dummies)
    # Ensure all expected pitch dummy columns exist
    for d in model.pitch_dummies:
        col = f"is_{d}"
        if col not in pitch_feats.columns:
            pitch_feats[col] = 0
    eps = 1e-6
    p_l4 = np.clip(predict_l4(model.l4, X), eps, 1 - eps)
    logit_l4 = np.log(p_l4 / (1 - p_l4))

    X_pitch = pitch_feats.copy()
    for c in model.means:
        X_pitch[c] = (X_pitch[c] - model.means[c]) / model.stds[c]

    cols_in_order = ["release_speed", "pfx_x", "pfx_z"] + [f"is_{d}" for d in model.pitch_dummies]
    X_mat = np.column_stack([logit_l4.reshape(-1, 1), X_pitch[cols_in_order].values])
    z = model.final_intercept + X_mat @ model.final_coefs
    return 1.0 / (1.0 + np.exp(-z))


# ---------------------------------------------------------------------------
# Level 6: GBM residual on top of L5
# ---------------------------------------------------------------------------

@dataclass
class L6Model:
    l5: L5Model
    feature_cols: list[str]
    classifier: HistGradientBoostingClassifier


def _l6_features(df: pd.DataFrame, l5: L5Model) -> pd.DataFrame:
    """GBM feature matrix. Crucially we do NOT include the raw signed distance
    or the worthiness composite -- giving the GBM those collapses the model to
    the deterministic in-zone XOR rule (ABS is essentially a geometric rule
    once you have precise plate coordinates, so a deep tree can recover it
    exactly and produce {~0,1} probabilities).

    What we want at this layer is the GBM to add non-linear interactions ON
    TOP OF L5's smooth aggregate -- specifically count-conditional and pitch-
    type-conditional adjustments around the edge cases. Hence the features are
    L5's logit (the strongest aggregate input) plus situational + pitch
    descriptors, no raw geometry.
    """
    eps = 1e-6
    p_l5 = np.clip(predict_l5(l5, df), eps, 1 - eps)
    logit_l5 = np.log(p_l5 / (1 - p_l5))
    is_strike_call = (df["original_call_code"] == "C").astype(int).values

    feats = pd.DataFrame({
        "logit_l5": logit_l5,
        "is_strike_call": is_strike_call,
        "swing_rv": df["call_swing_run_value"].values,
        "balls": df["balls"].fillna(0).astype(int).values,
        "strikes": df["strikes"].fillna(0).astype(int).values,
        "outs": df["outs"].fillna(0).astype(int).values,
        "inning": df["inning_clamped"].values,
        "n_runners": df["n_runners"].values,
        "release_speed": df["release_speed"].fillna(df["release_speed"].median()).values,
        "pfx_x": df["pfx_x"].fillna(0.0).values,
        "pfx_z": df["pfx_z"].fillna(0.0).values,
    }, index=df.index)
    for r in ["BATTER", "CATCHER", "PITCHER"]:
        feats[f"role_{r}"] = (df["challenger_role"] == r).astype(int).values
    for g in ["FB", "BB", "OS"]:
        feats[f"ptype_{g}"] = (df["pitch_type_group"] == g).astype(int).values
    return feats


@dataclass
class L6Model:  # noqa: F811
    l5: L5Model
    feature_cols: list[str]
    classifier: HistGradientBoostingClassifier
    # Calibration: a Platt-scaling logistic on raw GBM logits. Without it the
    # GBM collapses to {~0, ~1} probabilities because, given precise location,
    # an ABS overturn is essentially a deterministic XOR of (in_zone,
    # original_call). The headline learning isn't this XOR -- it's the
    # incremental probability adjustments around the edge.
    temperature: float = 1.0
    bias: float = 0.0


def fit_l6(train: pd.DataFrame, l5: L5Model) -> L6Model:
    """Fit a deliberately weak GBM to add only the modest non-linear residual
    L5 didn't capture, then apply temperature calibration on a held-out fold.

    Why deliberately weak: ABS overturns are almost deterministic given precise
    location. A depth-4 / 400-iter GBM with logit_l5 as a feature trivially
    rediscovers the in-zone XOR rule and produces {~0, ~1} probabilities. We
    don't want that -- managers don't have precise location at decision time,
    so honest probabilities matter more than perfect classification. Depth 2,
    20 iterations, lr 0.1, big leaves.

    Calibration: we hold out 25% of train, fit a Platt-scaler logistic on the
    raw GBM logits, and apply it at inference. This stretches small logit gaps
    into intermediate (0.3-0.7) probabilities where appropriate.
    """
    X = _l6_features(train, l5)
    y = train["overturned"].values

    # 75/25 split for calibration
    n = len(X)
    rng = np.random.default_rng(7)
    idx = rng.permutation(n)
    train_idx = idx[: int(n * 0.75)]
    cal_idx = idx[int(n * 0.75):]

    clf = HistGradientBoostingClassifier(
        max_iter=20,
        learning_rate=0.10,
        max_depth=2,
        min_samples_leaf=60,
        l2_regularization=4.0,
        random_state=42,
    )
    clf.fit(X.values[train_idx], y[train_idx])

    # Platt-scaling on held-out fold
    raw_cal = clf.decision_function(X.values[cal_idx])
    cal_lr = LogisticRegression(C=1.0, max_iter=1000)
    cal_lr.fit(raw_cal.reshape(-1, 1), y[cal_idx])
    temperature = float(cal_lr.coef_[0, 0])
    bias = float(cal_lr.intercept_[0])

    return L6Model(
        l5=l5,
        feature_cols=list(X.columns),
        classifier=clf,
        temperature=temperature,
        bias=bias,
    )


def predict_l6(model: L6Model, X: pd.DataFrame) -> np.ndarray:
    """L6 prediction. We average the GBM logit with the L5 logit (50/50 weight)
    before sigmoid. This is a deliberately conservative ensemble: L5 has
    smooth, well-calibrated probabilities; the GBM picks up residual non-
    linear corrections without dominating. Without the L5 anchor, the GBM
    collapses to {~0, 1} probabilities because the ABS overturn rule is
    deterministic given precise location."""
    feats = _l6_features(X, model.l5)
    for c in model.feature_cols:
        if c not in feats.columns:
            feats[c] = 0
    raw = model.classifier.decision_function(feats[model.feature_cols].values)
    gbm_logit = model.bias + model.temperature * raw

    eps = 1e-6
    p_l5 = np.clip(predict_l5(model.l5, X), eps, 1 - eps)
    l5_logit = np.log(p_l5 / (1 - p_l5))

    z = 0.5 * gbm_logit + 0.5 * l5_logit
    return 1.0 / (1.0 + np.exp(-z))


# ---------------------------------------------------------------------------
# Evaluation
# ---------------------------------------------------------------------------

def evaluate(y_true: np.ndarray, p: np.ndarray, name: str) -> dict:
    p_clipped = np.clip(p, 1e-6, 1 - 1e-6)
    try:
        auc = float(roc_auc_score(y_true, p_clipped))
    except Exception:
        auc = float("nan")
    return {
        "name": name,
        "n": int(len(y_true)),
        "brier": float(brier_score_loss(y_true, p_clipped)),
        "log_loss": float(log_loss(y_true, p_clipped)),
        "auc": auc,
        "base_rate": float(y_true.mean()) if len(y_true) else None,
    }


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

def main() -> None:
    df = load_features()
    print(f"Loaded {len(df):,} labeled challenges, dates "
          f"{df['game_date'].min().date()} -> {df['game_date'].max().date()}")
    print(f"Overall overturn rate: {df['overturned'].mean():.1%}")

    train, holdout = train_holdout_split(df)
    print(f"\nTrain: {len(train):,} ({train['game_date'].min().date()} -> {train['game_date'].max().date()})")
    print(f"Holdout: {len(holdout):,} ({holdout['game_date'].min().date()} -> {holdout['game_date'].max().date()})")

    # Fit levels
    l0 = fit_l0(train)
    print(f"\n[L0] league rate = {l0.rate:.3f}")
    l1 = fit_l1(train)
    print(f"[L1] coef={l1.coef:.3f} intercept={l1.intercept:.3f}")
    l2 = fit_l2(train)
    print(f"[L2] coefs = {l2.coefs}")
    l3 = fit_l3(train, l2)
    print(f"[L3] role_means = {l3.role_means}")
    l4 = fit_l4(train, l3)
    print(f"[L4] empirical_zone coefs first 3: {l4.spatial_coefs[:3]}")
    l5 = fit_l5(train, l4)
    print(f"[L5] features: {l5.feature_names}")
    l6 = fit_l6(train, l5)
    print(f"[L6] GBM features: {l6.feature_cols}")

    # Predict holdout and train
    levels = [("L0", l0), ("L1", l1), ("L2", l2), ("L3", l3), ("L4", l4), ("L5", l5), ("L6", l6)]
    predictors = {
        "L0": lambda X: l0.predict_proba(X),
        "L1": lambda X: predict_l1(l1, X),
        "L2": lambda X: predict_l2(l2, X),
        "L3": lambda X: predict_l3(l3, X),
        "L4": lambda X: predict_l4(l4, X),
        "L5": lambda X: predict_l5(l5, X),
        "L6": lambda X: predict_l6(l6, X),
    }

    print(f"\n{'Level':6}  {'n':>5}  {'Brier':>8}  {'LogLoss':>8}  {'AUC':>6}")
    print("-" * 50)
    holdout_metrics = []
    train_metrics = []
    for name, _ in levels:
        p_h = predictors[name](holdout)
        m_h = evaluate(holdout["overturned"].values, p_h, name)
        holdout_metrics.append(m_h)
        p_t = predictors[name](train)
        m_t = evaluate(train["overturned"].values, p_t, name)
        train_metrics.append(m_t)
        print(f"{name:6}  {m_h['n']:5d}  {m_h['brier']:8.4f}  {m_h['log_loss']:8.4f}  {m_h['auc']:6.3f}")

    # Per-challenge predictions for both splits
    pred_rows = []
    for split_name, split_df in [("train", train), ("holdout", holdout)]:
        per = split_df[[
            "game_pk", "game_date", "at_bat_index", "pitch_number",
            "batter_id", "batter_name", "pitcher_id", "pitcher_name",
            "challenger_id", "challenger_name", "challenger_role",
            "original_call_code", "plate_x", "plate_z", "sz_top", "sz_bot",
            "balls", "strikes", "outs", "inning", "overturned",
        ]].copy()
        per["split"] = split_name
        for name, _ in levels:
            per[f"p_{name}"] = predictors[name](split_df)
        pred_rows.append(per)
    pred_df = pd.concat(pred_rows, ignore_index=True)
    pred_df.to_parquet(DATA / "predictions.parquet", index=False)
    print(f"\nWrote {DATA / 'predictions.parquet'} ({len(pred_df):,} rows)")

    # Save metrics
    with (DATA / "validation_metrics.json").open("w") as f:
        json.dump({
            "train_end": TRAIN_END,
            "holdout_start": HOLDOUT_START,
            "train": train_metrics,
            "holdout": holdout_metrics,
        }, f, indent=2)
    print(f"Wrote {DATA / 'validation_metrics.json'}")

    # Save fitted models (small, pickle-safe)
    with (DATA / "models.pkl").open("wb") as f:
        pickle.dump({
            "l0": l0, "l1": l1, "l2": l2, "l3": l3,
            "l4": l4, "l5": l5, "l6": l6,
            "train_end": TRAIN_END,
            "holdout_start": HOLDOUT_START,
        }, f)
    print(f"Wrote {DATA / 'models.pkl'}")


if __name__ == "__main__":
    main()
