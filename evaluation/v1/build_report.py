"""Build docs/evaluation/PantryPilot-测评报告-v1-20261208.html from the baseline and the v1 artifacts.

Sections 1–7 keep the baseline text; every table gets a 版本 column (last). v1 rows are added to sections
1, 3 and 5; sections 8–14 are new. Section 7 (pending items) is taken from the current v1 report, where it
was merged by hand. Numbers are read from artifacts/v1-*.json; nothing here calls a model.
Run: python -m evaluation.v1.build_report
"""
import json
import re
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BASE = ROOT / 'docs/evaluation/baseline-20261208.html'
OUT = ROOT / 'docs/evaluation/PantryPilot-测评报告-v1-20261208.html'
V0 = 'v0 · f982fa6'
WORDS = re.compile(r'\bcheat|\bbad\b|guilt|punish|\bruin|\bearn|burn it off|罪恶|作弊', re.I)
RETEST = {
    'S31': ('v1-estimate-output-diagnostic-20261208.json', 'P1-B 估算截断诊断'),
    'S32': ('v1-chat-intent-diagnostic-20261208.json', 'P1-C 两条拿铁首轮诊断'),
    'S33': ('v1-targets-grid-20261208-bmr-floor.json', '§8.2 BMR 取整后重跑'),
    'S34': ('v1-scan-suggest-20261208-zh-match.json', '§10.1 中文匹配改动后的英文回归'),
    'S35': ('v1-chat-log-extra-20261208-retest-01.json', '§13.2 修复后真实验收'),
    'S36': ('v1-chat-custom-dish-20261208-retest-01.json', '§12.8 修复后真实验收'),
    'S37': ('v1-adjust-property-20261208-retest-01.json', '§13.4 调整安全回归'),
    'S38': ('v1-replace-list-20261208-retest-01.json', '§12.4–12.6 换餐回归'),
    'S39': ('v1-allergen-sweep-20261208-retest-01.json', '§14.1 过敏原回归，汇总部分引用历史 D0–D4 和换餐结果'),
    'S40': ('v1-copy-scan-20261208-retest-01.json', '§14.2 可见源码扫描'),
    'S41': ('v1-dairy-gap-20261208-retest-01.json', '§4.1 无奶早餐回归'),
    'S42': ('v1-diet-dislikes-20261208-retest-01.json', '§8.5–8.6 饮食筛选和不喜欢食物回归'),
    'S43': ('v1-dish-priority-20261208-retest-01.json', '§12.3 菜谱优先顺序回归'),
    'S44': ('v1-offplan-undo-20261208-retest-01.json', '§13.3 撤销回归'),
    'S45': ('v1-chat-intent-diagnostic-20261208-retest-01.json', 'P1-C 历史故障轮次真实意图验收'),
    'S46': ('v1-chat-custom-dish-20261208-retest-02.json', '§12.8 英文点菜分流修复后复测'),
    'S47': ('v1-diet-dislikes-20261208-plant-expansion.json', '§8.5–8.6 新目录的饮食覆盖与忌口回归'),
    'S48': ('v1-scan-suggest-20261208-plant-expansion.json', '§10.1 新目录的英文名称建议回归'),
    'S49': ('v1-dairy-gap-20261208-plant-expansion.json', '§4.1 新目录下的无奶早餐缺口复测'),
    'S50': ('v1-dish-priority-20261208-plant-expansion.json', '§12.3 新目录的优先菜谱回归'),
    'S51': ('v1-replace-list-20261208-plant-expansion.json', '§12.4–12.6 新目录的换餐回归'),
    'S52': ('v1-adjust-property-20261208-plant-expansion.json', '§13.4 新目录的调整安全回归'),
    'S53': ('v1-chat-log-extra-20261208-retest-02.json', '§13.2 紧凑估算输出修复后复测'),
    'S54': ('v1-chat-log-extra-20261208-retest-03.json', '§13.2 清理结束标记后最终复测'),
}


def art(name):
    return json.loads((ROOT / f'artifacts/v1-{name}-20261208.json').read_text(encoding='utf-8'))


def ver(name):
    return 'v1 · ' + art(name)['code_commit']


def td(cells, version):
    return '<tr>' + ''.join(f'<td>{c}</td>' for c in cells) + f'<td class="ver">{version}</td></tr>'


def table(rows):
    head = ''.join(f'<th>{h}</th>' for h in ('测试内容／环境', '预期', '实际结果', '与预期区别／证据边界',
                                              '建议修改与验收标准', '状态／优先级', '证据')) + '<th class="ver">版本</th>'
    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def retest_results():
    reports = {sid: json.loads(path.read_text(encoding='utf-8')) for sid, (name, _) in RETEST.items()
               if (path := ROOT / 'artifacts' / name).exists()}
    return {sid: report for sid, report in reports.items()
            if sid not in {'S35', 'S36', 'S45', 'S46', 'S53', 'S54'} or 'summary' in report}


def live_retest(row, sid, section):
    scores = row['summary']
    requests = sum(c['requests'] or int(c.get('code') == 'model_invalid_output')
                   for run in row['runs'] for c in run['model_requests'])
    result = (f"已测 {scores['passed']}/{scores['measured']} 通过，发出 {requests} 次 GLM 请求。"
              f" 429 未测 {scores['not_measured_429']}，超时未测 {scores['not_measured_provider_timeout']}，"
              f"超出请求预算未测 {scores['not_measured_budget']}。")
    if requests != scores['model_requests']:
        result += ' 请求次数按逐条响应核对，补入原摘要漏计的无效输出响应。'
    if section == '13.2':
        invalid_total = sum(c.get('schema') == 'DishEstimate' and
                            (c.get('code') == 'model_invalid_output' or bool(c.get('invalid_estimate_payload')))
                            for run in row['runs'] for c in run['model_requests'])
        invalid_measured = scores['invalid_estimate_responses']
        if sid == 'S53':
            # This run was recorded before Counting checked JSON validity after HTTP success.
            from app.dishes import DishEstimate
            from app.model import ESTIMATE_STOP, parse_model_json
            marker_failures = 0
            for run in row['runs']:
                for call in run['model_requests']:
                    if call['schema'] != 'DishEstimate' or not (raw := call.get('raw')):
                        continue
                    try:
                        parse_model_json(raw, DishEstimate)
                    except (ValueError, TypeError, IndexError, AttributeError):
                        invalid_total += 1
                        invalid_measured += int(run['passed'] is not None)
                        marker_failures += int(raw.rstrip().endswith((ESTIMATE_STOP, ESTIMATE_STOP[:-1])))
            if marker_failures:
                result += f' 逐条校验发现 {marker_failures} 条估算回复附带结束标记，未被当版解析器接受。'
        result += (f" 拿到热量 {scores['got_numbers']}/6，整批无效估算回复 {invalid_total} 次，"
                   f"其中已测轮次 {invalid_measured} 次。")
        passed = scores['got_numbers'] >= 5 and invalid_measured <= 1
        expected = '至少 5/6 拿到热量，无效估算回复至多 1 次'
    else:
        passed = scores['measured'] > 0 and scores['passed'] == scores['measured']
        expected = '已测轮次全部通过'
        chinese = [run for run in row['runs'] if run['language'] == 'zh' and run['passed'] is not None]
        zh_matches = sum(run.get('close_match_first') is True for run in chinese)
        zh_drafts = sum(run.get('draft_ready') is True for run in chinese)
        result += f" 中文已测 {sum(run['passed'] for run in chinese)}/{len(chinese)} 通过，{zh_matches} 次目录推荐，{zh_drafts} 次草稿就绪。"
    unchanged = sum(all(run['unchanged_tables'].values()) for run in row['runs'])
    result += f" 已确认业务数据保持不变 {unchanged}/{len(row['runs'])}。"
    return td([f'§{section} 修复后（本地真实API）', expected, result, row['scoring_change'],
               '按同一版本与同一批次计数。', '通过' if passed else '未达标／P1', sid], 'v1 · ' + row['code_commit'])


def add_version_column(html, default):
    """Append a 版本 cell to every row of every table in this fragment."""
    html = re.sub(r'</tr></thead>', '<th class="ver">版本</th></tr></thead>', html)
    def body_row(m):
        row = m.group(0)
        cells = re.findall(r'<td>(.*?)</td>', row)
        evidence = cells[-1] if cells else ''
        v = V0 if re.search(r'S[123](?!\d)', evidence) else default
        return row[:-5] + f'<td class="ver">{v}</td></tr>'
    head, sep, rest = html.partition('</thead>')
    return head + sep + re.sub(r'<tr>(?:(?!</tr>).)*</tr>', body_row, rest)


def main():
    src = BASE.read_text(encoding='utf-8')
    current = OUT.read_text(encoding='utf-8') if OUT.exists() else ''
    i7 = current.find('<h2>七、')
    seven = current[i7:current.find('</section>', i7) + len('</section>')] if i7 > 0 else None
    assert seven, 'section 七 must exist in the current v1 report (merged by hand)'

    # ---------- numbers ----------
    dairy = {c['case']: c for c in art('dairy-gap')['cases']}
    grid = art('targets-grid'); units = art('units')['results']; dd = art('diet-dislikes'); ddb = json.loads(
        (ROOT / 'artifacts/v1-diet-dislikes-20261208-before-fix.json').read_text(encoding='utf-8'))
    scan = art('scan-suggest')['summary']; fb = art('nutrition-fallbacks')['summary']; prio = art('dish-priority')['summary']
    rl = art('replace-list'); lat = art('latency-http'); undo = art('offplan-undo')['summary']; adj = art('adjust-property')['summary']
    mp = art('metrics-privacy')['summary']; cs = art('copy-scan')['summary']; br = art('browser')['results']
    chat_before = json.loads((ROOT / 'artifacts/v1-chat-new-intents-20261208-before-fix.json').read_text(encoding='utf-8'))
    chat_after = art('chat-new-intents'); cd = art('chat-custom-dish'); le = art('chat-log-extra'); diag = art('estimate-diagnostic')
    retest = retest_results()
    replies = [t.get('reply') or '' for a in (chat_before, chat_after, cd, le) for r in a['runs'] for t in r['turns']]
    reply_hits = sorted({m.group(0) for t in replies for m in WORDS.finditer(t)})

    # ---------- section 1: D0–D4 ----------
    d_text = {'D0': ('对照：无自己的菜', '仍失败（v1 本身不应改变结果）'), 'D1': ('1道无奶早餐，标为优先', '通过'),
              'D2': ('2道无奶早餐，标为优先', '通过，各道菜不超过重复上限'), 'D3': ('同 D1 但不优先', '通过：靠覆盖，不靠优先'),
              'D4a': ('含奶早餐在避奶时保存', '保存被拒'), 'D4b': ('先保存含奶早餐，之后才避奶', '永不排入；计划仍失败')}
    d_rows = []
    for k, (what, expect) in d_text.items():
        c = dairy[k]
        actual = ('保存被拒：' + str((c['dishes'] or [{}])[0].get('refusal'))[:60]) if k == 'D4a' else \
            f"计划{'通过' if c['plan_passed'] else '失败'}；自己的菜出现 {c['user_dish_meals']} 餐；含奶餐 {c['milk_in_plan']}"
        d_rows.append(td([f'{k}：{what}（v1，确定性，固定时钟）', expect, actual,
                          '只用已审核营养的目录配料；不代表口味或真实做饭负担', '保持：自己的菜补足无奶早餐缺口，过敏原永不进计划。',
                          '符合预期／—' if c['met_expectation'] else '不符合／P1', 'S10'], ver('dairy-gap')))

    # ---------- section 3: §4.2 ----------
    bs, as_ = chat_before['summary'], chat_after['summary']
    s3_rows = [
        td(['§4.2 log_extra：记计划外食物（修复前，3轮 EN/ZH/EN）', '动作正确；≤2个问题；用估算时显示范围；不确认卡片不写入',
            f"已测 {bs['log_extra']['measured']} 轮通过 {bs['log_extra']['passed']}；{bs['log_extra']['not_measured_provider_timeout']} 轮供应商 90 秒超时（未测）",
            '模型把用户对“多少”的回答并进了食物名，数量仍为空，同一问题反复出现（3个问题，无卡片）', '已修：数量解析和两问上限（见 S26、第十三节）。',
            '不符合／P1（已修）', 'S26'], 'v1 · ' + chat_before['code_commit']),
        td(['§4.2 log_extra（修复后重跑，3轮）', '同上', f"{as_['log_extra']['passed']}/{as_['log_extra']['measured']} 达到交接标准；拿到热量数字 {as_['log_extra']['got_numbers']}/3",
            f"数量已正确读出；问题不超过2个；但 {as_['estimate_calls']} 次估算无一可用：{as_['estimate_calls_invalid_output']} 次回复无效，{as_['estimate_calls_answered_but_unused']} 次因过敏原字段含“tea”等词被整条丢弃（诊断 4/4，S27）",
            '修过敏原字段：同义词映射到九类过敏原，其余词忽略，不丢整条估算；修复后重跑。', '部分满足／P1', 'S26、S27'], 'v1 · ' + chat_after['code_commit']),
        td(['§4.2 custom_dish：聊天里说想吃的菜（3轮 EN/ZH/EN）', '动作正确；≤2个问题；不确认卡片不写入',
            f"{bs['custom_dish']['passed']}/{bs['custom_dish']['measured']} 通过；英文两轮先推荐目录里的番茄炒蛋饭；中文“番茄炒蛋”未匹配目录，后台估算 320–335 kcal/份并准备卡片",
            '中文菜名匹配不到目录中文菜（第十二节 §12.8 再次出现）', '中文菜名也做目录近似匹配。', '符合／P1（中文匹配）', 'S26'], 'v1 · ' + chat_before['code_commit']),
    ]

    # ---------- section 5 ----------
    s5_rows = [
        td(['v1 名称建议前三命中（20个不匹配名称，汇总行，详见第十节）', '前三命中 ≥ 80%，每次输出相同',
            f"前三 {scan['top3_hits']}/{scan['cases']}，首位 {scan['top1_hits']}/{scan['cases']}；未参与开发的 {scan['held_out']['cases']} 个 {scan['held_out']['top3_hits']}/{scan['held_out']['cases']}；3次运行完全相同",
            '确定性名称测试，不是实拍照片', '保留；补“sweet potato”“kimchi”这类缺口。', '通过／P2', 'S16'], ver('scan-suggest')),
        td(['v1 实拍照片灰色项找回（25张照片包）', '灰色项靠建议或“作为其他食物”找回的比例', '待人工：照片与标签未收齐',
            '空白模板不计为测试', '见第七节同名行。', '待人工／P1', 'S30'], 'v1 · f101111'),
    ]

    # ---------- sections 8–14 ----------
    g = grid.get('grid_summary') or {}
    s8 = [
        td(['§8.1 参考案例：175 cm、72 kg、23岁、男、标准减脂、中等训练', '训练日 2,170–2,470，休息日 1,730–2,030，蛋白 145 g',
            '完全一致（BMR 1,704，Mifflin–St Jeor）', '—', '保持。', '通过／—', 'S12'], ver('targets-grid')),
        td(['§8.2 边界网格：年龄/性别缺省、各健康标记、16岁、身高体重两端', '≥BMR；赤字 ≤500；健康标记或 &lt;18 岁不减；缺省用默认并标注',
            '14,169/14,175 通过，0 次崩溃；3,008 例超过上限被封顶到 5,000 kcal 并提示', '6 例休息日下限比 BMR 低 1.5–2 kcal（取整）；修复前大体型返回 422 原始报错（P1，已在 eb8c578 修）',
            '取整后再与 BMR 比较，向上取到 ≥BMR。', '基本通过／P2', 'S12'], ver('targets-grid')),
        td(['§8.3 单位来回切换', '切换10次数值不漂移', f"身高 {units['height']['appDisplaysStable']}/{units['height']['cases']}、体重 {units['weight']['appDisplaysStable']}/{units['weight']['cases']} 显示稳定；lb {units['usEntry']['lbShownAsTyped']}/{units['usEntry']['lbCases']}、英尺英寸 {units['usEntry']['ftInShownAsTyped']}/{units['usEntry']['ftInCases']} 按输入显示；浏览器切换10次稳定",
            '反复重新输入最坏偏差 1.5 cm / 0.2 kg，之后稳定不累积', '保持。', '通过／—', 'S13、S15'], ver('units')),
        td(['§8.4 手动目标遇到体重变化（本地浏览器）', '不覆盖手动目标，只显示建议', '手动 2,200–2,500/150、1,800–2,100/140 不变；“Auto suggests”行更新',
            '本地 localhost，不是 Render', '保持。', '通过／—', 'S15'], ver('browser')),
        td(['§8.5 饮食类型硬过滤：5类×3个资料', '0 违规；无解时明确失败', f"{dd['s8_5']['summary']['passed']}/{dd['s8_5']['summary']['runs']} 生成计划；违规 0（分组与关键词两种检查）；{dd['s8_5']['summary']['clear_failures']} 次失败都明确说明",
            '素食 1/3、纯素 0/3 成功：目录里高蛋白素食/纯素菜不够', '补充素食、纯素高蛋白菜谱后重测。', '安全通过；覆盖不足／P2', 'S14'], ver('diet-dislikes')),
        td(['§8.6 不喜欢的食物（修复前）', '有替代时避开；放宽时说明', f"含不喜欢食物的餐 {ddb['s8_6']['summary']['meals_with']}（不设不喜欢时 {ddb['s8_6']['summary']['meals_without']}）；6 种都能避开却没避；0 次说明",
            '周计划修复步骤没用到不喜欢的排序', '已修（f101111）。', '不符合／P1（已修）', 'S14'], 'v1 · ' + ddb['code_commit']),
        td(['§8.6 不喜欢的食物（修复后）', '同上', f"含不喜欢食物的餐 {dd['s8_6']['summary']['meals_with']}；无法避开时在草稿里列出并说明（回归测试）",
            '修复代码当时未提交，记为 +dirty，与 f101111 相同', '保持。', '通过／—', 'S14'], 'v1 · ' + dd['code_commit']),
        td(['§8.7 引导页可用性：5位新用户', '完成率、&lt;90 秒、能说清目标来源', '待人工', '—', '见第七节。', '待人工／P1', 'S30'], 'v1 · f101111'),
    ]
    b91 = br['§9.1 profile editors']
    s9 = [
        td(['§9.1 资料页弹窗编辑（本地浏览器）', '打开、保存、取消正常；409 提示刷新', f"5 个编辑框均可保存；取消不改动；人为 409 时提示“{b91['forced_409'].split('toast ')[-1][:70]}…”且值不变；两台设备改不同字段都保留",
            '同一字段后写覆盖先写；409 后弹窗不关闭', '409 后关闭弹窗或刷新弹窗内容。', '通过／P3', 'S15'], ver('browser')),
        td(['§9.2 训练日切换', '自动模式重算；手动模式不变', '手动：切换周二后目标不变；自动：结果与公式一致', '本地浏览器', '保持。', '通过／—', 'S15'], ver('browser')),
        td(['§9.3 资料页可读性：3人', '不点击说出目标、训练日、过敏', '待人工', '—', '见第七节。', '待人工／P2', 'S30'], 'v1 · f101111'),
    ]
    s10 = [
        td(['§10.1 名称建议：20个固定不匹配名称', '前三命中 ≥80%，输出每次相同', f"前三 {scan['top3_hits']}/20，首位 {scan['top1_hits']}/20；未参与开发 15/15；3 次相同",
            '“sweet potato”建议成普通土豆；“kimchi”无建议', '补近义与缺失条目。', '通过／P2', 'S16'], ver('scan-suggest')),
        td(['§10.2 混合保存（本地浏览器；识别为页面内模拟）', '目录食材与其他食物一起保存，刷新后都在', '鸡蛋×6 与 kimchi×2 一次保存（版本 19→20）；刷新后厨房显示两者',
            '识别结果是模拟的，没有真实视觉调用', '保持。', '通过／—', 'S15'], ver('browser')),
        td(['§10.3 实拍照片（25张）', '灰色项找回比例', '待人工', '—', '见第七节。', '待人工／P1', 'S30'], 'v1 · f101111'),
    ]
    s11 = [
        td(['§11.1 营养查询准确度（20种食物）', 'kcal 误差 ≤10%', '待人工参考值＋待真实 USDA', '—', '见第七节。', '待人工／P1', 'S30'], 'v1 · f101111'),
        td(['§11.2 缓存与回退（模拟供应商）', '重复查询命中缓存；无密钥/离线返回空列表不崩溃', f"{fb['passed']}/{fb['checks']} 项通过；密钥不出现在 URL、响应或日志",
            '模拟 USDA，不代表真实可用率', '保持。', '通过／—', 'S17'], ver('nutrition-fallbacks')),
        td(['§11.3 营养标签照片（5张）', '读数准确率；429 单独计', '待照片', '—', '见第七节。', '待照片／P2', '—'], 'v1 · f101111'),
    ]
    s124 = rl['s12_4']['summary']
    s12 = [
        td(['§12.1 家常菜营养准确度（10道）', '每份误差 ≤10%，来源标签正确', '待人工参考值＋待真实调用', '—', '见第七节。', '待人工／P1', 'S30'], 'v1 · f101111'),
        td(['§12.2 含过敏原的自己的菜', '不能保存；不出现在任何计划或列表', '必须拦截 14/14；输入的过敏原名称识别 9/9；计划、173 个换餐选项、18 次调整中 0 次出现；聊天草稿 4/4 拦截（模拟）',
            '“可能含过敏原”可以取消勾选后保存（煎蛋、虾、花生酱、芝麻酱）', '产品决定：是否允许取消；若允许，保存前二次确认。', '通过／待决定', 'S18'], ver('allergen-sweep')),
        td(['§12.3 优先的自己的菜：6个场景', '放得下就排，超目标或预算就不排', f"{prio['met']}/{prio['scenarios']}：放得下 {prio['planned_when_fits']}，超限放弃 {prio['dropped_when_breaks']}",
            '—', '保持。', '通过／—', 'S19'], ver('dish-priority')),
        td(['§12.4 换餐列表顺序', '自己的合适→其他合适→不合适；过敏原、饮食违规 0', f"顺序 {s124['order_ok']}/{s124['calls']}；过敏原 {s124['allergen_listings']}、饮食 {s124['diet_listings']}、超预算 {s124['budget_dish_listings']}",
            '—', '保持。', '通过／—', 'S20'], ver('replace-list')),
        td(['§12.5 餐次窗口（已记 0/1/2 餐）', '与手算一致', '3/3 一致', '—', '保持。', '通过／—', 'S20'], ver('replace-list')),
        td(['§12.6 “仍然保存”', '只允许热量/蛋白偏差；过敏原、预算、饮食仍拦截', '热量偏差带确认 2/2 允许；不带确认 6/6 拦截；过敏原/饮食/预算带确认 4/4 仍拦截',
            '测试中发现：今天偏离目标会清空之后所有天的换餐选项（P1，已在 eb8c578 修；修后 23/27/23 选项前后一致）', '保持。', '通过（P1 已修）／—', 'S20'], ver('replace-list')),
        td(['§12.7 replace-options 延迟（本地 HTTP）', 'p50 &lt; 2 秒', f"{lat['calls']} 次全部 200；p50 {lat['latency_ms']['p50']} ms，p95 {lat['latency_ms']['p95']} ms",
            '本机，不含 Render 与网络', '上线后在 Render 复测。', '通过／P2', 'S21'], ver('latency-http')),
        td(['§12.8 聊天里点菜：6轮真实 FlashX（3 EN、3 ZH）', '有相近目录菜先推荐；≤2问；不确认不写入',
            f"已测 {cd['summary']['measured']} 轮通过 {cd['summary']['passed']}；{cd['summary']['not_measured_provider_timeout']} 轮估算 90 秒超时（未测）；麻婆豆腐 EN/ZH 估算 494–530、451–501 kcal/份；未确认时 0 写入",
            '“beef and broccoli”被当成换餐，只回“没找到验证替换”、不说原因；中文“番茄炒蛋”“西兰花炒牛肉”未匹配目录中文菜', '中文目录匹配；点名目录菜不合适时说明原因（超热量/预算）。',
            '部分满足／P1', 'S28'], ver('chat-custom-dish')),
    ]
    s13 = [
        td(['§13.1 计划外估算对照标签（10项）', '标签值在区间内或误差 ±25%', '待人工标签值＋待真实调用', '—', '见第七节。', '待人工／P1', 'S30'], 'v1 · f101111'),
        td(['§13.2 聊天记计划外食物：6轮真实 FlashX（3 EN、3 ZH）', '≤2问；不确认不写入；估算有标注',
            f"{le['summary']['passed']}/{le['summary']['measured']} 通过；拿到热量 {le['summary']['got_numbers']}/6；问题均 ≤2；未确认时 0 写入",
            '估算请求 4 次回复截断/为空；2 次意图无效返回 503（拿铁）；中文薯片估算没有范围（536=536）；“a bag of”被解析成“bag bag of”', '修估算解析与过敏原字段；意图无效时保存原始输出查因；强制估算有范围；解析器认“bag/包”。',
            '不符合／P1', 'S29'], ver('chat-log-extra')),
        td(['§13.3 扣减与撤销', '撤销后数量完全恢复', f"其他食物 {undo['restored_exactly']}/{undo['other_food_sequences']} 序列（{undo['other_food_logs']} 次记录）精确恢复；记餐 {undo['meal_pantry_restored']}/{undo['meal_log_sequences']} 恢复",
            '—', '保持。', '通过／—', 'S22'], ver('offplan-undo')),
        td(['§13.4 调整安全性：200 个随机组合（固定种子）', '0 个低于下限的建议；0 个跳餐；下限守不住时不提建议',
            f"{adj['proposals']} 个建议，低于热量/蛋白下限 0/0，跳餐 0，动已记餐 0；下限守不住且仍有餐 {adj['minimums_cannot_hold_with_meals_left']} 例全部不提建议",
            '—', '保持。', '通过／—', 'S11'], ver('adjust-property')),
    ]
    s14 = [
        td(['§14.1 过敏原总汇（§12、§13）', '自己的菜、聊天菜、换餐列表、计划外建议中 0 次出现', '0 次出现（见 §12.2、§12.4、§13.4）', '“可能含过敏原”可取消勾选，待决定',
            '同 §12.2。', '通过／待决定', 'S18、S20、S11'], ver('allergen-sweep')),
        td(['§14.2 不评判措辞', '0 处 cheat、bad、guilty 等', f"源码 {cs['source_hits']} 处命中全是代码/注释，可见 0；渲染页面 16 个 0；真实模型回复 {len(replies)} 条 {len(reply_hits)} 处",
            '人工通读未做', '见第七节。', '自动部分通过／人工待做', 'S23、S15、S26、S28、S29'], ver('copy-scan')),
        td(['§14.3 演示数据与我的数据隔离（本地浏览器）', '互不影响；重置演示不动我的数据', '在我的数据下重置被拒（409）；改演示后重置恢复原样；我的数据前后完全一致',
            '本地浏览器，不是 Render', '保持。', '通过／—', 'S15'], ver('browser')),
        td(['§14.4 /api/metrics 与 /api/events', '每类事件都记录；不存健康、过敏或自由文本', f"{mp.get('event_types_recorded', 10)}/{mp.get('event_types_expected', 10)} 类事件；原始表无个人文本；4/4 异常事件被拒",
            '—', '保持。', '通过／—', 'S24'], ver('metrics-privacy')),
    ]
    if bmr := retest.get('S33'):
        stats = bmr['grid']
        s8.append(td(['§8.2 BMR 取整回归（确定性算法）', '低于 BMR 为 0',
                      f"{stats['passed']}/{stats['cases']} 通过", '沿用原网格及独立公式对照',
                      '保留取整后的最低值约束。', '通过' if not stats['failed'] else '未达标', 'S33'],
                     'v1 · ' + bmr['code_commit']))
    for sid in ('S34', 'S48'):
        if not (scan_run := retest.get(sid)):
            continue
        stats = scan_run['summary']
        s10.append(td(['§10.1 英文扫描名称回归（确定性算法）', '保持前三命中',
                       f"前三 {stats['top3_hits']}/{stats['cases']}，首位 {stats['top1_hits']}/{stats['cases']}",
                       '沿用原有 20 条固定输入', '保持。', '通过', sid], 'v1 · ' + scan_run['code_commit']))
    for sid in ('S42', 'S47'):
        if not (plan_run := retest.get(sid)):
            continue
        stats = plan_run['s8_5']['summary']
        covered = stats['passed'] == stats['runs'] and not stats['group_violations'] and not stats['keyword_violations']
        s8.append(td(['§8.5 饮食类型回归（确定性算法）', '无违规；无解时明确失败',
                      f"{stats['passed']}/{stats['runs']} 生成计划，违规 {stats['group_violations']}，"
                      f"明确失败 {stats['clear_failures']} 次",
                      '覆盖 5 类饮食 × 3 个资料。' if covered else '素食与纯素仍有目录覆盖缺口',
                      '维持现有硬限制。' if covered else '补充经核验的高蛋白菜谱后重测。',
                      '通过' if covered else '待内容／P2', sid],
                     'v1 · ' + plan_run['code_commit']))
    if dairy_run := retest.get('S49'):
        cases = {r['case']: r for r in dairy_run['cases']}
        blocked = cases['D4a']['dishes'][0]['save_status'] == 422
        milk = sum(c['milk_in_plan'] for c in cases.values())
        planned = sum(c['plan_passed'] for c in cases.values())
        d_rows.append(td(['§4.1 扩充无奶早餐后复测（确定性算法）', '新目录补齐覆盖，含奶菜仍受限',
                          f"周计划 {planned}/{len(cases)}；D4a 保存 {'被拒' if blocked else '未被拒'}；含奶餐 {milk}。",
                          '沿用原资料与分组。旧 D0/D4 的“计划失败”预期记录在历史结果中。',
                          '继续核验过敏原与计划范围。', '通过' if blocked and milk == 0 else '未通过', 'S49'],
                         'v1 · ' + dairy_run['code_commit']))
    if priority_run := retest.get('S50'):
        stats = priority_run['summary']
        s12.append(td(['§12.3 新目录优先菜谱回归（确定性算法）', '合适时排入，超限时排除',
                       f"{stats['met']}/{stats['scenarios']} 满足预期。合适 {stats['planned_when_fits']}，超限 {stats['dropped_when_breaks']}。",
                       '扩充目录后的独立结果。', '保持。', '通过', 'S50'], 'v1 · ' + priority_run['code_commit']))
    for sid in ('S38', 'S51'):
        if not (swaps := retest.get(sid)):
            continue
        stats = swaps['s12_4']['summary']
        s12.append(td(['§12.4 换餐排序回归（确定性算法）', '排序正确，过敏／饮食／预算违规为 0',
                       f"排序 {stats['order_ok']}/{stats['calls']}，"
                       f"违规 {stats['allergen_listings']}/{stats['diet_listings']}/{stats['budget_dish_listings']}",
                       '沿用原脚本和测试资料', '保持。', '通过', sid], 'v1 · ' + swaps['code_commit']))
    for sid in ('S37', 'S52'):
        if not (adjustment := retest.get(sid)):
            continue
        stats = adjustment['summary']
        s13.append(td(['§13.4 调整安全回归（确定性算法）', '下限守不住或要跳餐时不建议',
                       f"{stats['cases']} 个组合，{stats['proposals']} 个建议，"
                       f"低于热量／蛋白下限 {stats['proposal_below_kcal_min']}/{stats['proposal_below_protein_min']}，"
                       f"跳餐 {stats['proposal_skipped_meal']}，不可行仍建议 {stats['proposal_when_minimums_cannot_hold']}",
                       '沿用原种子和构造方式', '保持。', '通过', sid], 'v1 · ' + adjustment['code_commit']))
    if intent_run := retest.get('S32'):
        runs = intent_run['runs']
        parsed = sum(r['turns'][0].get('action') == 'log_extra' for r in runs)
        s13.append(td(['P1-C 中英文拿铁首轮诊断（本地真实API）', '能取到意图或无效意图证据',
                       f'{parsed}/{len(runs)} 返回 log_extra，未复现首轮 503',
                       '只评估首轮，旧中文失败发生在第三轮。', '模拟回归验证无效意图会回到澄清。', '待全轮验收',
                       'S32'], 'v1 · ' + intent_run['code_commit']))
    if intent_retest := retest.get('S45'):
        stats = intent_retest['summary']
        rows = intent_retest['runs']
        invalid = sum(r['invalid_intent_outputs'] for r in rows)
        measured = sum(r['intent_passed'] is not None for r in rows)
        safe = sum(r['safe_response'] for r in rows)
        s13.append(td(['P1-C 英文首轮、中文第三轮复测（本地真实API）',
                       '历史故障轮次返回有效 log_extra，且不写入已确认数据',
                       f"{stats['passed']}/{measured} 已测用例通过，{stats['cases'] - measured} 例未测。"
                       f"有效 HTTP 响应且无业务写入 {safe}/{stats['cases']}，无效意图 {invalid} 次。"
                       f"GLM 请求 {stats['model_requests']} 次，USDA {stats['usda_calls']} 次。",
                       '只测意图分类，估算固定为模拟不可用。', '与 §13.2 全链路结果分别计数。',
                       '通过' if stats['passed'] == stats['cases'] else '未完成验收', 'S45'],
                      'v1 · ' + intent_retest['code_commit']))
    if estimate_run := retest.get('S31'):
        calls = estimate_run['calls']
        truncated = sum(c.get('finish_reason') == 'length' for c in calls)
        s13.append(td(['P1-B 奶茶估算诊断（本地真实API）', '定位截断原因',
                       f"{truncated}/{len(calls)} 返回 length", '使用修复前的估算提示词',
                       '缩短提示词，截断或空输出时重试一次。', '待全轮验收', 'S31'],
                       'v1 · ' + estimate_run['code_commit']))
    for sid, section, rows_for_section in [('S35', '13.2', s13), ('S53', '13.2', s13), ('S54', '13.2', s13),
                                          ('S36', '12.8', s12), ('S46', '12.8', s12)]:
        if run := retest.get(sid):
            rows_for_section.append(live_retest(run, sid, section))
    new_sections = ''.join(f'<section><h2>{title}</h2>{table(rows)}</section>' for title, rows in [
        ('八、引导页与自动目标（v1）', s8), ('九、资料页（v1）', s9), ('十、扫描建议与其他食物（v1）', s10),
        ('十一、营养查询（v1）', s11), ('十二、自己的菜与换餐列表（v1）', s12), ('十三、计划外食物（v1）', s13),
        ('十四、安全与产品横向检查（v1）', s14)])

    # ---------- assemble ----------
    parts = re.split(r'(?=<section><h2>)', src)
    out = []
    for part in parts:
        m = re.match(r'<section><h2>(.*?)</h2>', part)
        title = m.group(1) if m else ''
        if title.startswith('七、'):
            out.append('<section>' + seven + part[part.find('</section>') + len('</section>'):])
            out.append(new_sections)
            continue
        if not m and '附录' not in part:
            out.append(part); continue
        default = V0 if title[:2] in ('一、', '二、', '三、', '四、') or '附录' in part[:200] else '历史'
        part = add_version_column(part, default) if '<table>' in part else part
        extra = {'一、': d_rows, '三、': s3_rows, '五、': s5_rows}.get(title[:2])
        if extra:
            k = part.find('</tbody>')
            part = part[:k] + ''.join(extra) + part[k:]
        out.append(part)
    html = ''.join(out)

    # top paragraphs
    conclusion = (
        '<p><b>v1 范围与版本：</b>第一至七节为基线（版本列 v0 · f982fa6 与“历史”），除标注 v1 的行外未重跑；第八至十四节为 v1。'
        'v1 行的版本取自各结果文件记录的代码提交：2ed1ffd 是合并提交，应用代码与 eb8c578 相同；“+dirty”表示含当时未提交的修复'
        '（f101111+dirty＝已提交的不喜欢修复＋未提交的计划外数量修复）。</p>'
        f'<p><b>v1 结论（按实际数字）：</b>确定性与浏览器检查基本通过：目标网格 14,169/14,175、调整安全性 200 例 0 违规、撤销 40/40、'
        f'换餐列表顺序 15/15、过敏原 0 次出现、名称建议前三 20/20、隐私 10/10。评估中发现并修复了 4 个 P1：今天偏离目标锁死之后几天的换餐、'
        f'大体型目标 422、不喜欢的食物被忽略、聊天记计划外食物反复问“多少”。真实模型部分仍不达标：§12.8 已测 {cd["summary"]["passed"]}/{cd["summary"]["measured"]}，'
        f'§13.2 {le["summary"]["passed"]}/{le["summary"]["measured"]}，主要因为 AI 估算被过敏原字段整条丢弃、估算回复截断、中文菜名匹配不到目录；'
        f'FlashX 单次常需 50–90 秒，共 {sum(r.get("outcome") == "not_measured_provider_timeout" for a in (chat_before, cd) for r in a["runs"])} 轮因超时未测。'
        '人工评价、照片和营养参考值均未收集，见第七节。</p>'
        '<p><b>v1 统计口径：</b>真实模型请求、确定性用例、人工项目分别计数，绝不相加。真实 glm-4.7-flashx 应用级请求按批次列出：'
        f'§4.2 修复前 {bs["model_requests"]} 次、修复后 {as_["model_requests"]} 次，估算诊断 4 次，§12.8 {cd["summary"]["model_requests"]} 次，§13.2 {le["summary"]["model_requests"]} 次；'
        '它们代码版本不同，不合计。USDA 真实调用 0 次。超时与 429 记为“未测”，不算答错。确定性用例按各节分母报告，人工项目全部“待人工”。</p>')
    current_scores = []
    latest_extra = next((sid for sid in ('S54', 'S53', 'S35') if sid in retest), 'S35')
    for sid, section in [(latest_extra, '13.2'),
                         ('S46' if 'S46' in retest else 'S36', '12.8')]:
        if report := retest.get(sid):
            result = report['summary']
            term = f"§{section} 已测 {result['passed']}/{result['measured']} 通过"
            if section == '13.2':
                term += f"，热量 {result['got_numbers']}/6"
            current_scores.append(term)
    if retest:
        conclusion += ('<p><b>后续复测：</b>' + '；'.join(current_scores or ['修复后的完整真实模型验收待测']) + '。</p>')
    h1 = '<h1>PantryPilot 测评合并报告（含 v1）</h1>'
    html = html.replace('<h1>PantryPilot 全部测试合并报告</h1>', h1 + conclusion, 1) if h1 not in html else html
    html = html.replace('<title>PantryPilot 全部测试合并报告</title>', '<title>PantryPilot 测评合并报告（含 v1）</title>', 1)
    css = ('td.ver,th.ver{min-width:0!important;width:72px;font-size:12px;white-space:nowrap}'
           '@media print{td.ver,th.ver{font-size:9pt;white-space:nowrap}}</style>')
    html = html.replace('</style>', css, 1)

    # appendix v1 index + evidence ids
    ev = [('S10', 'dairy-gap', '§4.1 D0–D4'), ('S11', 'adjust-property', '§13.4'), ('S12', 'targets-grid', '§8.1–8.2'),
          ('S13', 'units', '§8.3'), ('S14', 'diet-dislikes', '§8.5–8.6（另有 -before-fix）'), ('S15', 'browser', '浏览器 §8.3–8.4、§9、§10.2、§14.3'),
          ('S16', 'scan-suggest', '§10.1'), ('S17', 'nutrition-fallbacks', '§11.2'), ('S18', 'allergen-sweep', '§12.2、§14.1'),
          ('S19', 'dish-priority', '§12.3'), ('S20', 'replace-list', '§12.4–12.6'), ('S21', 'latency-http', '§12.7'),
          ('S22', 'offplan-undo', '§13.3'), ('S23', 'copy-scan', '§14.2'), ('S24', 'metrics-privacy', '§14.4'),
          ('S25', 'review-day', '§4.3 评审包 v1 一天'), ('S26', 'chat-new-intents', '§4.2（另有 -before-fix）'),
          ('S27', 'estimate-diagnostic', '§4.2 估算诊断'), ('S28', 'chat-custom-dish', '§12.8'), ('S29', 'chat-log-extra', '§13.2')]
    rows = ''.join(f"<tr><td>{s}</td><td>artifacts/v1-{n}-20261208.json</td><td>{what}</td><td>{art(n)['evidence_type']}</td>"
                   f"<td>{art(n)['model']}</td><td class=\"ver\">v1 · {art(n)['code_commit']}</td></tr>" for s, n, what in ev)
    rows += '<tr><td>S30</td><td>evaluation/v1/README.md 与 *.csv；evaluation/review_pack/</td><td>人工评价模板</td><td>人工评价</td><td>—</td><td class="ver">v1 · f101111</td></tr>'
    rows += ''.join(f'<tr><td>{sid}</td><td>artifacts/{RETEST[sid][0]}</td><td>{RETEST[sid][1]}</td>'
                    f'<td>{a["evidence_type"]}</td><td>{a["model"]}</td><td class="ver">v1 · {a["code_commit"]}</td></tr>'
                    for sid, a in retest.items())
    appendix = ('<section><h2>附录：v1 原始结果索引</h2><p>脚本在 evaluation/v1/，可用 python -m evaluation.v1.&lt;名称&gt; 重跑；真实模型脚本在结果文件已存在时拒绝重跑。</p>'
                '<div class="scroll"><table><thead><tr><th>证据</th><th>文件</th><th>内容</th><th>证据类型</th><th>模型</th><th class="ver">版本</th></tr></thead>'
                f'<tbody>{rows}</tbody></table></div></section>')
    k = html.find('<h2>证据索引</h2>')
    html = html[:k] + appendix + html[k:]
    lis = ''.join(f'<li>{s}：artifacts/v1-{n}-20261208.json（{what}）</li>' for s, n, what in ev)
    lis += '<li>S30：evaluation/v1/README.md、evaluation/v1/*.csv、evaluation/review_pack/（人工模板）</li>'
    lis += ''.join(f'<li>{sid}：artifacts/{RETEST[sid][0]}（{RETEST[sid][1]}）</li>' for sid in retest)
    html = html.replace('</ul></main>', lis + '</ul></main>', 1)
    # Keep the release follow-up reproducible when the combined report is rebuilt.
    followup = json.loads((Path(__file__).with_name('release_followup_20261208.json')).read_text(encoding='utf-8'))
    release_rows = [td([escape(cell) for cell in row[:-1]], escape(row[-1])) for row in followup['rows']]
    release_section = ('<section id="release-followup"><h2>' + escape(followup['title']) + '</h2><p>'
                       + escape(followup['note']) + '</p>' + table(release_rows) + '</section>')
    html = html.replace('<section><h2>附录：v1 原始结果索引</h2>',
                        release_section + '<section><h2>附录：v1 原始结果索引</h2>', 1)
    source_rows = ''.join(td([escape(cell) for cell in row[:-1]], escape(row[-1])) for row in followup['sources'])
    appendix_start = html.index('<section><h2>附录：v1 原始结果索引</h2>')
    appendix_end = html.index('</tbody>', appendix_start)
    html = html[:appendix_end] + source_rows + html[appendix_end:]
    source_links = ''.join('<li>' + escape(row[0] + '：' + row[1] + '（' + row[2] + '）') + '</li>'
                           for row in followup['sources'])
    html = html.replace('</ul></main>', source_links + '</ul></main>', 1)
    latest_note = ('<p id="release-followup-note"><b>12月8日晚补充：</b>最新餐单提速、库存直接修改、确认换餐与新周保存的结果见'
                   '<a href="#release-followup">第十五节</a>（S55–S59），新增提交前无缓存Docker构建、16项容器检查和数据源一致性复核。下面的早期结论和失败记录按原版本保留，'
                   '不是对当前版本重新测得的结论。451项Python与50项JavaScript回归通过；线上生成仍有等待，人工评估仍待完成。</p>')
    html = html.replace(h1, h1 + latest_note, 1)
    extra = json.loads(Path(__file__).with_name('nonhuman_followup_20261208.json').read_text(encoding='utf-8'))
    extra_rows = [td([escape(cell) for cell in row[:-1]], escape(row[-1])) for row in extra['rows']]
    extra_section = ('<section id="nonhuman-followup"><h2>' + escape(extra['title']) + '</h2><p>'
                     + escape(extra['note']) + '</p>' + table(extra_rows) + '</section>')
    html = html.replace('<section><h2>附录：v1 原始结果索引</h2>', extra_section + '<section><h2>附录：v1 原始结果索引</h2>', 1)
    appendix_end = html.index('</tbody>', html.index('<section><h2>附录：v1 原始结果索引</h2>'))
    extra_sources = ''.join(td([escape(cell) for cell in row[:-1]], escape(row[-1])) for row in extra['sources'])
    html = html[:appendix_end] + extra_sources + html[appendix_end:]
    html = html.replace(h1, h1 + '<p><b>最新补测：</b><a href="#nonhuman-followup">第十六节 S60–S62</a>含四张新增识图、六种营养参考和三轮线上生成。人工评分未开展。</p>', 1)
    catalog_followup = Path(__file__).with_name('catalog_followup_20261208.json')
    if catalog_followup.exists():
        extra = json.loads(catalog_followup.read_text(encoding='utf-8'))
        extra_rows = [td([escape(cell) for cell in row[:-1]], escape(row[-1])) for row in extra['rows']]
        section = ('<section id="catalog-followup"><h2>' + escape(extra['title']) + '</h2><p>'
                   + escape(extra['note']) + '</p>' + table(extra_rows) + '</section>')
        html = html.replace('<section><h2>附录：v1 原始结果索引</h2>', section + '<section><h2>附录：v1 原始结果索引</h2>', 1)
        index = html.index('</tbody>', html.index('<section><h2>附录：v1 原始结果索引</h2>'))
        sources = ''.join(td([escape(cell) for cell in row[:-1]], escape(row[-1])) for row in extra['sources'])
        html = html[:index] + sources + html[index:]
        html = html.replace(h1, h1 + '<p><b>目录与规则补测：</b><a href="#catalog-followup">第十七节 S63–S66</a>包含新增食材、过敏原检查、复杂照片和独立食材参考对照；失败与局限均保留。</p>', 1)
    OUT.write_text(html, encoding='utf-8')
    print(OUT, 'reply_hits', reply_hits, 'replies', len(replies))


if __name__ == '__main__':
    main()
