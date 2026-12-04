# v0 手机版交接说明（2026-12-03）

这个目录汇总手机版界面改造需要的三样东西：设计稿、PRD、接口约定。后端按接口约定补功能，前端按设计稿和同一份约定开发，两边并行，12/4 晚联调。

## 文档

| 内容 | 位置 | 说明 |
| --- | --- | --- |
| 设计稿 | [PantryPilot mobile app design](https://claude.ai/artifact/QwDpxKEMxzmVVas79bPQVs) | 5 个手机页面：Today、This week、Ask Avo、Me、Meal detail；含吉祥物 Avo 的各种状态 |
| PRD · Today 页面 | [PantryPilot PRD · Today 页面](https://claude.ai/artifact/3BYc59dmwyqHr4ydZ3NcN2) | 模块规则、10 种页面状态、需要新增的数据、验收标准、待确认问题 |
| 执行规划 | [饮食计划 Agent · 执行规划](https://claude.ai/artifact/9qJaHyj2CTv7MdphN54JSZ) | 产品功能 F1–F7、范围、时间线（部分内容早于以 pantry-pilot 为基础的决定，以本目录为准） |
| 接口约定 | [v0-api-contract.md](v0-api-contract.md) | **后端请先看这份**：新增字段、新增接口、请求和返回示例 |

> 设计稿和 PRD 是 Claude 上的页面，默认只有创建者能打开。如果打不开，请找范欣乐分享。

## 后端需要新增的功能（按优先级）

P0：

1. 档案新增 `training_days`、`training_targets`、`rest_targets`（缺省时沿用现有目标，旧数据不受影响）
2. `assess` 按当天类型取目标，`days` 每项返回 `day_type` 和所用目标
3. 计划新增 `week_start`，让"今天"能对应到计划里的某一天
4. 每日打卡：`POST /api/checkins`、`GET /api/checkins`，类型变化时生成 `day_adjust` 方案（只调当天未记录的餐）
5. 进食记录：`PUT /api/meal-logs`、`DELETE /api/meal-logs`（Full / 3/4 / 1/2 / 1/4，只能记录今天，不扣库存）
6. Today 聚合接口：`GET /api/today`（强烈建议）

P1：详情页改份数和换菜、换菜候选、Ask Avo 聊天、目标建议。

接口约定第 10 节列了 5 个需要后端确认的问题，请确认后回复，或直接在本分支修改这份约定。

## 前端计划

- 在现有 `static/` 的 HTML、CSS、JS 上改成手机版式，不引入框架、不改构建方式
- 所有请求集中在一个 API 模块里；后端接口完成前，先用符合约定的假数据
- 范围：Today、Week、Me 三页 + 餐食详情页的"记录份量" + Avo 动画为 P0；Ask Avo 聊天和可编辑方案卡片为 P1

## 范围提醒

- v0 只记录**计划内**的餐，不支持添加计划外的食物
- 训练强度、酸痛、精力 v0 只记录，不影响目标
- 不提供医疗建议；勾选健康风险项的档案不生成方案
