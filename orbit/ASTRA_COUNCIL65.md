# Astra council: entry and position discussion

Original project: https://github.com/Jakeschincariol/day-trader-skill (MIT).
It describes 11 workflow functions, not eleven independent debating models.
Here those functions are adapted as eleven review personas, combined with the
ten Council65 personas, and an independent chair. The execution/review persona
has no broker permission, and US-equity earnings/Congress disclosures roles
should abstain when irrelevant to crypto. The original pack requires confirmation
for real orders; this implementation does not implement live execution at all.

Two rounds: 21 independent first opinions, 21 rebuttals seeing all 20 other
first-round opinions, and a chair (43 requests per full debate). The host can
use `orbit.astra65.Astra` transport on the official OpenAI Responses API with
exact model `gpt-6.3-astra`, structured outputs, high reasoning effort,
limited per-request output, explicit per-session request and approximate cost
budget, no model fallback or tools and store=false. Cost uses observed usage
at standard short-context list rates, conservative pre-reservation estimates,
and is not a billing guarantee. No key in source. Model transport is opt-in,
only reads OPENAI_API_KEY from its own host environment. A paid call was not
made in development: key not configured. Tests used stub responses.

Before entry the deterministic filter checks fixed trade geometry, cost-adjusted
reward/risk, historical path EV and alignment of closed H1/H4/D1. News, whale,
minute, portfolio margin and current quote are explicitly unavailable in the
archive. A model veto, invalid/incomplete debate, no consensus or insufficient
data yields WAIT. The model can never override the deterministic filter.
Even PAPER_REVIEW_PASS is historical research, not order approval.

During position management use expanded=True in debate_llm65; the minute monitor
passes this when a trusted host injects model transport. Entry never changes,
stop cannot widen, existing stop/target hits precede recommendations. The
optional synchronous model transport still needs an asynchronous queue and
fresh quote/version revalidation before any production use; do not run a
43-call debate in a webhook request or on a live order path.

## Local test / explicit candidate
`PYTHONPATH=.:orbit python -m unittest discover -s orbit -p 'test_*65.py'`
`python -m orbit.entry_council65` produces offline results.
`python -m orbit.entry_council65 --candidate WLFI 2026-12-14T12:00:00Z .00684 .0070428214 .0063329464`
For a candidate that passes the research gate, an operator may add
`--astra --max-dollars 10 --journal local-council.jsonl` with OPENAI_API_KEY
configured securely in host. No paid calls in the offline batch.
Existing API accepts entry_review=1 for deterministic historical review only.

## Actual validation
142 same historical trade plans, not live fills. Rule-gate selected 17,
rejected 125. Selected average return -0.0206%, positive share 29.41%;
rejected average +0.1726%, positive share 51.2%. Control subset selected
7 with mean -0.6774%. Therefore this gate is not a profitable validated
entry filter and MUST NOT be treated as production approval. No genuine
Astra debates in this experiment. No liquidation, funding, live execution,
live TradingView or Telegram delivery enabled. No real orders submitted.
