# PantryPilot v1 完整接手文档（2026-12-08）

给接手的 AI 代理（Antigravity）。**Antigravity 负责后续全部工作**：修 bug、重跑测评、更新报告、推送、上线到 Render、更新 Render 部署文档。先读完第 0、1 节再动代码。

## 0. 当前状态（2026-12-08 交接时）

| 分支 | 提交 | 说明 |
|---|---|---|
| `origin/feature/v1` | `195c034` | **Render 线上正在跑的版本**。不含下面任何修复 |
| 本地 `feature/v1` | `eb8c578` | 比远端多 1 个提交（目标 422、换餐锁死两个 P1 修复），**未推送** |
| `eval/v1`（本地＝远端） | `b20f018` | 包含 eb8c578 ＋ `f101111` 不喜欢的食物修复 ＋ `8c1e691` 计划外食物“问多少”修复 ＋ 全部测评文件 |

- 工作区干净；只有 `.claude/`（Claude Code 的临时启动配置）未跟踪，不要提交。
- Render 服务 `pantry-pilot-demo` 从 **`feature/v1`** 自动部署：**推送 feature/v1 = 上线**。推送 `eval/v1` 不会上线。
- Python 用 `/opt/anaconda3/bin/python`；`pytest` 当前 400 个全部通过；没有 node 测试。
- 密钥在本机 `.env`（已被 gitignore）：`ZHIPU_API_KEY`、`FDC_API_KEY`。Render 上的密钥由 Melody 自己在 Render 网页里填。

## 1. 规则（必须遵守）
1. 不提交 `.env`；不在代码、日志、结果文件、截图、URL、提交信息、聊天回复中出现 ZHIPU/FDC 密钥或演示口令。FDC 密钥只放 `X-Api-Key` 头。检查密钥只确认“存在”，不打印值。
2. 每次真实模型（GLM 文本／视觉）或 USDA 调用前，先告诉 Melody 调用次数并等同意；一次只跑一个脚本。
3. 推送：`eval/v1` 或新的修复分支可以在测试全绿后推送，推送前在对话里说一声。**推送 `feature/v1`（会上线）前必须得到 Melody 明确同意。** 不 force-push，不自行合并 PR，不改 `main`。
4. 测评口径：真实请求、确定性用例、人工项目分开计数；超时／429 记“未测”不算错；不同版本不相加；没收集的人工结果写“待人工”；旧结果文件不覆盖。
5. 浏览器检查用临时数据库，不碰真实数据。
6. Render：不新建／删除服务，不改套餐（Free），保持单实例单 worker；只有 Melody 能在 Render 网页操作和填密钥。

## 2. 待修清单

### P1-A 估算因过敏原字段被整条丢弃（最高优先）
- 状态：已提交本地修复 · `e921619`。历史回复离线重放 4/4 解析通过，§13.2 批次只在 2/6 用例拿到热量，综合验收未达标（S35）。
- 证据：`artifacts/v1-estimate-diagnostic-20261208.json`，4/4 被拒；`v1-chat-new-intents-20261208.json` 中 7 次估算被丢弃。
- 原因：`app/dishes.py:281` `LineEstimate.allergens: list[Allergen]`，`Allergen` 为严格 Literal（`app/schemas.py:8`）。模型常写 “tea”“sugar”“dairy”“nuts” 等，整条 JSON 校验失败。模型给的热量本身合理（45–65 kcal/100 g，350–500 g）。
- 修法：给 `allergens` 加 `field_validator(mode='before')`：小写、同义词映射（dairy/cheese/butter/cream→milk，nuts/almond/walnut/cashew→tree_nut，gluten/flour/bread→wheat，shrimp/crab/prawn/lobster→shellfish，soybean/tofu→soy，peanuts→peanut，eggs→egg），无法映射的词丢弃，去重。不要放宽到任意字符串。
- 验收：新增单元测试，用诊断文件里的 4 条原始回复构造输入，全部解析成功且 allergens 只含九类；`pytest` 全绿；（经同意后）重跑 §13.2 的 6 轮，拿到热量 ≥5/6。

### P1-B 估算回复截断或为空（model_invalid_output）
- 状态：真实验收未通过，尾部解析补丁待真实复测。紧凑请求提交 `18d7269` 在 S53 消除了本批次的长度截断，但 11 条估算响应都附带完整或不完整的结束标记，全部被当版拒收。补丁 `216b9f3` 只清理已知尾部标记，历史响应离线重放 11/11 可解析。S53 的热量仍是 0/6，旧证据保留。第一次缓解 `795aaf5` 与计数修复 `5c89fe0` 可追溯。
- 证据：`v1-chat-log-extra-20261208.json`（cookies 3 次、latte 1 次），`v1-chat-new-intents-20261208.json` 2 次；每次 34–65 秒。
- 可能原因：输出 token 上限不够或模型思考占满。先在 `GlmModel` 出错时把 `finish_reason` 与输出长度（不含内容中的个人数据）记到结果文件里确认。
- 修法候选：提高估算调用的 max_tokens；缩短 schema（只要求 per_100g_range、typical_grams、allergens）；失败重试 1 次。
- 验收：诊断中能看到 finish_reason；同一批 6 轮里无效输出 ≤1。

### P1-C ChatIntent 被判无效返回 503
- 状态：定向真实验收通过 · 修复 `12dafc3`，测评脚本 `c4d6073`。S45 用 4 次真实意图请求覆盖英文首轮和中文第三轮，2/2 用例通过，所有响应均为 200 和 `log_extra`，无业务写入。估算使用模拟，无法据此判断真实热量生成。S35 仍保留英文拿铁进入澄清、估算超时前累计 3 问的全链路结果。
- 证据：`v1-chat-log-extra-20261208.json`，EN/ZH 大杯拿铁 2 次；`app/chat.py:74`。原始回复没有保存，原因未知。
- 修法：出错时把模型原始输出（截断 2,000 字）写进服务端日志／测评结果（不写进用户可见内容），然后看是哪个字段不合 schema；视情况放宽或加 before-validator。
- 验收：复现后有原始输出；修复后“a grande latte”“一杯大杯拿铁”两轮不再 503。

### P1（待定）中文菜名匹配不到中文目录菜
- 状态：已修，§12.8 真实验收 6/6。中文匹配提交 `914db58`、`7023034`，英文分流提交 `f181373`。S46 四条目录优先推荐、两条草稿就绪，0 超时、0 429、0 已确认业务数据写入。S36 保留修复前英文牛肉西兰花分流失败和两条英文超时。英文扫描建议前三命中 20/20。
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

本地进度：1 已修 · `e2dc568`，2 已修 · `a70716e`，3 已修 · `317c2ae`，4 已修 · `66ece9a`，5 已修 · `35ef671`，6 已修 · `25111f5`。新增 8 道基于本地 USDA 数据的纯素菜。原 15 个饮食场景全部生成周计划，违规为 0（S47）。

### P3
1. 解析器不认 “bag/包” 为容器，出现 “bag bag of potato chips”（`app/extras.py` `CONTAINERS`）。
2. 资料页 409 冲突后弹窗不关闭。
3. 用户答 “I don't know” 后，第二个问题与第一个一字不差，建议换说法。

本地进度：1 已修 · `f9376e0`，2 已修 · `8b43adb`（无头 Chrome 与临时数据库验证通过），3 已修 · `3a41dd4`。P2-6 之后已复验袋装解析、第二次追问及资料冲突关闭。

### 需产品决定
- “可能含过敏原”在 My dishes 里可以取消勾选后保存（煎蛋、虾、花生酱、芝麻酱）。是否允许？若允许，保存前二次确认。

## 3. 怎么跑测试
```bash
/opt/anaconda3/bin/python -m pytest -q
/opt/anaconda3/bin/python -m evaluation.v1.<脚本名>      # 确定性脚本，见 evaluation/v1/README.md
/opt/anaconda3/bin/python -m evaluation.v1.build_report   # 重建 HTML 报告
```
真实模型脚本（`chat_new_intents`、`chat_live_runs`、`estimate_diagnostic`）有 `--dry-run`；不加时会真实调用，必须先问。结果文件已存在时脚本会拒绝重跑——新一轮请用新日期或新文件名，不要覆盖旧证据。

## 4. 完整工作流程（按顺序）

### 4.1 修改
1. 在 `eval/v1` 上工作（或从它拉 `fix/<名字>` 分支）。一次修一项，按第 2 节顺序：P1-A → P1-B → P1-C → 中文匹配 → P2 → P3。
2. 每项先写失败的单元测试，再改代码，`pytest -q` 全绿后单独提交（提交信息说明“改了什么、为什么”）。
3. “需产品决定”那一项先问 Melody，不要自己定。

### 4.2 重写／重跑测评
1. 受影响的确定性脚本全部重跑（`evaluation/v1/README.md` 有脚本表）。新结果文件用**新日期**命名（如 `artifacts/v1-chat-log-extra-2026MMDD.json`），旧文件保留。
2. 真实模型重跑（每次先问）：§13.2 `chat_live_runs --section=13.2`（约 18 次请求）、§12.8 `--section=12.8`（约 10 次）、必要时 §4.2 `chat_new_intents`。先用 `--dry-run` 确认流程。
3. 若修复涉及脚本里的评分口径，改脚本时在结果文件里记录口径变化。

### 4.3 写报告
1. 在 `evaluation/v1/build_report.py` 里给受影响的节**新增**一行（新版本、新证据编号 S31 起），不要改掉旧行；旧行状态可补“已修，见 S3x”。
2. 运行 `python -m evaluation.v1.build_report` 重建 `docs/evaluation/PantryPilot-测评报告-v1-20261208.html`（如需新日期报告，复制一份改 `OUT`）。检查每个表格列数一致、顶部结论段的数字与结果文件一致。
3. 同步更新 `docs/evaluation-v1-20261208.md` 和本文件第 2 节（已修项标“已修 · 提交号”）。
4. 人工项目（第七节）只有 Melody 交回填好的 CSV 后才能写结果。

### 4.4 推送与上线
1. 推送 `eval/v1`（说一声即可）。
2. 准备上线：把 `eval/v1` 合并进 `feature/v1`（`git checkout feature/v1 && git merge --no-ff eval/v1`），跑 `pytest -q`。注意本地 `feature/v1` 已比远端多 `eb8c578`，合并后一起带上。
3. **问 Melody 同意后**再 `git push origin feature/v1`——这会触发 Render 部署。
4. 部署后让 Melody 在 Render Events 页确认 Live 提交号与刚推送的一致（推送成功不等于已上线）。
5. 按 `docs/deploy-render-v1.md` 的“Check it works”逐项检查线上；需要口令的 curl 由 Melody 在自己的终端运行，或她把口令放进 shell 变量，代理不读取、不回显。
6. 出问题按该文档的 Roll back 回滚到上一个 Live 提交（在 Render 里选旧提交 Deploy，或 revert 后推送，先问）。

### 4.5 更新 Render 部署文档 `docs/deploy-render-v1.md`
需要改的内容：
- “What changes” 表：注明当前 `feature/v1` 包含的修复（422、换餐锁死、不喜欢的食物、计划外“问多少”，以及本轮新修复），并写上建议上线的提交号。
- “Check it works” 增加新行为的检查：计划外记“a bag of chips”能直接给出热量范围、最多问 2 次；不喜欢的食物不出现在周计划（或出现时有提示）；中文“番茄炒蛋”先推荐目录菜（修好后）。
- 若修了静态文件缓存（P2-3），删掉 Troubleshooting 里“Old screens still show”的硬刷新说明或改写；若没修，保留并说明原因。
- 环境变量若有新增（例如估算 max_tokens 配置），加到 Steps 第 3 步和表格里，只写变量名和非敏感值。
- 文档里不出现任何密钥或口令值。改完与代码一起提交，随 `feature/v1` 上线。

### 4.6 完成标准
- 第 2 节 P1 全部“已修”或由 Melody 明确降级；`pytest` 全绿。
- §13.2 重跑拿到热量 ≥5/6，§12.8 已测轮次全部通过（超时单独记）。
- 报告、摘要、本文件、部署文档都已更新并推送；`feature/v1` 已上线且线上检查全部通过。
