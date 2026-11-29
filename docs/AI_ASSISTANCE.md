# AI Assistance

This project was developed with substantial help from an AI coding agent, **Anthropic Claude (Claude Code)**,
working under the direction of the repository owner.

| Area | How AI was used |
|---|---|
| Source code | Most of the application code (data pipeline, analysis functions, PySide6 interface, console menu, reporting) was written by the AI agent and iterated on through review and testing. |
| Tests | The automated test suite was written by the AI agent; every value it asserts was checked against an independent recalculation from the raw CSV (`tests/test_independent_reference.py`). |
| Data work | Dataset search, raw-data audit, the price-semantics analysis and the synthetic stock model were carried out with the AI agent. |
| Documentation | README, dataset notes and technical documents were drafted by the AI agent. |

The owner defined the goals and constraints, made the scope decisions (for example, analysing categories
instead of inventing product IDs, keeping stock data explicitly synthetic) and reviewed the running application.
No third-party code was copied into the repository; third-party libraries are used only as declared dependencies
in `requirements.txt`.

Screenshots in `docs/screenshots/` are captured from the running application by `scripts/capture_screenshots.py`;
they are not mock-ups.
