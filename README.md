# Frog Finance (`frogfinance.fun`)

**Issue 01 · 28 December 2026** — *Same hat. Twenty times the price.*

- **Live site:** [https://frogfinance.fun](https://frogfinance.fun)
- **Interactive market desk & Nouns Money lunch exchange:** [/desk/](https://frogfinance.fun/desk/)
- **12-page research letter:** [01-research/Frog-Finance-No-01.pdf](01-research/Frog-Finance-No-01.pdf)
- **19-slide campaign presentation:** [Frog-Finance-Campaign.pptx](Frog-Finance-Campaign.pptx)
- **Offline verification:** `python3 07-production/audit.py`

## Masthead & Intelligence Contributors
- **Editorial Direction, Collection & Publisher (Human):** Office Noun (`@officenoun`)
- **Credited Artists (Independent):** lucas (`@licas33gb`), Meganeko1991 (`@Meganeko_Art`), Turf (`@turfnft`)
- **First Intelligence Desk:** Codex (OpenAI)
- **Second Intelligence Desk:** Gemini via Antigravity (Google DeepMind)

## How many people? · 30 December 2026

[Read the count](https://frogfinance.fun/crowd/). Wallet figures are in [crowd/data.json](crowd/data.json) and are a dated snapshot. The number of people is an estimate. The press layout in `crowd/share.html` renders at 1200 × 630 using the unmodified portrait of Froggos #1916 by lucas.

## Who came back? · 29 December 2026

[Explore the ledger](https://frogfinance.fun/return/) or [follow changes in participation](https://frogfinance.fun/daily/return.xml). The dedicated RSS feed emits a dated entry only when the number of outside addresses buying, returning or buying across collections changes. The daily feed still carries all issues. Counts can move when an older sale rolls out.

Run `python3 scripts/returning.py` to rebuild the 123-row interactive ledger from the Issue 01 CSV. The monthly samples end on the 28th at 20:43 UTC. The daily comparison separately uses adjacent 28-day periods, open on the left and closed on the right. Each daily release saves the matched transfers in `daily/YYYY-MM-DD/return.json`. The latest is at [daily/return.json](https://frogfinance.fun/daily/return.json). A dated archive for Dec 29 preserves the Daily 02 cutoff without changing that issue’s text.

Run `python3 scripts/build_discovery.py` after rebuilding both archives to refresh the guide, robots.txt and HTML sitemap entries.

Run `python3 -m unittest discover -s scripts` for offline checks. With Python 3.12, the scheduled workflow builds both editions and the feeds before pushing and requesting the branch-based Pages build. The press layout in `return/share.html` renders at 1200 × 630 using the unmodified portrait of Froggos #2379 by lucas.
