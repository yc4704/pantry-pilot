# Mobile integration and data readiness

The December 3, 2026 audit compared the proposed mobile interface with the existing calculation backend. Profile, dated plans, logs and training check-ins required application-state logic rather than another external dataset. Those interfaces are now implemented; their current contracts are linked below.

| Interface | Backend contract |
|---|---|
| Today and meal logging | [Today API](mobile-today-api.md) |
| Me and pantry | [Profile/pantry API](backend-workflows-api.md) |
| Week and Ask Avo | [Plans/chat API](backend-workflows-api.md) |
| Training/rest check-in | [Check-in API](training-checkin-api.md) |
| Kitchen, groceries and swaps | [Kitchen API](kitchen-swap-api.md) |
| Photos | [Photo-assisted entry](photo-recognition.md) |

## Data boundaries

Food.com was downloaded and audited but does not supply production arithmetic. Reviewed MedlinePlus/HowToCook subsets and explicit combination recipes do. USDA offline extracts support selected nutrient estimates. ERS/BLS prices are not integrated; current prices are scenarios or user quotes.

Profile values, pantry quantities, logs and check-ins are user/application state, not externally sourced training data. New external datasets are unnecessary for recording these events. Additional recipes can improve constraint coverage; observed price data and licensed recipe photography would support different claims that remain outside the current evidence.

The mobile interface uses illustrative emoji rather than a licensed photographic recipe catalog. It does not infer nutrition targets from body measurements, diagnose health needs or generate unverified recipes outside the reviewed library. Current evidence is in [VERIFICATION.md](../VERIFICATION.md).
