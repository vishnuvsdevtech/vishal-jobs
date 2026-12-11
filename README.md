# Jobs for Vishal

A daily-refreshed job board for a **platform / backend engineer** — Python, Kubernetes,
distributed systems, enterprise networking — with a LinkedIn Jobs-style layout.

## Where the jobs come from

Two kinds of source, and the distinction is the design:

**Company ATS boards** — Greenhouse, Ashby and Lever publish their openings on public
JSON endpoints meant to be read. Fresher than any aggregator, and every link goes to
the company's own posting rather than a redirect wrapper.

**Aggregators** — Remotive, Arbeitnow, Himalayas, Jobicy, RemoteOK, We Work Remotely.
Wide but noisy; several are remote-only or Europe-skewed, which is why region scoring
exists.

**Not used:** LinkedIn (no public API; the guest endpoint returns 429 from most hosts),
Naukri, Indeed (bot-blocked), Instahyre (endpoint moved, now 404).

## Scoring

`profile.json` holds keyword weights, title boosts, blocked title words and location
weights. A role is kept only if it scores ≥ 22, its title contains an engineering
signal, and it does not match a blocked phrase — that last filter exists because
score alone let "Head of Industrial Relations" through on the word *platform*.

Region scoring is honest about eligibility: India +26, Remote-global +12, Gulf +10,
Europe +8, **US/Canada −28**, plus a −22 penalty for explicit US-only language and
−40 for a blocked title.

## Running it

```bash
python3 ingest.py     # writes data/jobs.json
python3 -m http.server 8960   # then open http://127.0.0.1:8960/
```

`.github/workflows/update.yml` runs the same command at 02:30 UTC (08:00 IST) and
commits `data/jobs.json` only when it changed.

## What it does not do

It never applies to anything. There is no auto-apply, no account, no tracking — the
"Open posting" button goes to the company's page and stops there.
