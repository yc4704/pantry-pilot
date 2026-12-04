# 记餐扣库存、换餐选项与剩余周采购清单接口

2026-12-04，分支 `feature/mobile-frontend`（任务来自 [next-sprint 交接](handoff/next-sprint.md) 第 3 节 A/B/C）。增量扩展现有 FastAPI + SQLite，不调用 LLM，不新增菜谱或营养数据。手机端 Kitchen、换餐面板如何使用这些接口，见 [mobile-frontend.md](mobile-frontend.md)。

本文取代旧文档中的两处描述：[mobile-today-api.md](mobile-today-api.md) 的“记录不扣库存”，以及 [backend-workflows-api.md](backend-workflows-api.md) 的“不自动扣除已吃食材”。

## A. 记餐扣库存

请求格式不变，仍是 `PUT /api/meal-logs` 和 `DELETE /api/meal-logs`（见 [mobile-today-api.md](mobile-today-api.md)）。变化在于写日志的**同一个** `BEGIN IMMEDIATE` 事务里，会同时调整档案中的 `pantry`。

**扣多少。** 菜谱每样食材的用量为：

```
quantity × planned_servings ÷ recipe.source_servings × portion
```

- 目录单位为 `tsp` 的食材视为香料，只记“有 / 没有”，**不扣**。
- 每样实际扣 `min(库存, 用量)`。库存没有的食材跳过；不够时扣到 0 为止，不会出现负数。
- 扣到 0 的库存项直接从 pantry 删除；撤销或改份量时会重新加回。

**日志新增字段 `pantry_used`。** PUT 的返回值和保存的日志都会带上实际扣掉的量，撤销时按它精确还原：

```json
{"id":"...","date":"2026-12-03","meal":"breakfast","portion":1,
 "pantry_used":[{"ingredient_id":"rice","amount":100,"unit":"g"},
                {"ingredient_id":"egg","amount":1,"unit":"count"}],
 "...":"其余快照字段不变"}
```

**改份量。** 对同一餐再次 PUT 新的 portion 时，先按旧日志的 `pantry_used` 还回去，再按新份量重新扣。

**撤销。** `DELETE /api/meal-logs` 在同一事务内还原 `pantry_used`，返回值新增 `pantry_restored`，前端撤销横幅可以直接用：

```json
{"deleted":true,"date":"2026-12-03","meal":"breakfast",
 "pantry_restored":[{"ingredient_id":"rice","amount":100,"unit":"g"}]}
```

**版本与冲突。**
- 每次记餐、改份量、撤销都会让档案 `version` 加 1。Me 页和库存页保存前必须重新 `GET`，否则会收到 409。手机端的做法是先取最新库存，把改动套上去再保存。
- 如果档案从未独立保存过（`source` 为 `latest_plan` 或 `default`），第一次记餐会把最新餐单里的档案存为独立档案（version 0 → 1），再扣库存。
- 计划版本过期（409）时整个事务回滚，日志和库存都不变。
- 本次改动之前的旧日志没有 `pantry_used`：撤销时不还原任何东西；改份量时不还原，只按新份量扣。

## B. 换餐选项

`POST /api/proposals/replace-options`

```json
{"date":"2026-12-04","meal":"lunch","plan_version":1,"timezone":"America/New_York"}
```

请求体就是 `replace-meal` 去掉 `recipe_id`：带上非空 `recipe_id` 会返回 422；可选 `week_start` 必须与 date 同周。**不保存任何东西**，不会创建 proposal。

返回当前这一餐，以及最多 3 个**不同菜谱**、且通过全部检查的替代方案，最好的排在前面：

```json
{"current":{"recipe_id":"fitness:tuna-bean-melt","title":"Tuna veggie melts with black beans","servings":1,"kcal":798.0,"protein_g":53.3},
 "options":[{"recipe_id":"fitness:stuffed-potato-chicken","title":"Stuffed potato with chicken and almonds",
             "servings":1.0,"kcal":818.7,"protein_g":57.4,"minutes":20.0,
             "day_kcal":2420.2,"day_protein_g":159.4,"estimated_purchase_cost":56.4}]}
```

- `kcal`、`protein_g`：这一餐按该份数计算的营养（保留 1 位小数）。
- `day_kcal`、`day_protein_g`：换上之后当天的预计总量，即已记录的餐加上剩余计划餐。
- `estimated_purchase_cost`：换上之后**整周**的预计采购费，沿用 replace-meal 的计算，对照的是计划里冻结的库存快照；没有价格时为 null。
- `minutes` 可能为 null。
- 搜索与 replace-meal 共用：最多看排名前 24 道菜，每道在审核过的份数档位里取最好的一组。排序依据为 `(与原份数之差, 检索排名, 费用)`。少于 3 道合格时就返回少于 3 个，没有合格时 `options` 为空数组。
- 错误和 replace-meal 一样：已记录的餐、过去日期、计划版本过期、时区不一致返回 409；参数不合法返回 422。

**选定之后**，调用原有的 `POST /api/proposals/replace-meal` 并带上该 `recipe_id`，再 `POST /api/proposals/{id}/approve`。replace-meal 会重新搜索、重新校验，相同条件下得到相同的份数（有测试覆盖）。如果在此期间有新的记餐或打卡，approve 仍会按原规则返回 409。

## C. 剩余周采购清单

`GET /api/groceries?week_start=2026-11-30&timezone=America%2FNew_York`

两个参数都可选：不传 `week_start` 就取所选时区的本周一，传了必须是周一，否则返回 422。

**计算范围。** 只计算该周**已确认**餐单中、从今天起**尚未记录**的餐，对照**当前档案里的库存和价格**，而不是计划里冻结的库存快照。所以记一顿餐、或往库存里加东西之后，清单会立即变化。“今天”按已确认餐单的时区判断。不做覆盖和营养检查，因此不会出现缺餐之类的违规提示（这也是不复用 `/api/assess` 的原因）。

```json
{"week_start":"2026-11-30","timezone":"America/New_York","plan_version":1,"settings_version":3,"budget":90.0,
 "estimated_purchase_cost":22.57,
 "groceries":[{"ingredient_id":"banana_small","name":"Banana, small, one whole","unit":"count",
               "required":1.0,"pantry_used":0,"to_buy":1.0,"unit_price":0.25,"estimated_cost":0.25,
               "price_basis":"classroom scenario, not observed market price",
               "meals":[{"date":"2026-12-04","meal":"breakfast","recipe_id":"fitness:banana-protein-bowl"}]}],
 "meals":[{"date":"2026-12-04","meal":"breakfast","recipe_id":"fitness:banana-protein-bowl","servings":1.0}]}
```

- `groceries` 每行就是 `assess()` 的采购行，外加 `meals`：剩余的哪几顿用到了这样食材。Kitchen 的 Today 标签和 To buy 的“哪些餐用它”都读这个字段。
- 香料行也在里面，带有按数量算出的 `to_buy`；手机端把香料当作“有 / 没有”处理，有就不列入要买。
- `estimated_purchase_cost` 为全部行的合计；有缺价食材时为 null。
- 该周没有已确认餐单时返回 `plan_version: null`，`groceries`、`meals` 为空，费用为 0。

## 验证

新增测试：`tests/test_pantry_deduction.py`（9 项，覆盖：整份扣减、份数缩放、改为 3/4 先还后扣、撤销精确还原、库存没有的食材跳过、不足时扣到 0 且撤销后加回、香料不动、过期版本库存不变、记餐后库存页必须重新拉取），`tests/test_replacements.py` 新增 3 项（最多 3 个不同的合格选项且排除当前菜、已记录或过去的餐返回 409、选项与 replace-meal 结果一致），`tests/test_groceries.py`（8 项）。

2026-12-04：`python -m pytest -q` **200 passed**，`node --test tests/*.cjs` **13 passed**。用演示种子数据（真实菜谱目录）检查过：午餐、晚餐各返回 3 个选项；采购清单剩余 9 顿、49 行。全部测试使用临时 SQLite 和固定时钟，不调用模型。
