# PantryPilot mobile design (v0)

Static exports of the design canvas, rendered 2026-12-04 at 390 px wide (1.5× pixels). The live canvas
is https://claude.ai/artifact/QwDpxKEMxzmVVas79bPQVs. It is private to Xinyue, so these PNGs are the
shared reference for the team, the report and the video.

The early boards (Today, Week, Me, Ask Avo) still show the old bottom nav: a "+" button and a Shop tab.
The app now uses **Today · Week · camera · Kitchen · Me**, with a floating Avo bottom-right, as on the
later boards.

| # | Screen | File | Route in the app |
|---|---|---|---|
| 1 | Today (training day) | [01-main.png](01-main.png) | `#/today` |
| 2 | This week | [02-week.png](02-week.png) | `#/week` |
| 3 | Me: profile and targets | [03-profile.png](03-profile.png) | `#/me` |
| 4 | Ask Avo: proposal card | [04-assistant.png](04-assistant.png) | `#/avo` |
| 5 | Meal detail: one action row, ingredient shelf, recipe card | [05-meal.png](05-meal.png) | `#/meal/<slot>` |
| 6 | Log meal: portion popover | [06-meallog.png](06-meallog.png) | meal detail |
| 7 | Servings popover | [07-mealservings.png](07-mealservings.png) | meal detail |
| 8 | Swap: 3 verified options | [08-mealswap.png](08-mealswap.png) | meal detail |
| 9 | None of these: tell Avo, with a context chip | [09-avoswap.png](09-avoswap.png) | `#/avo` |
| 10 | Kitchen: shelves | [10-kitchen.png](10-kitchen.png) | `#/kitchen` |
| 11 | Kitchen: to buy | [11-groceries.png](11-groceries.png) | `#/kitchen` |
| 12 | Camera button: 2 choices | [12-scansheet.png](12-scansheet.png) | any page |
| 13 | Scan result card in Ask Avo | [13-scanchat.png](13-scanchat.png) | `#/avo` |
| 14 | Add manually | [14-addmanual.png](14-addmanual.png) | Kitchen |

Numbers and dishes in the mockups are illustrative. The running app shows backend-computed values from
the reviewed recipe catalog. Product rules behind these screens are in `docs/handoff/next-sprint.md` §2.
