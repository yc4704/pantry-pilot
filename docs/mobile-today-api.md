# 手机版第一批可用接口

2026-12-04 更新：记餐现在会扣库存，并新增换餐选项和剩余周采购清单接口，见 [kitchen-swap-api.md](kitchen-swap-api.md)。下文中“记录不扣库存”“不自动扣除已吃食材”的描述已被取代。

后续更新：独立档案、库存、指定周查询、单餐替换和聊天已实现，见 [backend-workflows-api.md](backend-workflows-api.md)。下文保留第一批接口说明，未实现清单是历史状态。

更新：训练打卡及两套目标已补充，最新字段和流程见 [training-checkin-api.md](training-checkin-api.md)。下文保留第一批对接说明；其中 day_type/checkin 为空及训练接口尚未实现的描述已被新说明取代。

实现分支：`feature/mobile-today-backend`。保留现有网页和接口。本批没有实现训练打卡、两套目标、独立档案保存、Ask Avo 聊天，也没有改动菜谱数据。

## 前端最短接法

使用同源 `/api/...`，不要把模型密钥放到前端。每个开发者使用自己的 `.env` 和本地 SQLite；当前仍为单用户应用。

```js
const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone;
const query = new URLSearchParams({timezone});
const today = await fetch(`/api/today?${query}`).then(r => r.json());
// 实际页面须先检查 HTTP 状态、plan_status 和 editable。
// 用户点击“早餐吃了一半”：
const response = await fetch('/api/meal-logs', {
  method: 'PUT',
  headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({
    date: today.date, timezone, meal: 'breakfast',
    portion: 0.5, plan_version: today.plan_version
  })
});
// 成功后重新 GET Today；409 时刷新，并让用户确认正在记录哪一餐。
```

在项目目录安装更新后的 `requirements.txt`；Windows 需要新增的 `tzdata`。Docker 用户重新构建自己的 app 镜像。此分支不会自动更新别人正在运行的容器。

## 日期和计划

`POST /api/proposals` 与 `POST /api/proposals/manual` 新增可选字段：

```json
{"week_start": "2026-11-30", "timezone": "America/New_York"}
```

保留原有 profile / meals / mode 字段，不要用上面的片段代替完整请求。week_start 必须是周一；day=1..7 对应周一到周日。省略周起点则按后端时钟及选定时区取本周一；省略 timezone 则使用 `APP_TIMEZONE`，默认 `America/New_York`。生成/保存结果包括 week_start、timezone 和 kind=week_plan。

手动修改已有方案时必须保留它的 week_start/timezone；清空方案引用不应清空正在编辑的日期。原网页已补上此兼容逻辑，并显示 Week of 日期。新建 starter 或新 AI 生成使用新周默认值。

历史无日期计划不会自动改写：`/api/plans/latest` 仍返回原数据；Today 返回 undated（当目标周无计划/草稿且最新已确认计划无日期时）。需用户明确检查一个带日期的新方案并确认。新周确认后，旧周仍可通过 Today 的日期查询；latest 仍表示全局最新计划。

## GET /api/today

可选 query：`date=YYYY-MM-DD`、`timezone=IANA时区`。不传 date 就返回该时区今天。

- `plan_status`: `none`、`draft`、`undated`、`approved`。
- `date`、`timezone`、`week_start`、`day`: 查询日期及其周信息。
- `plan_version`: 对应周的最新已确认版本；日志写入必须带这个值，不是 `/plans/latest` 的任意周版本。
- `proposal_id`: 无已确认计划而有该周草稿时提供。
- `targets`: kcal_min / kcal_max / kcal_display（区间中点）/ protein_min。中点仅供展示，不是另一项强制目标。
- `planned`、`eaten`: 当天四项营养 kcal / protein_g / carbs_g / fat_g。
- `meals`: 三餐，包含 recipe_id / title / servings / planned / log / eaten。log 是完整历史快照，可能对应后来被换掉的菜；若不同，请显示“记录的是：log.title”。
- 未记录的单餐 `log` 和 `eaten` 为 null；全天已吃汇总为零。不应将未记录显示为确认没吃。
- `violations`: 当天检查问题；`plan_violations`: 全周预算等无 day 的问题，前端也应显示。
- `editable`: 有已确认计划且查询日期是今天。approved 表示确实保存过，不表示更新后的目录/价格下仍然通过所有检查。
- `day_type`、`day_type_source`、`checkin`: 本批均为 null，不显示虚构的训练状态。

无已确认计划时 targets/planned/eaten 为 null、meals 为空、editable=false。draft 不允许记餐。碳水/脂肪可比较已吃与计划，没有目标值。营养沿用来源标签/估算，价格仍为情景单价或用户报价。

## PUT /api/meal-logs

```json
{"date":"2026-12-03","timezone":"America/New_York","meal":"breakfast","portion":0.5,"plan_version":1}
```

meal 为 breakfast/lunch/dinner；portion 只能是 0.25/0.5/0.75/1，相对于计划份数。日期必须是选定时区的今天，版本必须匹配该周当前计划。选择时区是单用户的时间设置，不构成身份认证。

返回快照字段：id、date、meal、recipe_id、title、planned_servings、planned、portion、eaten、plan_version、timezone、logged_at（带 UTC 时区）。

同日同餐更新比例时仍基于原记录的菜、份数和营养。即使当前计划变了，也不重新解释已经吃过的食物；用新 Today 的 plan_version 提交，返回记录的 plan_version 仍是原快照版本。若确实要记录替换后的菜，先撤销旧记录，再重新记录。记录不扣库存，不修改餐单，不调用 LLM。

## 查询和撤销

- `GET /api/meal-logs?date=2026-12-03&timezone=America%2FNew_York` 返回数组；允许读历史，没有记录则 `[]`。不传 date 默认今天。
- `DELETE /api/meal-logs?date=2026-12-03&meal=breakfast&plan_version=1&timezone=America%2FNew_York` 仅允许今天且版本一致；重复撤销成功。返回 `{deleted:true,date,meal}`。
- 数据保存在现有 STATE_DB 的新增 meal_logs 表，按 date/meal 唯一。新建表不会删除旧 plans/proposals。

## 错误和与原草案的区别

- 422：参数、日期、时区或比例不合法。FastAPI 验证 detail 可能是数组，也可能是字符串；沿用原错误格式。
- 409：不是今天、没有该周已确认计划、版本过期、计划菜谱已不可用。
- `plan_version` 是写入/撤销必填；原草案未包含，前端需要补上。
- 支持 `undated` 状态；没有伪造 training/rest。
- 2026-12-03 是周四，应对应 week_start=2026-11-30、day=4。
- 暂无 /api/checkins、/api/chat、/api/targets/suggest、独立 profile 接口；不要发送 training_days/training_targets/rest_targets，StrictModel 仍拒绝未实现字段。

## 验证说明

测试使用临时 SQLite 和固定时钟，不修改真实计划，不调用付费模型。覆盖旧请求兼容、历史无日期计划、跨午夜/夏令时、比例校验、快照持久化、跨周查找、过期版本、撤销重记、全周预算问题，以及旧页面编辑时日期不丢失。

2026-12-03 本分支验证：`python -m pytest -q` 为 **129 passed**；`node --test tests/plan_calendar.test.cjs tests/photo_review.test.cjs` 为 **5 passed**。保留一个上游 Starlette/AnyIO 弃用警告。独立静态审查发现的旧页面跨周编辑问题已修复并复核。尚未与组员实际新页面联调，也没有更新运行中的 Docker 容器。
