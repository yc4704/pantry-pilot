# Reusable backend workflows implementation plan

User authorization: implement the five proposed backend gaps now, retaining the existing frontend and avoiding a rewrite. Continue feature/mobile-today-backend from a66ba68. Use writing-plans and executing-plans inline.

## Design and decisions

Extend existing FastAPI + SQLite services. Alternatives were embedding logic in the new frontend or replacing the planner; both duplicate existing verified arithmetic and make frontend changes expensive. Chosen implementation: versioned server resources, common verified proposal/approval workflow, model interprets chat intent only. No new dependencies, external data or generated recipes. Single-user local prototype remains the scope.

Profile and inventory share a versioned settings document. GET returns explicit unset/default or legacy plan seed until first PUT; a profile PUT saves the whole Profile including pantry; a pantry PUT changes only pantry. Settings edits never rewrite approved plans. Plans retain snapshots. Consumers explicitly pass saved Profile to existing generation endpoints. Pending proposals track settings revision when relevant and become stale after settings edits.

GET week selects a Monday and returns that week's latest approved snapshot with fresh assessment and logs; never substitutes a different week. Meal replacement operates on a selected dated plan version, today or future, one unlogged slot, catalog candidates only. Approval uses current logs and rejects mutations to logged or past slots across all proposal paths. Existing approved overrides cannot silently disappear in generic replacements.

Training fallback: only after fixed-recipe portion search fails, try one catalog recipe replacement plus remaining portion adjustment with bounded work. Preserve other days and logs. Report limitations and no solution explicitly. An unrelated historical nutrition miss must not prevent improving an otherwise valid current day: expose historical deviations separately, retain current/future nutrition and all food, budget and quality checks.

Chat is a bounded persistent conversation: current date/week/plan context, last few turns, schema-validated intent (summary, replace, clarify). One tool action maximum per turn, no autonomous approval, no free-form claims about invented nutrition. Ambiguous date/slot/recipe -> clarification. Recipe IDs must be catalog members. State changes during model execution fail or require refresh. Existing form endpoints remain available when GLM fails.

## Tasks and validation

- [x] 1. Profile/pantry + week resources: schema, atomic revision checks, validation, restart and absent-week tests.
- [x] 2. Common preservation guard + single-meal replacement: logged/past locks, target overrides, stale proposals, bounded catalog search and approval tests.
- [x] 3. Training recipe fallback: success after portion-only failure; infeasible result; unchanged eaten/other days; historical deviations separated.
- [x] 4. Chat: persistent bounded context, clarification then replacement, hallucinated IDs, model failures, concurrent turns and stale plan tests.
- [x] 5. API contract, real-catalog smoke, full regression and independent review complete; deliver by commit/push to same feature branch. No main merge or running-container replacement. Live GLM completion remains externally unverified due rate limit and timeout, recorded below.

## Review focus

Race between model call and saved state; generic approval bypassing log locks; separate week queries; inventory edits losing profile settings; partial historical consumption blocking useful current-day changes; malformed model dates/IDs causing unintended edits. Tests should exercise these boundaries. No claim of live model verification from mocked tests.

## Execution ledger

1: RED missing endpoints -> GREEN 2 resource tests.
2: RED 6 replacement tests -> GREEN; existing snapshot tests now change unlogged lunch or explicitly undo before changing breakfast. Full-week approval checks actual intake, so stale-plan fixture approves next week rather than an invalid current-day plan.
3: RED portion-only failure -> GREEN catalog replacement fixture; 41 resource/replacement/day/check-in tests passed together.
4: RED missing chat routes -> GREEN 6 chat tests. Chat revisions do not approve proposals.
Final independent review: two P2 findings, both reproduced RED then fixed GREEN: actual date rollover and atomic chat/proposal commit. Final chat suite 8 passed; full Python suite 161 passed, 1 upstream Starlette deprecation warning; JavaScript state tests 7 passed.
Ruling: historical calorie/protein misses are reported separately rather than blocking current/future edits. They remain visible; food constraints, current/future nutrition and weekly budget still gate approval. Cost: passed means the editable plan complies, not that past intake met targets.
Ruling: first chat release supports plan summary, clarification and single-meal replacement. Whole-week generation and profile changes retain explicit existing form APIs; no general nutrition advice or autonomous save. Cost: the frontend needs buttons/forms for unsupported intents.
Real catalog smoke: approved one dinner replacement only after confirmation; training portion adjustment passed; partial-breakfast fallback still had no valid candidate and correctly rejected approval. This fixed example is retained, not hidden or re-labelled successful.
Live GLM first attempt: clarified missing meal, then provider rate limited; saved plan version remained 1. Evidence saved separately. No secret or real user plan used.
Live GLM second attempt: first request timed out; saved version remained 1. No further retries or hidden fallback. Provider-dependent end-to-end verification remains a stated limit, not a pass.

