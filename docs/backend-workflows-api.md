# 可复用后端接口：档案、库存、周计划、换餐和 Ask Avo

2026-12-04 更新：记餐现在会扣库存，并新增换餐选项和剩余周采购清单接口，见 [kitchen-swap-api.md](kitchen-swap-api.md)。下文中“记录不扣库存”“不自动扣除已吃食材”的描述已被取代。

分支 `feature/mobile-today-backend`；增量扩展原有 FastAPI + SQLite。前端可更换布局或框架，仍使用这些 JSON 接口。未合并 main，未替换当前运行容器。单用户本地原型；不含多人登录、自动计算健康目标、真实零售价和库外生成菜谱。

## 1. 独立档案和库存

`GET /api/profile` → `{version, source, profile}`。未独立保存时 version=0，source 为 latest_plan（以最新餐单档案作初始值）或 default；默认值只是表单起点，需要用户确认。已保存后 source=saved，独立持久化，不随新餐单自动覆盖。

`PUT /api/profile`：

```json
{"version":0,"profile":{"budget":75,"kcal_min":1800,"kcal_max":2400,"protein_min":80,"pantry":[],"training_days":[1,3,5]}}
```

profile 沿用原 Profile，包含目标、时间、偏好、限制、prices、pantry 和两套训练/休息目标。PUT 是**整份替换**，前端应先 GET、保留没有编辑的字段。返回 version 增加 1。保存目标不会自动修改已确认餐单。

`GET /api/pantry` → `{version,source,items}`。

`PUT /api/pantry`：`{"version":1,"items":[{"ingredient_id":"...","quantity":500,"unit":"g"}]}`。只替换库存总量，保留其他档案字段。食材 ID、单位必须与 `/api/catalog` 一致；重复食材、未知食材和单位错误返回 422。不是增量入库，不自动扣除已吃食材。照片识别后的结果必须经用户确认才能调用此接口。

档案和库存共享版本；过期保存返回 409，需要刷新后重新确认。初次 version=0 的 latest_plan 来源只作为迁移初始值，首次保存前建议刷新一次。生成新餐单：先 GET profile，把确认后的 `profile` 传入原 `/api/proposals`；后端不隐式把新档案套到旧计划。现有计划内的 profile 是当时快照，换餐使用该快照。

## 2. 指定周餐单

`GET /api/plans/week?week_start=2026-11-30&timezone=America%2FNew_York`

返回 `{week_start,status,plan,logs,draft_id}`。week_start 必须是周一；status=approved/draft/none。plan 为该周最新批准版本，缺失时为 null，绝不返回其他周。logs 是同周实际进食快照。assessment 按当前日志重算。现有 `/api/plans/latest` 保留，周切换页面应使用 week 接口。

## 3. 单餐替换

`POST /api/proposals/replace-meal`：

```json
{"date":"2026-12-03","meal":"dinner","plan_version":1,"timezone":"America/New_York"}
```

可选 `recipe_id` 指定库内菜谱；不填则搜索替代菜。可选 week_start 必须与 date 所在周一致。只改当天选中的一个未记录餐次，其他餐次完全保留；允许今天或未来，不允许过去日期。使用已确认餐单时区；未知菜谱返回 422，已吃餐次/旧版本/时区不一致返回 409。

返回标准 proposal，额外字段：kind=meal_replace、replacement_found、changes、before_assessment、assessment、search。changes 每项包含 day、meal、recipe_id（原菜）、new_recipe_id、before/after（份数）。最多检查排名前 24 道替代菜，各自在审核过的 0.25 份档位内搜索；检查每日营养、食材限制、烹饪时间、预算及重复规则。不是全库最优解保证。

找到方案后仍须 `POST /api/proposals/{id}/approve`，请求 `{"confirm":true}`。未找到时 replacement_found=false、status=needs_changes，餐单保持原状；即使原餐单本身合格，也不能把“未找到替代菜”的方案当作成功换餐保存。

方案生成后，进食、打卡、档案/库存或其他获批计划发生变化，可能使待确认方案过期，返回 409。确认前会在事务内再次校验；跨天后已变成过去日期的换餐也拒绝。

## 4. 通用保护和训练补救

所有已有计划的保存路径（手动、整周生成、训练调整、单餐替换）都检查已吃和过去餐次不能被改写。纠正错误打卡，应先显式撤销当天进食记录，再调整餐次。保留现有日期、时区和已批准训练/休息覆盖值；只有训练调整可改变指定当天类型。

本次修改不删除旧进食快照。过去日期的热量/蛋白质偏差作为 `assessment.historical_deviations` 展示，不再阻止今天合理的调整；当前/未来营养及其他限制仍检查。它不是“过去吃得达标”的声明。Today 仍展示当天实际差距。

训练打卡先尝试原菜谱调份量；失败后联合搜索当天未打卡餐次的菜谱与份量，候选来自完整的合格库，整个搜索仍最多 12,000 个组合。已记录餐食和其他日期不变。`search.strategy`=portions/catalog_replacement/bounded_catalog_search；最后一个表示未找到可通过方案，联合换餐另附 `joint_remaining_meals: true`。菜谱来自已核实库，过程不调用 GLM，不编造营养。见 [高目标验证](search-and-fitness-verification.md)。

历史价格仍为情景价或用户报价。采购计算不因为进食记录只吃了一半而假设退回食材。照片不用于猜测重量。

## 5. Ask Avo 聊天

`POST /api/chat` 首轮：

```json
{"text":"我想换一道菜","version":0,"timezone":"America/New_York"}
```

后续：`{"conversation_id":"返回的ID","version":1,"text":"晚餐"}`。

可选 date 指定当前页面日期；默认当地今天。返回 conversation_id、version、action、text、context（Today 结构）、proposal、requires_confirmation、model。action=summary/replace/clarify。模糊意图先澄清；不支持的操作说明边界。聊天仅提出方案，没有批准工具。页面展示 changes/assessment 后，再由用户点击调用原 approve 接口。

`GET /api/chat/{conversation_id}` 恢复会话：最近消息、选择日期、版本、上一次方案 ID。只保留最近 12 条消息，模型最多读取前 8 条上下文；不是无限记忆。每轮最多一次意图模型调用、一次换餐工具操作。实际今天与选择日期分别传给模型，隔天恢复会话不会把昨天当今天。

GLM 只识别意图，返回必须符合 ChatIntent。所有数值和方案由后端计算；无效输出或模型故障返回 503，未知菜谱/无效请求返回 422。并发修改会话或用户状态返回 409。聊天状态与关联方案在同一事务内提交，失败不会留下半完成草稿。返回文本目前是固定英文说明；前端可以根据 action/code 使用自己的中文文案。

第一版支持查询已有餐单、澄清后单餐替换。不支持自由营养问诊、通过聊天修改目标、自动批准或库外菜谱。整周生成和需求解析继续使用现有 `/api/interpret`、`/api/proposals`，页面可提供明确按钮；后续可以给聊天增加这些工具，而无需重写现有保存逻辑。

## 6. 对接顺序和验证

Me → profile；食材页面 → pantry；Week → plans/week；Today → today/meal-logs/checkins；换餐按钮 → replace-meal；Ask Avo → chat；方案卡片 → approve。前端先做好加载、空数据、待确认、422 和 409 刷新提示。不要把请求成功误认为餐单已经保存。

自动化用例见 test_resources、test_replacements、test_training_fallback、test_chat，以及原有回归。真实菜谱流程脚本为 `scripts/check_backend_workflows.py`；默认模拟意图模型，`--live-glm` 使用已配置智谱文字 API。两种结果分别保存，不能把模拟测试当作模型能力测评。所有流程测试使用临时数据库，不改变运行中的真实计划。

本批结果：161 项 Python、7 项 JavaScript 测试通过；独立复核发现的日期跨天及并发草稿问题已修复。真实目录换餐流程通过。真实 GLM 第一次测试完成澄清后限流，第二次测试超时，两次都没有修改已批准餐单；因此**不能宣称真实 GLM 三轮流程已验证成功**。证据见 `artifacts/backend-workflows-live-glm-first-attempt.json`、`artifacts/backend-workflows-live-glm.json`。待服务恢复后可重跑同一脚本，无需重写业务接口。
