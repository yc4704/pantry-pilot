# v1 release review — 8 December 2026

Compared integration `53cbc1be72c1209a3196a1245a2b1cf6bfe82674` with v1
`0b8bac137034dcbed65bbce9c8b7aba09db188e6`. Git ancestry confirms that v1 includes
the integration branch. Ancestry alone is not a behavioral test.

## Retained behavior

- Search-first weekly planning and independently checked model-failure fallback.
- Original fitness targets, portion bounds and repetition constraints.
- Direct chat shortcuts, proposal confirmation and stale-state protection.
- Training check-ins, protection of already logged meals, inventory deduction and undo.
- English catalog display, photo review before inventory writes, bounded provider retries.
- Vision remains `glm-4.6v-flash`; hosted text must retain `GLM_TEXT_MODEL=glm-4.7-flashx`.

## New behavior and boundaries

v1 adds onboarding, dietary preferences, custom dishes, ranked replacements, off-plan
food logs, USDA lookup, nutrition-label reading and usage metrics. The catalog now
contains 64 recipes and 184 ingredients; these counts do not mean every recipe is
eligible for every profile.

Explicit manual "Save anyway" can accept calorie/protein/meal-energy deviations for
the selected day. It does not relax automatic weekly generation and does not waive
allergen, diet or budget checks. Report accepted deviations separately from compliant plans.

`DEMO_DB` separates demo state from `STATE_DB`. These are two shared workspaces,
not separate authenticated accounts for each visitor. Ephemeral deployment storage
does not preserve previous inventory or check-ins; seeding only restores demo content.

## Fresh verification

- JavaScript: 49 passed, 0 failed (`node --test tests/*.test.cjs`).
- The first full Python run exposed a Windows temporary-file cleanup failure in
  `test_latte_diagnostic_reaches_chinese_third_turn_and_scores_invalid_intent`.
  The evaluation snapshot used the SQLite transaction context without closing its
  connection. Replaced it with `contextlib.closing`; the same failing test passed
  on rerun (1 passed). No assertions or application constraints were weakened.
- Full Python run: 449 passed, 1 failed in 375.11 seconds. The sole failure is
  the cleanup issue above, subsequently repaired and verified with the targeted rerun.
  This is a full initial run plus a targeted fix verification, not a second full run.
- The complete affected chat test file then passed: 17 passed in 9.52 seconds.
- Hosted verification remains pending authentication.

## Deployment status

No Render settings changed during the initial review. The dashboard requires a
fresh GitHub sign-in. Before deploying, verify the Free plan, branch, existing
FlashX setting, `DEMO_DB`, and presence of the USDA key without displaying secrets.
After deployment, check the Live SHA and exercise the hosted UI. Local regression
results do not establish provider availability or successful cloud deployment.
