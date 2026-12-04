# 已下载和清理的菜谱库

本目录保存来源和清理层。生产规划由原始 `../data/recipes.json` 加上 `reviewed_supplement.json`、`quick_supplement.json`、`internal_batch2.json` 和 `fitness_supplement.json` 四个审核覆盖层组成；目前共56条记录、41个独立成餐选项、167条食材记录。最新8条是基于原菜谱和称重 USDA 配餐设计的应用组合餐，不是新增8个独立原始食谱。SQLite/JSONL保留导入时的待审核状态，最终准入以覆盖层和份量规则为准。历史数字见下文；最新结果见 [搜索和高能量餐食验证](../docs/search-and-fitness-verification.md)。

高能量组合餐复现：`python -m data_import.promote_fitness_meals`。使用已有 USDA 官方归档，或仓库内 `data/usda_fitness_reference.json` 摘录；没有自动联网下载。父菜谱数量与上限保留，附加克数和营养可逐项重算；作者设计的搭配、时间估计和情景价格与原始来源事实分别标记。

第二批复现：`python -m data_import.promote_internal_batch2`；检查：`python scripts/check_internal_batch2.py`（要求本地应用已重建启动，无真实GLM调用）。23条来源有明确复核结论，其中8个餐食接入，15条暂不接入；原始文件哈希逐条验证。`cleaned/internal_batch2_source_facts.json` 保存本批来源字段，`cleaned/internal_batch2_review.csv` 提供组内查看清单。

## 文件

- `../data/recipe_library.sqlite`：可查询数据库，recipes / ingredient_lines / review_issues / import_metadata四张表。
- `cleaned/recipe_catalog.csv`：适合Excel直接筛选的总览，含中文、来源、营养标签和能力状态。
- `cleaned/recipes.jsonl`：完整清理记录，含原食材行、步骤、数量解析、时间、份数、来源和待核验项。
- `cleaned/review_queue.csv`：逐记录问题清单。
- `cleaned/next_review_batch.json`：冻结的40条MedlinePlus＋20条HowToCook复核批次原始排序；结果见 `cleaned/reviewed_60.csv`。
- `promote_reviewed.py`：逐菜谱明确转写、变体选择、问题结论及USDA计算；`../data/reviewed_supplement.json`为网页实际加载的数据。
- `cleaned/summary.json`：自动统计；`cleaned/verification.json`：实际验证结果。
- `raw/`：HTML、Markdown和许可原件；`download_manifest.json`：URL、时间、SHA256、固定Git提交和blob校验。

## 数量与含义

共613条来源记录：238条MedlinePlus、375份HowToCook Markdown。其中1份是示例模板，已隔离；**可检索菜谱候选共612条**。HowToCook来源集合包含中式和其他菜式，不能声称374条全部是经核实的中餐。

MedlinePlus有233条完整四项每份营养标签；5条缺字段或存在单位问题。quantity_structure_ready仅表示当前解析器没有发现数量行歧义，不表示食材身份、价格、过敏原或份量都已审核。

HowToCook的375份文档有“预估卡路里”，但缺少可直接采用的统一营养基准；这些数值只保存在source_energy_estimate中。69条检测到明确人数说法，保留为待核验候选，不自动写入servings_count。配方倍数、范围、可选项和多个版本还需处理。

**新记录planning_ready全部为false**：缺少已审定食材身份映射、适用变体、价格、过敏原核验及完整餐食/合理份量规则。原先人工整理的10条通过existing_curated_link关联，其中9条仍可供旧App计算，不能把这两层重复相加。

## 查询

在项目根目录运行：

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/query_recipe_library.py --query 豆腐 --source howtocook --limit 5
.\.venv\Scripts\python.exe -X utf8 scripts/query_recipe_library.py --query chicken --source medlineplus --nutrition-label --limit 5
```

SQL示例：

```sql
SELECT title, servings, kcal, protein_g, source_url
FROM recipes WHERE source='medlineplus' AND nutrition_label_ready=1;
SELECT title, payload_json FROM recipes
WHERE source='howtocook' AND retrieval_ready=1 AND title LIKE '%豆腐%';
```

检索可以使用原文、标签和做法。用于营养排序时明确其为源标签；用于预算/采购前必须走计算准入，不能忽略planning_ready。

## 复现

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/download_recipe_sources.py
.\.venv\Scripts\python.exe -X utf8 -m data_import.clean_recipes
.\.venv\Scripts\python.exe -X utf8 -m data_import.export_catalog
.\.venv\Scripts\python.exe -X utf8 -m data_import.verify_library
.\.venv\Scripts\python.exe -m pytest tests/test_recipe_import.py -q
```

复现审核后生产数据（保留原来的10条和用户保存的餐单）：

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/download_nutrition_reference.py
.\.venv\Scripts\python.exe -X utf8 -m data_import.promote_reviewed
.\.venv\Scripts\python.exe -X utf8 -m data_import.verify_library
.\.venv\Scripts\python.exe -X utf8 scripts/check_promoted_integration.py
```

USDA归档固定为SR Legacy April 2018，SHA256保留在raw/usda及data/usda_reviewed_reference.json；用于食品成分估算，不是实时食品价格。HOWTOCOOK原文“预估卡路里”不参与生产计算。

下载脚本重用已经校验的文件，不会每次追踪GitHub master。HowToCook固定提交为 `58c1b9af7900a9489c340bca39ef94a9a62314b1`。需要新快照时创建另一个导入版本，不覆盖本次基准。

清理脚本可离线运行；原资料保留，输出重建为同一候选库。SQLite通过临时构建文件替换，不修改用户保存的计划数据库。外部图片未下载。

## 来源与许可

Source: MedlinePlus, National Library of Medicine. [菜谱目录](https://medlineplus.gov/recipes/)与[内容使用说明](https://medlineplus.gov/about/using/usingcontent/)已下载；该说明将Healthy recipes列入公共领域内容并要求署名。原页面中的Food Hero等贡献方署名保留，未将许可推及其他站点和外部图片。

[HowToCook](https://github.com/Anduin2017/HowToCook)固定版本的LICENSE已保留，仓库使用Unlicense。许可不证明配方、营养估计或原文健康描述正确；未经核验的估计不用于营养计算。本库保留原文是为了追溯，不为其健康描述背书。
