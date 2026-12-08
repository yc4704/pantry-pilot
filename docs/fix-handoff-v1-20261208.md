# PantryPilot v1 待修问题交接（2026-12-08）

给接手的开发者或 AI 代理（例如 Antigravity）。先读完“规则”再动代码。

## 0. 当前代码状态
- 分支：`eval/v1`。HEAD = `f101111`（不喜欢的食物修复）。
- **未提交的应用修复**（已真实验证，需要提交）：`app/extras.py`、`app/chat.py`、`tests/test_extras.py`——计划外食物数量解析（“a bag of”“两包”“1 medium …”）＋同一食物最多问 2 次“多少”。
- **未跟踪的测评文件**：`evaluation/v1/`、`artifacts/v1-*.json`、`docs/evaluation/`、`docs/evaluation-v1-20261208.md`、本文件、`evaluation/review_pack/` 的改动。按约定由 Xinyue 审阅报告后再提交。
- `.claude/launch.json` 是临时文件，不要提交。
- Render 从 `feature/v1` 部署：**推送 feature/v1 就会上线**。

## 1. 规则（必须遵守）
1. 不提交 `.env`；不在代码、日志、结果文件、截图、URL、提交信息中出现 ZHIPU/FDC 密钥或演示口令。FDC 密钥只放 `X-Api-Key` 头。
2. 每次真实模型（GLM 文本／视觉）或 USDA 调用前先问 Melody，说明调用次数；一次只跑一个。
3. 推送前先问；不自行合并 PR。
4. 测评口径：真实请求、确定性用例、人工项目分开计数；超时／429 记“未测”不算错；不同版本不相加；没收集的人工结果写“待人工”。
5. 浏览器检查用临时数据库，不碰真实数据。

## 2. 待修清单

### P1-A 估算因过敏原字段被整条丢弃（最高优先）
- 证据：`artifacts/v1-estimate-diagnostic-20261208.json`，4/4 被拒；`v1-chat-new-intents-20261208.json` 中 7 次估算被丢弃。
- 原因：`app/dishes.py:281` `LineEstimate.allergens: list[Allergen]`，`Allergen` 为严格 Literal（`app/schemas.py:8`）。模型常写 “tea”“sugar”“dairy”“nuts” 等，整条 JSON 校验失败。模型给的热量本身合理（45–65 kcal/100 g，350–500 g）。
- 修法：给 `allergens` 加 `field_validator(mode='before')`：小写、同义词映射（dairy/cheese/butter/cream→milk，nuts/almond/walnut/cashew→tree_nut，gluten/flour/bread→wheat，shrimp/crab/prawn/lobster→shellfish，soybean/tofu→soy，peanuts→peanut，eggs→egg），无法映射的词丢弃，去重。不要放宽到任意字符串。
- 验收：新增单元测试，用诊断文件里的 4 条原始回复构造输入，全部解析成功且 allergens 只含九类；`pytest` 全绿；（经同意后）重跑 §13.2 的 6 轮，拿到热量 ≥5/6。

### P1-B 估算回复截断或为空（model_invalid_output）
- 证据：`v1-chat-log-extra-20261208.json`（cookies 3 次、latte 1 次），`v1-chat-new-intents-20261208.json` 2 次；每次 34–65 秒。
- 可能原因：输出 token 上限不够或模型思考占满。先在 `GlmModel` 出错时把 `finish_reason` 与输出长度（不含内容中的个人数据）记到结果文件里确认。
- 修法候选：提高估算调用的 max_tokens；缩短 schema（只要求 per_100g_range、typical_grams、allergens）；失败重试 1 次。
- 验收：诊断中能看到 finish_reason；同一批 6 轮里无效输出 ≤1。

### P1-C ChatIntent 被判无效返回 503
- 证据：`v1-chat-log-extra-20261208.json`，EN/ZH 大杯拿铁 2 次；`app/chat.py:74`。原始回复没有保存，原因未知。
- 修法：出错时把模型原始输出（截断 2,000 字）写进服务端日志／测评结果（不写进用户可见内容），然后看是哪个字段不合 schema；视情况放宽或加 before-validator。
- 验收：复现后有原始输出；修复后“a grande latte”“一杯大杯拿铁”两轮不再 503。

### P1（待定）中文菜名匹配不到中文目录菜
- 证据：`v1-chat-custom-dish-20261208.json`、`v1-chat-new-intents-20261208.json`：“番茄炒蛋”没匹配“番茄炒蛋饭”，“西兰花炒牛肉”没匹配目录里的牛肉西兰花，3/3。
- 修法：`close_match` 对中文标题做子串／字符 n-gram 匹配（或用目录里的中文名字段），阈值单测覆盖。
- 验收：这 3 个中文名都先推荐目录菜；英文 20 个建议用例（`evaluation/v1/scan_suggest.py`）不回退。

### P2
1. 点名目录菜（“beef and broccoli”）被路由到换餐，只回 “No verified replacement…” 不说原因。验收：回复说明是超热量、超预算还是过敏/饮食冲突。
2. AI 估算可能没有范围（中文薯片 536=536）。验收：low<high，或强制 ±10%。
3. 静态文件没有 `Cache-Control`，更新后手机端仍用旧 app.js。验收：对 `/static` 加版本号或 `no-cache`。
4. 休息日下限有 6 例比 BMR 低 1.5–2 kcal（取整）。验收：`python -m evaluation.v1.targets_grid` 0 例低于 BMR。
5. 引导页手动 kcal 上限 6000（`static/mobile/onboarding.js:279,292`），服务端上限 5000。验收：两边一致为 5000。
6. 素食／纯素高蛋白菜谱不足（§8.5 5 次失败）。属于目录内容，不是代码 bug。

### P3
1. 解析器不认 “bag/包” 为容器，出现 “bag bag of potato chips”（`app/extras.py` `CONTAINERS`）。
2. 资料页 409 冲突后弹窗不关闭。
3. 用户答 “I don't know” 后，第二个问题与第一个一字不差，建议换说法。

### 需产品决定
- “可能含过敏原”在 My dishes 里可以取消勾选后保存（煎蛋、虾、花生酱、芝麻酱）。是否允许？若允许，保存前二次确认。

## 3. 怎么跑测试
```bash
/opt/anaconda3/bin/python -m pytest -q
/opt/anaconda3/bin/python -m evaluation.v1.<脚本名>      # 确定性脚本，见 evaluation/v1/README.md
/opt/anaconda3/bin/python -m evaluation.v1.build_report   # 重建 HTML 报告
```
真实模型脚本（`chat_new_intents`、`chat_live_runs`、`estimate_diagnostic`）有 `--dry-run`；不加时会真实调用，必须先问。结果文件已存在时脚本会拒绝重跑——新一轮请用新日期或新文件名，不要覆盖旧证据。

## 4. 修完之后
1. 跑全部单元测试和受影响的确定性脚本。
2. 经同意后重跑 §13.2 和 §12.8（各约 10–18 次请求），新结果另存文件。
3. 更新 `evaluation/v1/build_report.py` 中对应行，重建报告；旧结果保留，新旧版本分行写，不相加。
