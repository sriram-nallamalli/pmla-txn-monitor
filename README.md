# pmla-txn-monitor

**One question: which clients should a broker's AML team investigate today, and why?**

| | |
|---|---|
| Problem | A broker has lakhs of clients and thousands of money movements and trades a day. An analyst can review only a few accounts. |
| Solution | Nine AML rules check every client's pay-ins, payouts, trades and demat transfers. Suspicious clients are ranked P1 to P3, and each gets a case file with the evidence and draft STR grounds. |
| Try it | **https://sriram-nallamalli.github.io/pmla-txn-monitor/**: open the list, tap a client, decide. |

Transaction monitoring for a stock broker under the Prevention of Money Laundering Act (PMLA), 2002. It runs nine detection scenarios over a book of client pay-ins, payouts, trades and off-market demat transfers. Alerts are ranked into a P1/P2/P3 review queue, and each flagged client gets a case file with a draft "grounds of suspicion" note, ready for a Principal Officer to make the STR call.

All data is synthetic. The generator plants known laundering patterns into 400 clients, along with benign look-alikes, so the rules can be scored on recall and precision instead of judged by eye.

![Dashboard](docs/dashboard.png)

**Try it live: https://sriram-nallamalli.github.io/pmla-txn-monitor/**

The live app runs this Python package in your browser through Pyodide (Python compiled to WebAssembly), so it uses exactly the code in `aml/`. You can:

- generate a new synthetic book (any size or seed) and run all nine scenarios
- change any threshold, switch scenarios off, move the P1/P2 bands, and see recall and precision change
- open any flagged client's case file: alerts with evidence, a daily money-in/money-out chart, the activity timeline, and an editable draft of the grounds of suspicion
- record your review decision (close with a reason, escalate to the Principal Officer, or mark for STR), saved in your browser, and export it as CSV
- upload your own CSVs in the same layout the CLI writes, and download alerts, the review queue and case files

Nothing you load leaves your browser. A static report from the CLI is in [`docs/index.html`](docs/index.html).

## Results on the default run (400 clients, seed 42)

| Metric | Value |
|---|---|
| Alerts raised | 77 |
| Clients flagged | 54 (P1 37, P2 16, P3 1) |
| Recall on planted cases | 100% (41 of 41 clients) |
| Client-level precision | 76% |
| P1 precision | 100% |

The 13 false positives are deliberate. They are a salaried client parking a bonus, a client who funds the account and withdraws the money unused, and a genuine buyer of a thin stock on a quiet day. All of them land in P2/P3, where an analyst would review and close them with a written reason. A system that never fires on benign activity is usually set too loose.

## Scenarios

| Code | What it catches | Default trigger |
|---|---|---|
| S01 | Pay-ins out of line with declared income | 30-day pay-ins > 50% of annual income and > Rs 5 lakh |
| S02 | Structuring just under a round figure | 3+ pay-ins of Rs 9-10 lakh within 7 days |
| S03 | Pass-through: money in and out, little trading | 80%+ withdrawn within 5 days, turnover < 10% of pay-in |
| S04 | Third-party funds | Pay-in from an account not registered to the client, including rejected attempts |
| S05 | Dormant account wakes up | 12+ months idle, then Rs 10 lakh+ moved within 30 days |
| S06 | Off-market transfers to unrelated demat accounts | Value > 50% of income, or 3+ transfers in 30 days |
| S07 | Concentration in an illiquid scrip | Client > 25% of exchange volume on a day, Rs 1 lakh+ traded |
| S08 | Synchronised trades between own clients | Opposite sides within 60s, qty within 5%, price within 0.5%, 3+ times |
| S09 | Profit/loss transfer through matched trades | One side of an S08 pair gains Rs 1 lakh+ from the other |

Every threshold lives in [`aml/config.py`](aml/config.py). SEBI does not prescribe these numbers. Each intermediary sets them in its own risk-based policy.

## How the scoring works

1. Each scenario gives an alert a severity from 0 to 100, based on how far past the threshold the activity went.
2. Per client, the strongest scenario counts in full and each extra distinct scenario adds a smaller amount. Two weak signals together outrank one weak signal alone.
3. The score is multiplied by the client's risk category: 1.0 for low, 1.1 for medium (NRI or HNI), 1.25 for high (PEP). This follows the master circular's requirement to classify clients by risk and apply enhanced due diligence to Clients of Special Category.
4. Score 70+ is P1, 40-69 is P2, and below 40 is P3.

## What a case file contains

See [`docs/sample_case_sync_trades.md`](docs/sample_case_sync_trades.md):

- Client profile and risk category
- Each alert with its evidence in plain numbers, for example: "8 matched trades with own client C10364... moved about Rs 5.45 lakh from C10040 to C10364"
- A draft grounds-of-suspicion paragraph
- A timeline of fund movements, off-market transfers and the largest trades
- A recommended next step by priority, plus an analyst checklist covering KYC re-check, linked accounts, designated-list screening, no tipping off and record keeping

## Run it

```bash
pip install -r requirements.txt
python -m aml --out output          # data, alerts.csv, review_queue.csv, cases/*.md, dashboard.html
python -m pytest -q                 # scenario, end-to-end and web bridge tests
```

Options: `--clients 1000 --seed 7` gives a different synthetic book.

## Project layout

```
aml/
  config.py      thresholds for every scenario
  generate.py    synthetic clients, funds, trades, DP transfers, planted typologies
  scenarios.py   S01-S09 detection rules
  scoring.py     client risk category and P1/P2/P3 ranking
  casefile.py    case file and draft grounds of suspicion
  evaluate.py    recall and precision against planted ground truth
  dashboard.py   single-file HTML dashboard
web/
  bridge.py      JSON functions the browser app calls (run, re-run, case file, CSV import/export)
  worker.js      loads Pyodide, numpy, pandas and the aml package in a Web Worker
index.html       the live app served by GitHub Pages
tests/           unit tests per scenario plus end-to-end checks
docs/            dashboard, screenshot, sample case files
```

## Regulatory references

- Prevention of Money Laundering Act, 2002, and the PML (Maintenance of Records) Rules, 2005
- SEBI Master Circular SEBI/HO/MIRSD/MIRSDSECFATF/P/CIR/2024/78, June 6, 2024: Guidelines on AML Standards and CFT obligations of securities market intermediaries
  - Para 18(ii)-(iii): client risk categories and the Clients of Special Category list
  - Para 39: illustrative suspicious transactions
  - Para 41: attempted transactions are reportable regardless of amount
  - Para 74(ii): STR to FIU-IND within 7 days of concluding a transaction is suspicious
  - Paras 50-53: record retention of five years

## Limits

- Rules only. No ML model. Rules are easier to explain to an auditor or an FIU query. A model could re-rank the queue later, trained on analyst dispositions.
- Synthetic data separates more cleanly than real data. Real books have messy KYC, shared family bank accounts, and exchange or depository alerts arriving in their own formats.
- S08/S09 only see trades where both sides are this broker's clients. Cross-broker circular trading needs exchange surveillance data.

This is a learning project. It is not legal advice and not a production AML system.
