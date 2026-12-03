"""Create a clean, self-contained team snapshot, without private state or runtimes."""
import hashlib
import html
import json
import re
import shutil
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / '共享成果'
NAME = 'PantryPilot_组内交接_2026-12-03'
SOURCE_DIRS = ('app','static','data','data_import','evaluation','tests','research','scripts')
ROOT_FILES = ('.gitignore','.dockerignore','Dockerfile','compose.yaml','requirements.txt',
              'requirements-dev.txt','README.md','VERIFICATION.md','开始使用.md','setup.ps1','start.ps1')
EVIDENCE = ('browser-check.json','browser-desktop.png','browser-mobile.png','docker-verification.json',
            'evaluation.json','evaluation-with-tools.json','promoted-ai-check.json','promoted-http-check.json')


def render(markdown):
    """Small static renderer for this known handoff text; no remote dependencies."""
    def inline(s):
        s=html.escape(s)
        s=re.sub(r'\*\*(.+?)\*\*',r'<strong>\1</strong>',s)
        return re.sub(r'`([^`]+)`',r'<code>\1</code>',s)
    output=[]; code=[]; fenced=False; table=False
    for line in markdown.splitlines():
        if line.startswith('```'):
            if fenced:
                output.append('<pre><code>'+html.escape('\n'.join(code))+'</code></pre>');code=[]
            fenced=not fenced
            continue
        if fenced:
            code.append(line);continue
        if table and not line.startswith('|'):
            output.append('</tbody></table></div>');table=False
        if line.startswith('|'):
            if re.fullmatch(r'[| :\-]+',line): continue
            if not table: output.append('<div class="table"><table><tbody>');table=True
            output.append('<tr>'+''.join('<td>'+inline(c.strip())+'</td>' for c in line.strip('|').split('|'))+'</tr>')
        elif line.startswith('#'):
            level=min(4,len(line)-len(line.lstrip('#')))
            output.append(f'<h{level}>'+inline(line.lstrip('#').strip())+f'</h{level}>')
        elif line.strip(): output.append('<p>'+inline(line)+'</p>')
    if table: output.append('</tbody></table></div>')
    return ''.join(output)


def main():
    OUT.mkdir(exist_ok=True)
    name=NAME; version=1
    while (OUT/name).exists() or (OUT/(name+'.zip')).exists():
        version+=1; name=f'{NAME}_v{version}'
    bundle=OUT/name; project=bundle/'project'; project.mkdir(parents=True)
    ignore=shutil.ignore_patterns('__pycache__','.pytest_cache','*.pyc','*.log','.env','.env.*')
    for directory in SOURCE_DIRS:
        shutil.copytree(ROOT/directory,project/directory,ignore=ignore)
    for file in ROOT_FILES: shutil.copy2(ROOT/file,project/file)
    (project/'docs').mkdir()
    for path in (ROOT/'docs').glob('*.md'):
        if path.name!='progress.md': shutil.copy2(path,project/'docs'/path.name)
    (project/'artifacts').mkdir()
    for file in EVIDENCE: shutil.copy2(ROOT/'artifacts'/file,project/'artifacts'/file)
    content=(ROOT/'docs/组内交接说明_2026-12-03.md').read_text(encoding='utf-8')
    css='''body{font:16px/1.75 system-ui,"Microsoft YaHei",sans-serif;color:#253347;background:#f2f5f8;margin:0}main{max-width:1080px;margin:32px auto;background:white;padding:40px 52px;border-radius:12px}h1{font-size:30px;color:#123c59}h2{color:#123c59;border-bottom:1px solid #dbe5eb;padding-top:20px}h3{color:#17696d}p{margin:.7em 0}code{font-size:.9em;background:#edf3f6;padding:2px 5px;border-radius:3px;overflow-wrap:anywhere}pre{background:#172d40;color:#f5faff;padding:18px;border-radius:6px;overflow:auto}pre code{background:transparent;padding:0;color:inherit}.table{overflow:auto}table{border-collapse:collapse;font-size:15px;width:100%}td{border:1px solid #dce5ed;padding:10px;vertical-align:top}tr:first-child{font-weight:700;background:#ecf3f6}.intro{padding:18px;background:#e5f3f0;border-left:4px solid #248477}@media(max-width:700px){main{margin:0;padding:22px}h1{font-size:25px}}'''
    intro='<p class="intro"><strong>从这里开始：</strong>源码和资料都在旁边的 <code>project</code> 文件夹。本页是交接文档，实际App需按下方步骤启动。模型不在ZIP内；本包不包含个人保存的餐单。</p>'
    (bundle/'先读我_组内交接.html').write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>PantryPilot 组内交接</title><style>'+css+'</style><main>'+intro+render(content)+'</main></html>',encoding='utf-8')
    (bundle/'先读我.txt').write_text('PantryPilot 当前成果共享包 — 2026-12-03\n\n1. 双击“先读我_组内交接.html”阅读完整交接。\n2. 源码、数据、测试、证据在 project 文件夹。\n3. 在 project 中运行 docker compose up --build -d app，可先用不需要模型的结构化功能。\n4. AI需另下载约1.12GB模型：python scripts/download_model.py，然后 docker compose --profile ai up --build -d。\n5. 模型、虚拟环境、个人保存状态、账号密钥、Git历史不在此包。\n6. PACKAGE_CHECK.json 是分享包解压验证；MANIFEST_SHA256.json 用于文件完整性检查。\n\n原始网页的 localhost 地址仅在运行服务的电脑本机有效，不能直接发给其他电脑作为在线共享链接。\n',encoding='utf-8-sig')
    (bundle/'可直接发群里的说明.txt').write_text('我把目前的PantryPilot项目成果整理成共享包了，解压后先看“先读我_组内交接.html”。里面有代码、已经接入网页的数据、60条菜谱复核结果、真实测试和AI运行证据，以及启动方法。当前网页有23个可选餐单，已支持营养/预算检查、库存扣减和采购清单；默认价格还是课堂估算，小模型推荐的多样性仍需改进。模型约1.12GB没放进压缩包，按说明可以免费下载。大家先各自确认能否跑起来，再一起分配数据、算法、工程和报告的后续工作。\n',encoding='utf-8-sig')
    manifest={p.relative_to(bundle).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(bundle.rglob('*')) if p.is_file()}
    (bundle/'MANIFEST_SHA256.json').write_text(json.dumps({'snapshot_date':'2026-12-03','files':manifest},ensure_ascii=False,indent=2),encoding='utf-8')
    archive=OUT/(name+'.zip')
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(bundle.rglob('*')):
            if p.is_file(): z.write(p,Path(name)/p.relative_to(bundle))
    print(json.dumps({'folder':str(bundle),'zip':str(archive),'files':len(manifest)+1,'zip_MB':round(archive.stat().st_size/1048576,2)},ensure_ascii=False))


if __name__=='__main__': main()
