# When Should You Challenge?

A quant project on the 2026 MLB Automated Ball-Strike (ABS) Challenge System.

Two questions, layered:

1. **Prediction.** Given a called pitch, what's the probability it would be *overturned* if challenged?
2. **Policy.** Given that probability, the leverage of the moment, and the team's remaining challenge budget, *should* they challenge?

The headline benchmark: beat MLB's own published "Expected Challenges" model on held-out 2026 regular-season data, and quantify how much run value managers leave on the table by mis-timing their challenges.

## Structure

```
python/
  01_eda.py                      pull one day, profile challenge events
  02_fetch_challenges.py         full multi-year pitch + challenge pull
  02b_fetch_savant_expected.py   scrape MLB's own Expected Challenges benchmark
  03_features.py                 per-pitch feature engineering
  models.py                      L0..L6 leaderboard
  policy.py                      backward-induction challenge policy
  export_app_data.py             package JSON for the web app

data/
  pitches_raw.parquet            every pitch from the training window
  challenges.parquet             labeled (overturn yes/no) challenge events
  features.parquet               feature matrix
  predictions.parquet            per-pitch model output
  validation_metrics.json        leaderboard numbers
  app_data.json                  payload the web app loads

app/                             Next.js writeup, deployed to Vercel
```

## How to reproduce

```
cd python
pip install -r requirements.txt
python 01_eda.py
python 02_fetch_challenges.py
python 02b_fetch_savant_expected.py
python 03_features.py
python models.py
python policy.py
python export_app_data.py

cd ../app
npm install
npm run dev
```
