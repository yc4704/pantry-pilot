# Mobile interaction design record

Historical design specification, December 4, 2026. The Kitchen, scan, meal-detail and swap work described here has been integrated. Current API contracts and observed results take precedence over this design record: [mobile guide](../mobile-frontend.md), [Kitchen API](../kitchen-swap-api.md), [integration verification](../cloud-integration-verification.md).

## Design references

The [14 static design boards](../design/README.md) were exported from a Claude-assisted prototype. They are illustrative references rather than runtime test evidence. The interface uses a cream background, green/mint accents, coral emphasis, Nunito, outlined cards and emoji food illustrations.

## Interaction decisions

- Bottom navigation: Today, Week, central camera, Kitchen and Me. A floating Avo button opens chat and is hidden when a sheet is open.
- Kitchen has Shelves and To buy views. Shelves groups ingredients by storage zone and compares stock with remaining-week demand. To buy groups shortfalls with meal references and scenario costs; confirmed purchases update pantry quantities.
- Spices with canonical unit `tsp` are presence-only and are not deducted by meal logging.
- Camera opens scan/manual choices. A photo produces a review card with catalog matches and quantity inputs. Unknown ingredients cannot be saved. Scan cards are client-side and disappear on reload; corrections are made in the card, not by free-form chat.
- Meal details show log, servings and swap actions. Logging uses quarter-portion choices; logged meals must be undone before servings or recipes change. Ingredient quantities scale by source servings.
- Swap offers up to three verified distinct options. Selection creates a proposal and requires explicit approval. The Avo link carries the selected meal/date as context for a chat replacement.
- Recipe instructions use readable steps, ingredient context and duration labels. Values come from backend/catalog data; illustrations do not establish nutrient facts.

## Implementation checks

Logging and pantry deduction are atomic and undo restores actual deductions. Swap-option browsing persists nothing. Remaining groceries use current pantry and unlogged meals from today onward, rather than the original plan's frozen assessment. Stale writes return 409 and require refresh.

English recipe display is supplied by the reviewed presentation overlay, including legacy titles. High targets combined with restrictive exclusions may still have insufficient coverage. Provider rate limits remain observable. Test seed plans and mocked UI states are distinguished from live model generation in the verification record.
