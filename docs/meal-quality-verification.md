# Meal-quality policies and initial verification

Historical stage, December 3, 2026. These policies addressed plans that passed daily arithmetic while containing tiny breakfasts, oversized mains or excessive repetition.

The reviewed defaults allow a recipe/family at most four times per week, at most two consecutive days in one slot, and distinct families within a day. Serving ranges are recipe-specific and use quarter-serving steps. Drinks, granola, side dishes and reference-only records are excluded from standalone meal slots. Meal-level energy checks supplement daily totals.

At this stage, 19 of 34 records were standalone options. A default plan used nine recipes, passed seven days and cost $59.86 under scenario prices. The unchanged 30-minute profile still failed. Removing the time limit produced a $59.57 plan, but that was a diagnostic control, not success on the original profile. A zero-budget request failed and an oversized four-serving proposal was rejected with HTTP 422.

Earlier plans could repeat two recipes fourteen times or use a plate equivalent to 687.5 g cooked rice and 5.5 eggs. Reviewed portions instead exposed actual quantities, such as 250 g rice and two eggs. These are product defaults, not clinical portion prescriptions.

A provider failure preceded the recorded successful live run. The historical suite passed 100 Python tests. Calculation and quality modules are `app/quality.py`, `app/portions.py` and `app/practical.py`; independent checks are in `evaluation/`. The later [quick-meal review](quick-meal-review.md) records the exact failed-profile recovery after adding suitable data.
