# RiskLens: Financial Risk Analysis

A web app that helps a person see investment and loan risk before making a decision.

## How to run
Needs Python 3.10+. No pip install.

On Windows double-click `run.bat`, or run `python app.py` and open http://127.0.0.1:8000.
Keep your old accounts by copying `users.db` into this folder.

    python -m unittest        # run the tests
    python train_model.py     # retrain the loan model

## Features
Dashboard, Portfolio risk, Monte Carlo, Asset compare, Loan risk, EMI planner,
VaR backtest, Portfolio optimizer, Model report, History, Guide, Profile.

## Method
### Loan default model
- Data: LendingClub loans from the public GitHub repository h2oai/app-consumer-loan
  (163,987 rows; rows with missing values are dropped). Stored in `data/loans.csv.gz`.
- Logistic regression fitted by Newton's method, written in plain Python.
- 80/20 train/test split. The decision threshold is chosen on training data only.
- Test results (31,600 loans): ROC AUC 0.651, accuracy 63.4%, recall 56.8%, precision 26.4%.
  Predicting "no default" for everyone scores 81.9% accuracy but catches no defaulters,
  so accuracy alone is misleading here.

### VaR backtest
- Each day's VaR uses only earlier days (rolling window).
- Methods: Historical, Parametric (normal), EWMA (lambda 0.94).
- Tests: Kupiec (number of exceptions), Christoffersen (clustering), Basel traffic light.

### Optimizer
- Searches about 4,000 long-only mixes on the first 70% of days.
- Reports performance on the last 30%, which the search never saw.

## Data
"Load real data" reads daily prices from Yahoo Finance (unofficial, no key; may stop working).
NSE symbols end in `.NS`, BSE in `.BO`. The last download is kept in `cache/` for offline use.
`SAMPLE` loads bundled Apple prices for 2015-2017 (from the plotly/datasets repository).

## Limitations
- The loan data is from US borrowers who were already approved. It may not fit Indian borrowers.
- AUC 0.651 is modest: a study aid, not a lending decision.
- Risk and optimizer numbers come from past prices. They are not financial advice.
- Max Sharpe can put all the money in one asset. There is no weight limit yet.
- Local demo only. Online use needs HTTPS and permanent sessions.
