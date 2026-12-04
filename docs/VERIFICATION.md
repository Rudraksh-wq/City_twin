# Verification

What was checked, how, and the result. Items not listed here have not been re-verified in this
phase yet.

## Gemini and Kannada reports (2026-12-04)

Model reading reports: `gemini-3.5-flash-lite` through the Interactions API, `store: false`,
structured output with a JSON schema, thinking level minimal.

Test set: `data/sim/citizen_reports_generated.json`, 17 Simulated reports written by a different
model (`gemini-3.6-flash`) about places drawn by seeded random sampling from the gazetteer. One of
18 was removed on review because it was entirely in English. Eight are Kannada typed in Latin
letters.

| Check | Result | How |
| --- | --- | --- |
| Right road or landmark in the top 3, with Gemini | 13 of 17 | `scripts/eval_reports.py --record`, real calls |
| The same without a model | 10 of 17 | same script |
| Reply time over the 17 real calls | mean 5.6 s, slowest 13.1 s (free tier, includes any retries) | same run |
| End to end in the app with a new typed report | translated and placed in 2.9 s; Sony World Signal ranked first | real servers and Gemini, headless browser |
| Ticks during that call | 29 ticks, worst compute 3.5 ms, worst gap 100.6 ms | `/api/perf/ticks` |
| Replay of recorded replies | passes without a key | `tests/test_gemini_reports.py` |

A hit means a suggestion carries the expected name or, for a junction or flood point, lies within
250 m of it. The four misses with Gemini: "8th Main" (matched "8th Main Road", a different place
in the gazetteer), "HAL Old Airport Road" (matched "HAL Airport Road"), "Neelasandra Bazaar Street"
(only the area, Neelasandra) and "Munnekolalu" (no suggestion). The set is small, and one model
wrote it about another model's task, so it says little about real messages from real people.

## Not verified

| Item | State |
| --- | --- |
| OpenAI provider | unverified, no key |
| Gemini rewording the recommendation note | not run against the real service: feature 27 skipped by the project owner |
| `make preflight` and a demo runbook | not built: feature 29 skipped by the project owner |
| Offline operation with the network blocked or disconnected | pending: feature 28 deferred by the project owner |
| Software-rendering warning and low-power mode | not built: feature 25 skipped by the project owner |
