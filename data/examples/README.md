# Example JSON (test fixtures)

Every `.json` file here is loaded by the tests and must match its contract exactly. To write one in a browser chat, paste the matching schema from `docs/plan/schemas/` and ask for JSON that validates against it.

The file name's prefix picks the contract:

| Prefix | Contract | Schema |
|---|---|---|
| `mandate_` | Mandate | `docs/plan/schemas/mandate.schema.json` |
| `shortlist_` | Shortlist | `docs/plan/schemas/shortlist.schema.json` |
| `call_result_` | CallResult | `docs/plan/schemas/call_result.schema.json` |
| `recommendation_` | Recommendation | `docs/plan/schemas/recommendation.schema.json` |

Names for the demo story: `shortlist_run1.json`, `call_result_run1_d.json`, `call_result_run1_a.json`, `call_result_run1_b.json`, `recommendation_run1.json`, and the same with `run2` (calls to b, c, a).

The rule files in `data/` have schemas too: `company_policy.schema.json`, `scoring.schema.json`, `sourcing_rules.schema.json`, `category_profile.schema.json`, `regions.schema.json`.

`tests/test_content.py` also checks that the files agree with each other: every `default` / `inferred` provenance names a policy key (`company_policy.json: <key>`) or rule id that sets the same value; the calls in `call_result_runN_*` are exactly the candidates `shortlist_runN` selected, with the same persona ids; plans use only non-escalated calls, and every call with an `escalation_reason` is in `needs_decision`; called suppliers pass the mandate's region limits; each plan's `scores`, `landed_total` and `lead_time_days` follow the formulas in `app/domain/scoring.py`, and plans are ranked by `total_score`; `weights_used` and `total_score` follow `scoring.json`; each deviation's `origin` matches the mandate's provenance.

Common mistakes the tests catch:
- an unknown or misspelt key (every key must be in the schema);
- a `verified` fact without a `source`;
- an `inferred` value in a hard field of the mandate (only `target_*`, `preferred_*` and `nice_to_have_*` may be inferred);
- a two-supplier plan without `split_explanation`;
- a region that is neither a country nor a group in `data/regions.json`;
- an escalated call without `escalation_reason`.
