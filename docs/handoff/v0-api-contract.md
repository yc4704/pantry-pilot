# v0 手机版接口约定（草案）

> 状态：**草案，待后端确认**。日期：2026-12-03。
> 目的：前后端按同一份约定并行开发。前端先用符合本约定的假数据开发，后端完成后直接替换。
> 对应 PRD：Today 页面（链接见 [README](README.md)）。

## 0. 总原则

1. **只加不改**：现有接口和字段保持不变，新功能全部以新增字段、新增接口的方式加入。旧前端和现有测试不受影响。
2. **数字只由后端算**：前端不重新计算营养、花费、是否达标，只显示后端返回的值。
3. **先确认再写入**：任何会改变已保存计划的操作，都先生成方案（proposal），用户确认（approve）后才写入，沿用现有流程。
4. **严格模式不变**：`StrictModel` 仍然拒绝多余字段。前端在后端合并新字段之前，不会发送这些字段。
5. **星期编号**：沿用现有约定，`day` 取 1–7，**1 = 周一 … 7 = 周日**（需后端确认现有代码是否就是这个含义）。
6. **"今天"由前端传入**：所有涉及"今天"的接口都带 `date`（`YYYY-MM-DD`，设备本地日期），避免服务器时区和用户时区不一致。

---

## 1. 档案：训练日与两套目标（P0）

在 `Profile` 上新增 3 个**可选**字段：

| 字段 | 类型 | 默认 | 说明 |
| --- | --- | --- | --- |
| `training_days` | `list[int]`，每项 1–7，不重复 | `[]` | 每周的训练日，如 `[1, 3, 5, 6]` |
| `training_targets` | `DayTargets \| null` | `null` | 训练日目标 |
| `rest_targets` | `DayTargets \| null` | `null` | 休息日目标 |

```python
class DayTargets(StrictModel):
    kcal_min: float = Field(ge=500, le=5000)
    kcal_max: float = Field(ge=500, le=6000)
    protein_min: float = Field(ge=0, le=300)
    # 校验：kcal_min <= kcal_max
```

**兼容规则**

- `training_targets` 或 `rest_targets` 为空时，对应的日子沿用现有的 `kcal_min` / `kcal_max` / `protein_min`。所以老数据和老测试完全不受影响。
- 某天属于 `training_days` 用训练日目标，否则用休息日目标。
- **目标保持"范围"**（与现有数据结构一致）。前端显示时用范围中点作为"目标"，范围本身作为半圆的达标区间。

**示例**

```json
{
  "budget": 75,
  "kcal_min": 1800, "kcal_max": 2400, "protein_min": 80,
  "training_days": [1, 3, 5, 6],
  "training_targets": {"kcal_min": 2450, "kcal_max": 2750, "protein_min": 130},
  "rest_targets":     {"kcal_min": 2150, "kcal_max": 2450, "protein_min": 130},
  "allergens": ["peanut"]
}
```

---

## 2. `assess` 按当天类型对照目标（P0）

`assess(profile, meals, catalog, day_types=None)`：

- 每天按当天类型取对应的一套目标做热量和蛋白质校验。
- `day_types` 是可选的覆盖值（见第 4 节打卡），格式 `{"3": "rest"}`；没有覆盖时按 `training_days` 判断。

返回值中，`days` 的每一项**新增**以下字段（原有字段不变）：

```json
{
  "day": 3,
  "kcal": 2360.0, "protein_g": 135.6, "carbs_g": 341.0, "fat_g": 52.2,
  "day_type": "training",
  "day_type_source": "profile",
  "kcal_min": 2450, "kcal_max": 2750, "protein_min": 130
}
```

- `day_type`：`"training"` 或 `"rest"`
- `day_type_source`：`"profile"`（来自训练日设置）或 `"checkin"`（来自当天打卡）
- 违规信息的文案格式不变，例如 `Day 3: 2360 kcal outside 2450–2750.`

---

## 3. 计划的日期：`week_start`（P0）

现有计划只有 `day` 1–7，没有对应到具体日期，前端无法知道"今天"是计划里的哪一天。

- 在生成计划的请求（`AgentInput`、`PlanInput`）和保存的计划中**新增** `week_start`：`str`，`YYYY-MM-DD`，必须是周一。
- 可选字段。缺省时后端用"请求当天所在周的周一"补上。
- 某个日期对应的 `day` = 该日期与 `week_start` 相差的天数 + 1；不在 1–7 范围内，表示"这一周没有计划"。

---

## 4. 每日打卡（P0）

### `POST /api/checkins`

请求：

```json
{
  "date": "2026-12-03",
  "result": "rest",
  "intensity": null,
  "soreness": 3,
  "energy": 1
}
```

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `date` | `YYYY-MM-DD` | 必须是今天（前端传入的设备日期）；否则 409 |
| `result` | `"as_planned" \| "rest" \| "extra"` | 对应界面上的 As planned / Rest day / Extra lift |
| `intensity` | `"light" \| "moderate" \| "hard" \| null` | 只在训练时记录，v0 不影响目标 |
| `soreness`、`energy` | `1–3 \| null` | v0 只记录 |

返回：

```json
{
  "checkin": {"id": "c_8f2a", "date": "2026-12-03", "result": "rest", "intensity": null, "soreness": 3, "energy": 1},
  "day": 3,
  "planned_day_type": "training",
  "new_day_type": "rest",
  "proposal": { "...": "见下方 day_adjust 方案" }
}
```

**规则**

- 同一天只保留一条打卡，重复提交即覆盖（对应界面上的 Change）。
- `new_day_type` 与 `planned_day_type` 相同时（As planned，或休息日选 Rest、训练日选 Extra），`proposal` 为 `null`。
- 类型变化时，生成一个 `kind = "day_adjust"` 的方案：
  - 计划里**只有当天、且没有进食记录的餐**会被调整份数（复用 `repair_portions`，限定当天）；其他天和已记录的餐不变。
  - 方案中带上 `day_types` 覆盖值，如 `{"3": "rest"}`，并附带按新类型重新计算的 `assessment`。
  - 三餐都已记录时，不重排，`proposal` 为 `null`，但当天类型仍按打卡结果显示。
- 用户确认方案后，保存的计划带上 `day_types` 覆盖值；用户取消时，计划不变，但打卡记录仍在，Today 页按新类型显示目标。

**需要后端决定**：现在 `approve` 要求整份计划 `passed` 才能保存。`day_adjust` 方案建议**只要求被调整的那一天不比调整前更差**即可确认，否则一周里任何一天原本就有问题时，打卡调整永远存不下来。

### `GET /api/checkins?date=2026-12-03`

返回当天的打卡记录，没有则返回 `null`。

---

## 5. 进食记录（P0）

### `PUT /api/meal-logs`

记录或更新某一餐吃了多少（同一天同一餐次只有一条，重复提交即覆盖）。

```json
{"date": "2026-12-03", "meal": "breakfast", "portion": 1}
```

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `date` | `YYYY-MM-DD` | 必须是今天；否则 409（过了当天锁定） |
| `meal` | `"breakfast" \| "lunch" \| "dinner"` | |
| `portion` | `1 \| 0.75 \| 0.5 \| 0.25` | 相对**计划份数**的比例（Full / 3/4 / 1/2 / 1/4） |

返回：

```json
{
  "id": "m_31c0",
  "date": "2026-12-03",
  "meal": "breakfast",
  "portion": 1,
  "recipe_id": "medlineplus:oatmeal-pecan-waffles-or-pancakes",
  "planned_servings": 2,
  "eaten": {"kcal": 680.0, "protein_g": 28.0, "carbs_g": 100.0, "fat_g": 22.0},
  "plan_version": 4,
  "logged_at": "2026-12-03T08:12:30"
}
```

**规则**

- 记录时保存当时的 `recipe_id`、`planned_servings` 和算好的 `eaten`（快照）。之后计划变了，已记录的数字也不变。
- 当天没有已确认计划时返回 409。
- **不扣减库存**，与现有计划逻辑一致。

### `DELETE /api/meal-logs?date=2026-12-03&meal=breakfast`

清除记录（对应界面上的 Undo 和 Not eaten yet）。只能清除今天的记录。

---

## 6. Today 页聚合接口（P0，强烈建议）

### `GET /api/today?date=2026-12-03`

把 Today 页需要的数据一次返回，前端不用自己拼接计划、打卡和进食记录，也不用自己算任何数字。

```json
{
  "date": "2026-12-03",
  "plan_status": "approved",
  "plan_version": 4,
  "week_start": "2026-12-01",
  "day": 3,
  "day_type": "training",
  "day_type_source": "profile",
  "targets": {"kcal_min": 2450, "kcal_max": 2750, "protein_min": 130},
  "planned": {"kcal": 2360.0, "protein_g": 135.6, "carbs_g": 341.0, "fat_g": 52.2},
  "eaten":   {"kcal": 680.0,  "protein_g": 28.0,  "carbs_g": 100.0, "fat_g": 22.0},
  "meals": [
    {
      "meal": "breakfast",
      "recipe_id": "medlineplus:oatmeal-pecan-waffles-or-pancakes",
      "title": "Oatmeal Pecan Waffles (or Pancakes)",
      "servings": 2,
      "planned": {"kcal": 680.0, "protein_g": 28.0, "carbs_g": 100.0, "fat_g": 22.0},
      "log": {"id": "m_31c0", "portion": 1, "logged_at": "2026-12-03T08:12:30"},
      "eaten": {"kcal": 680.0, "protein_g": 28.0, "carbs_g": 100.0, "fat_g": 22.0}
    },
    {
      "meal": "lunch",
      "recipe_id": "salsa-chicken-rice",
      "title": "Salsa chicken rice plate",
      "servings": 1.5,
      "planned": {"kcal": 817.5, "protein_g": 58.1, "carbs_g": 114.6, "fat_g": 11.6},
      "log": null,
      "eaten": null
    }
  ],
  "violations": [],
  "checkin": null,
  "editable": true
}
```

| 字段 | 说明 |
| --- | --- |
| `plan_status` | `"none"`（本周无计划）、`"draft"`（只有草稿）、`"approved"`（有已确认计划）。对应 PRD 第 4 节的状态 5 和状态 7 |
| `day_type_source` | 有当天打卡时为 `"checkin"` |
| `targets` | 当天类型对应的一套目标 |
| `planned` / `eaten` | 当天计划总量 / 已吃总量 |
| `violations` | 只包含当天的违规项，供 Avo 担心状态和提示文案使用 |
| `editable` | 是否还能记录和修改（`date` 为今天时为 `true`） |

`plan_status` 为 `"none"` 时，只返回 `date`、`plan_status`、`day_type`（按 `training_days` 推算），其余为 `null`。

> 碳水和脂肪：现在档案里没有碳水、脂肪目标，`targets` 里不返回。前端营养素进度条对碳水和脂肪只显示"已吃 / 计划"，不显示目标（设计稿里的 350 g、80 g 是示例）。是否增加这两项目标，留到 v1。

---

## 7. 现有接口（不变）

| 接口 | 新前端的用途 |
| --- | --- |
| `GET /api/catalog` | 菜名、单份营养、做法、过敏原（菜谱详情页） |
| `GET /api/model-status` · `GET /api/vision-status` | 判断 AI 和拍照识别是否可用（模型离线状态） |
| `POST /api/proposals` | 生成本周计划（新增可选 `week_start`） |
| `POST /api/proposals/manual` · `POST /api/assess` | 手动编辑后检查 |
| `GET /api/proposals/{id}` · `POST /api/proposals/{id}/approve` | 查看、确认方案（新增 `kind = "day_adjust"` 的处理） |
| `GET /api/plans/latest` | Week 页 |
| `POST /api/pantry/recognize` | 拍冰箱识别（P1） |
| `POST /api/interpret` | 自然语言提取偏好 |

方案对象**新增**一个字段 `kind`：`"week_plan"`（默认，现有方案都是这种）或 `"day_adjust"`。

---

## 8. P1 接口（有余力再做，先占位）

| 接口 | 用途 |
| --- | --- |
| `POST /api/proposals/meal-edit` | 详情页改份数或换菜：`{date, meal, recipe_id, servings}` → `kind = "meal_edit"` 的方案，只改这一餐，重新校验当天 |
| `GET /api/swap-options?date=&meal=` | 换菜候选：返回 2–3 个符合限制的菜和建议份数，各带热量、蛋白质，以及换完后当天的汇总 |
| `POST /api/chat` | Ask Avo：`{message}` → `{reply, proposal?}`；方案卡片里每一项可编辑 |
| `GET /api/targets/suggest` | 根据身高、体重、年龄、性别、目标和训练日，给出两套目标的建议值（用户确认后才写入档案） |

---

## 9. 错误码

沿用现有约定：

| 状态码 | 含义 |
| --- | --- |
| 404 | 方案或记录不存在 |
| 409 | 冲突：日期不是今天（已锁定）、当天没有已确认计划、计划已被更新 |
| 422 | 请求参数不合法，或方案仍有未满足项无法确认 |
| 503 | 模型或视觉服务不可用 |

返回体统一为 `{"detail": "人能读懂的原因"}`，前端直接显示。

---

## 10. 待后端确认

1. `day` 1–7 是否确定为周一到周日？
2. 目标保持范围（`kcal_min` / `kcal_max`），前端显示中点：是否同意？
3. `day_adjust` 方案的确认条件（第 4 节）：只看被调整的那一天，是否同意？
4. 是否提供 `GET /api/today` 聚合接口？不提供的话，前端需要自己拼接计划、打卡和进食记录，出错风险更高。
5. 打卡和进食记录是存在现有的 SQLite（新增两张表），还是放进计划的 payload 里？建议新增两张表：`checkins(date PRIMARY KEY, payload)`、`meal_logs(date, meal, payload, PRIMARY KEY(date, meal))`。
