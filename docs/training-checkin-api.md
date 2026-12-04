# 训练打卡与当日调整接口

2026-12-04 更新：份量调整失败时联合搜索当天未打卡的多个餐位，使用完整的合格菜谱池，不再仅尝试六个候选和单道替换。总组合上限仍为 12,000。已打卡餐、其他日期、原目标与用户确认流程不变。成功换菜的 `search.strategy` 保持 `catalog_replacement`，另附 `joint_remaining_meals: true`。见 [原高目标回归结果](search-and-fitness-verification.md)。

后续更新：已增加份量调整失败后的库内换菜补救、独立档案/库存、按周查询和 Ask Avo。最新边界见 [backend-workflows-api.md](backend-workflows-api.md)。下文原版“不换菜”和“过去营养偏差阻止确认”等描述已被该说明取代；首次验证结果保留作历史记录。

分支：`feature/mobile-today-backend`。这是第一批日期/进食记录接口的增量扩展，沿用 FastAPI、SQLite、现有菜谱库。不新增外部数据，不调用 GLM 调整饮食，不自动推断医学/营养目标，不包含新前端页面。

## 1. 用户确认两套目标

在原 profile 内可选增加：

```json
{
  "training_days": [1, 3, 5],
  "training_targets": {"kcal_min": 1800, "kcal_max": 2400, "protein_min": 80},
  "rest_targets": {"kcal_min": 1600, "kcal_max": 2100, "protein_min": 70}
}
```

以上数字仅为接口测试例子。必须由用户设置/确认，不能把例子作为自动推荐。training_days 1=周一、7=周日，不可重复。两套目标任一为空时，该类型沿用原 kcal_min/kcal_max/protein_min。旧 profile 默认无训练日且使用原每日目标，计算结果保持兼容。

这些字段随 profile 传给现有 `/api/proposals` 或 `/api/proposals/manual` 并经原确认流程保存；本批不增加独立 profile 接口。生成提示、份量修复、整周搜索、质量校验与独立规划评估均按每天的目标处理。评估脚本 `score/practical_score` 的可选 day_types 参数只评估计划本身；实际已吃投影通过本批接口测试验证。

## 2. 打卡

`POST /api/checkins`：

```json
{
  "date": "2026-12-03",
  "timezone": "America/New_York",
  "plan_version": 1,
  "result": "rest",
  "intensity": null,
  "soreness": 2,
  "energy": 2
}
```

- date 必须是选定时区的今天；plan_version 从 Today 获取，必须匹配该周已确认计划。没有计划时 409。
- result：as_planned=档案原定安排；rest=休息；extra=训练。as_planned 可以撤回之前 rest 的意图，并提出恢复训练日目标的调整。
- intensity：light/moderate/hard/null，仅训练时可填；休息日必须 null。soreness/energy 为 1–3 或 null。它们只记录，不影响目标。
- 同日期再次提交替换原打卡，并使旧的未确认调整方案失效。

响应包含 checkin、day、planned_day_type（档案安排）、approved_day_type（已确认餐单类型）、new_day_type、reason、proposal。

- 新类型与已确认类型相同：reason=unchanged_day_type，proposal=null。仅记录，不自动补偿少吃的餐。
- 三餐都已记录：reason=all_meals_logged，proposal=null，Today 仍显示新目标及差距。
- 其他类型变化：reason=review_adjustment，返回 kind=day_adjust 的方案，可能通过，也可能 needs_changes。

`GET /api/checkins?date=2026-12-03&timezone=America%2FNew_York` 返回当天记录或 null，允许查历史；省略 date 为当地今天。

## 3. 调整依据与边界

只调整当天未记录餐食的份数，不换菜，不动其他日期，不改已吃快照。按目录审核过的份量范围，以 0.25 份为步长搜索；在通过方案中优先少改餐、少改份量。最多搜索三餐各 16 档的组合，失败是“未找到符合限制的方案”，不是证明任何饮食都无解。

当前日目标比较的是：已记录餐的实际营养 + 未记录餐的新计划营养。整周核验也使用同一周已有进食快照，不把前一天已吃一半恢复成完整份量。已吃的餐不会被新目标的单餐能量分配规则重新要求调整；食材限制、份量来源、未记录餐的能量分配、重复规则及预算仍被检查。

采购计算保留已记录餐原计划的食材数量，不因为只吃一半就假设没采购另一半，也不自动扣库存或退钱。价格仍为课堂情景价/用户报价，非真实商店结算。

当前实现保守地保留整周检查：其他日期存在未满足项时也可能阻止确认；用具体 violations 告诉用户原因，不偷偷更改其他日期或放宽目标。

## 4. 用户确认

方案包含：

- changes：每项 meal/recipe_id/before/after。
- eaten、projected：已吃汇总、调整后的已吃加剩余汇总。
- before_assessment、assessment：调整前后检查，包含采购清单和预算。
- day_types：该周已确认覆盖值加本次新类型；profile 中原定训练安排不变。
- source_plan_version、activity_revision：后端检查状态是否已过期，前端不自行修改。

继续使用 `POST /api/proposals/{id}/approve`，请求 `{"confirm":true}`。只有检查通过且状态仍然匹配才能保存。确认时在同一 SQLite 写事务中重新检查计划版本、进食/打卡 revision、当地今天和当前目录规则。

任何新增/修改/撤销进食记录、重新打卡或其他计划确认，均可能使旧方案返回 409。前端应刷新 Today 并重新打卡获取方案；不应自动重试确认旧方案。全局 activity revision 会保守地连带使其他日期的待确认调整失效。

取消即不调用 approve：打卡仍保留，已保存菜单不变。没有额外的“取消打卡”接口；改回原安排用 as_planned。失败方案返回 needs_changes 并在 approve 时返回 422。成功确认可重试且不重复创建版本。

## 5. Today 与周餐单显示

`GET /api/today` 新增/启用：

- day_type：training/rest；day_type_source：profile/checkin/approved_override。
- checkin：实际打卡记录。
- targets：当天有效目标（打卡优先，取消调整不会取消目标变化）。
- planned：当前已保存菜单的完整计划营养。
- eaten：实际已吃快照之和。
- projected：实际已吃 + 未记录餐的当前计划营养。violations 针对此投影，不把 planned 当 eaten。

无计划时 day_type/targets 仍为空，避免凭空构造用户档案。`/api/plans/latest` 的 assessment 按**已批准的目标覆盖值 + 当前进食记录**重算；尚未确认的打卡目标由 Today 展示。因此在打卡后、批准前，两者目标可能不同，这是待确认状态而不是偷偷修改周计划。

对于 day_adjust 的 latest 返回，顶层 eaten/projected 同步刷新该调整日期的当前值，approval_snapshot 保留获批时这两个数字。只读返回不改写数据库历史。`GET /api/proposals/{id}` 仍是生成时快照，不能将其 passed 视为确认一定成功。

旧桌面页面会保留移动版加载的 training_days/targets 和 day_types；它没有新增打卡按钮，完整交互需要组员的新页面连接上述接口。

## 6. 错误与验证

422：无效目标范围、重复/无效训练日、非法打卡值、休息日填写训练强度、方案未通过检查。
409：非今天、无该周计划、过期版本、生成后记录变更、调整跨天后才确认。

固定测试覆盖目标回退、模型输入、份量/整周搜索、已吃锁定、连续两天调整、批准前日志变化、撤销、打卡覆盖、重启、无法满足目标和新旧页面字段保留。

真实目录 HTTP 测试见 `scripts/check_training_checkin.py` 和 `artifacts/training-checkin-verification.json`。使用临时数据库和三个示例场景，无模型调用：一个有效份量调整、一个无需改份量的目标切换、一个无可行组合而正确拒绝确认的场景。不是代表性成功率，也不证明营养标签准确或餐食口味合适。

本次回归结果：144 项 Python 测试和 7 项 JavaScript 状态测试通过。独立复核发现的跨日已吃记录和 latest 展示陈旧问题已修复并增加回归用例。
