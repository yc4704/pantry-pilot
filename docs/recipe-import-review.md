# Source archive import review

Historical import, December 2, 2026. The download contained 613 source documents: 238 MedlinePlus and 375 HowToCook files. One HowToCook example template was quarantined, leaving 612 searchable candidates. The collection retained 635 file hashes, including supporting files, and Git blob checks for the pinned HowToCook snapshot.

The import found 233 complete MedlinePlus four-macro labels. Five records had missing or inconsistent fields. No HowToCook calorie estimate was admitted as a complete nutrition label. Sixty-nine Chinese records contained possible serving-count statements that still required review.

The quantity parser preserves ranges, alternatives, formulas, optional ingredients, footnotes and container units. It does not invent density conversions. Nineteen MedlinePlus and 61 HowToCook records passed its narrow quantity-structure check; fourteen MedlinePlus records were initially identified as scalable candidates. None of these counts implies planning approval.

## Quality findings

- A mango-shake label stating protein in mg was preserved rather than silently converted to g.
- A summer-breeze label lacked a fat unit.
- Apple coffee cake, chicken rice and winter crisp had incomplete macro fields.
- Chinese quantity ambiguity checks reduced an earlier structural count from 80 to 61.
- Exact-title and parsed-record checks found no duplicates; semantic duplicates were not exhaustively assessed.

Six sampled sources were compared with their records: whole-wheat yogurt rolls, veggie skillet eggs, classic honey flan, hot apple-orange cider, fruit pizza and baked cinnamon tortilla chips. The original ten curated recipe labels were also checked. Twelve import tests and 46 related tests passed at this historical stage; SQLite and JSONL exports agreed.

See [the import guide](../data_import/README.md) for reproducible commands, source attribution and license records. Later reviewed subsets are promoted separately; the archive is not loaded directly into meal planning.
