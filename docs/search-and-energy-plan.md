# Search recovery and targeted complete-meal expansion

User authorization: fix demonstrated search misses, add verified breakfast/high-protein high-energy meals, keep screenshot targets unchanged, test and push existing feature/mobile-today-backend branch. Starting production commit ff2c7e2; previous diagnostics retained as pre-change evidence.

Architecture: existing planner, reviewed finite portions, same 3 meal slots and API. Preserve fast bounded beam and add bounded diversity-first backtracking when it misses; enlarge deterministic repair pool to the full eligible catalog only after shortlist failure, keeping LLM prompts bounded. No claim of complete solver or global optimality. No weakening targets, budget or repetition checks.

Data approach: source-grounded complete meal combinations with reviewed original recipe quantities plus measured additions from USDA SR Legacy archive. Label app-authored combinations and estimated assembly time separately from published source facts. Preserve base portion caps; family-group variants with parents. Keep cooked/prepared dependencies explicit. No invented source recipe/brand/price/nutrition. Scenario prices remain scenario prices. Existing recipe source text/labels remain unchanged.

- [x] Search RED/GREEN: original 1800–2400 / 90g cases with and without 30 minutes, same catalog and shortlist. Budget failure retained; eligible full-pool recovery tested. Independent arithmetic/practical verification retained.
- [x] Data: extracted official archived USDA identities, preserved parent source facts, added byte-reproducible promotion builder and evidence. Eight new complete plates integrated, with explicit source assumptions and shared families.
- [x] All four original targets, budget75, empty pantry, no exclusions: 16/16 cases pass across both time filters and both starting candidate pools. Runtime agent/API integration and rest->training adjustment tested separately.
- [x] Full tests, one independent final review and updated evidence/docs complete. Push to the existing branch authorized by user; no main merge or running-container replacement.

Review focus: budget/stock memoization in backtracking; different day targets; missing price; family alias consistency; portion provenance; added allergens; time estimates and pre-cooked dependencies; independent recomputation; retained failure evidence.

## Execution ledger

Search: original 1800 cases RED (two failures) → GREEN; budget zero still fails without replacing the draft. Added bounded diverse recovery and filtered full-catalog expansion.

Data: missing fitness records RED → GREEN; quantities/nutrients recompute from parent and archived USDA evidence. Eight complete plates, seven new ingredient identities; promotion byte-identical on rebuild.

Training: original single-swap recovery failed for both no-log and logged-breakfast high-target cases. Joint remaining-meal search RED (two failures) → GREEN, retaining 12,000-combination cap and protected meals/days.

Final: fixed breakfast variant family repeat bypass — test_parent_and_breakfast_variant_cannot_bypass_weekly_family_limit RED→GREEN; validator, beam/backtracking and independent evaluator now count breakfast families. Final suite 180/180; Node 7/7; matrix 16/16; source/data evidence hashes verified. No deferred review findings or unresolved rulings.
