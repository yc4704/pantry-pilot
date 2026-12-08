# Multi-turn workflow and real-photo follow-up — December 8

## Finding

Two real FlashX conversations completed the clarification, dinner replacement, approval and reload workflow. Both real vision requests were rate-limited. Human meal ratings and a diverse photo benchmark are still pending; their templates are not completed evaluations.

## Configuration and boundaries

- Application baseline: `898a471`; no production application behavior changed for this evaluation.
- Local FastAPI TestClient with the production catalog and temporary SQLite databases; actual BigModel calls. No browser automation or hosted Render requests in this run.
- Text: `glm-4.7-flashx`, six application requests, one English and one Chinese three-turn conversation. Each conversation was run once, not three times.
- Vision: unchanged `glm-4.6v-flash`, two application requests, each with one provider retry.
- The previously verified fitness menu was seeded with the current week. Training-day targets remained 2300–2900 kcal and at least 110 g protein; rest-day targets remained 2000–2600 kcal and at least 100 g protein.
- This is a development study. Reusing the same known menu does not establish held-out generalization, concurrency safety or population-level performance.

## Multi-turn results

| Check | English | Chinese | Meaning |
|---|---|---|---|
| Ambiguous request asks for clarification | Pass | Pass | No approved meal changed |
| Follow-up specifies today's dinner | Pass | Pass | Conversation context produces a replacement candidate |
| Dismiss without approval, then reopen state | Pass | Pass | Existing menu is unchanged |
| Explicit approval and reload from new app instance | Pass | Pass | Exactly today's dinner changes; version increments once |
| Independent arithmetic and practical rules after saving | Pass | Pass | All seven days pass targets; portions and repetition pass |
| Duplicate approval | Pass | Pass | Same version returned, no second revision |
| Ask for menu after save | Pass | Pass | Summary context references the saved version |

The machine-readable record has 12 checkpoint rows: arithmetic and practical checks are embedded in approval rows, not additional independent trials. All 12 rows passed. Six of these rows invoke real text-model requests; the other six check persistence and approval behavior.

English chat times: 1.456 s, 2.923 s, 67.948 s. Chinese chat times: 1.099 s, 1.064 s, 1.548 s. One successful request still took almost 68 seconds. These are local end-to-end API times, not deployed UI latency.

Cancellation is deliberately described narrowly: the mobile interface closes the candidate without approval. There is no server-side revocation endpoint. The draft remains stored and can still be approved later. Do not describe this as a permanently cancelled proposal. Browser click behavior was inspected in source, not exercised in this run.

## Photo results

| Existing dataset photo | Result | Time | Inventory unchanged | Recognition-to-save |
|---|---|---:|---|---|
| Banana | HTTP 429, provider 1305 | 6.491 s | Yes | Blocked |
| Tomato | HTTP 429, provider 1305 | 7.307 s | Yes | Blocked |

The photos are existing Fruits-360 100x100 images; source URLs and image hashes are retained in the JSON record. Labels come from the dataset categories and assistant visual inspection, not independent human annotation. The simple white-background images cannot represent mixed refrigerator scenes. The originals remain outside public Git.

No recognition output was available to score. End-to-end completion was 0/2 in this small window; semantic recognition accuracy is unmeasured, not 0%. Inventory confirmation/reload was not reached. Earlier successful live smoke evidence does not contradict these failures; provider availability varies.

## Prepared human evaluation

- `evaluation/review_pack/meal-review-packet.md`: three actual saved weekly menus (standard, quick fitness, Chinese preference), with ingredient quantities, source links and preparation instructions.
- `evaluation/review_pack/meal-ratings.csv`: nine blank response rows for three independent reviewers. No ratings have been invented or collected.
- `evaluation/review_pack/photo-labels.csv`: 25 planned images across single ingredients, multiple ingredients, packaging, occlusion/dim light, and non-food scenes. All rows await photos and human labels.
- `evaluation/review_pack/README.md`: labeling and scoring instructions. Human judgments must be recorded before discussing results or changing menus.

## Recommended next actions

1. Limit total chat waiting time; keep direct actions accessible. The successful 68-second query is still a usability problem.
2. Collect the 25 photos and labels before running the full vision benchmark. Report availability separately from precision/recall; do not repeatedly retry until a desired result appears.
3. Have reviewers independently score actual meals. Fix specific portion, pairing or repetition complaints and compare against retained originals.
4. Complete real recognition-to-inventory confirmation when provider access succeeds. Test correcting mappings and entering quantities explicitly; never infer grams from photos.
5. If the product needs permanent cancellation, specify and implement draft revocation separately. Current dismissal does not revoke drafts.
6. The previously diagnosed milk-free breakfast coverage gap remains unresolved by this evaluation.

## Evidence

Related regression checks passed: 47 tests across chat, replacements, vision, vision reliability and resources, with one dependency deprecation warning. These mocked/deterministic tests are recorded separately from the six real text calls and two real vision calls. The first sandbox run stalled without results and was stopped; the same suite completed outside the sandbox in 3.59 seconds.

- `artifacts/workflow-pilot-20261208.json`
- `artifacts/photo-smoke-20261208.json`
- Runners: `evaluation/workflow_pilot.py`, `evaluation/photo_smoke.py`. Both refuse to overwrite existing evidence to prevent accidental repeated paid calls.
- Review-pack generator: `python -m evaluation.prepare_review_pack` (no API calls). Do not rerun over completed human forms; copy completed responses into a separate results file first.
