"""Create a clean, self-contained team snapshot, without private state or runtimes."""
import hashlib
import html
import json
import re
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parent / 'team-share'
SNAPSHOT_DATE = datetime.now(timezone.utc).date().isoformat()
NAME = f'PantryPilot_{SNAPSHOT_DATE}'
SOURCE_DIRS = ('app','static','data','data_import','evaluation','tests','research','scripts')
ROOT_FILES = ('.gitignore','.dockerignore','Dockerfile','compose.yaml','requirements.txt',
              'requirements-dev.txt','README.md','VERIFICATION.md','QUICKSTART.md',
              'CONTRIBUTING.md','.env.example','render.yaml','setup.ps1','start.ps1')
EVIDENCE = ('browser-check.json','browser-desktop.png','browser-mobile.png','docker-verification.json',
            'evaluation.json','evaluation-with-tools.json','promoted-ai-check.json','promoted-http-check.json',
            'glm-text-smoke-20261203T214102Z.json')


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
    shutil.copytree(ROOT/'docs', project/'docs',
                    ignore=shutil.ignore_patterns('progress.md', 'superpowers'))
    (project/'artifacts').mkdir()
    for file in EVIDENCE: shutil.copy2(ROOT/'artifacts'/file,project/'artifacts'/file)
    content=(ROOT/'docs/team-guide.md').read_text(encoding='utf-8')
    css='''body{font:16px/1.75 system-ui,"Microsoft YaHei",sans-serif;color:#253347;background:#f2f5f8;margin:0}main{max-width:1080px;margin:32px auto;background:white;padding:40px 52px;border-radius:12px}h1{font-size:30px;color:#123c59}h2{color:#123c59;border-bottom:1px solid #dbe5eb;padding-top:20px}h3{color:#17696d}p{margin:.7em 0}code{font-size:.9em;background:#edf3f6;padding:2px 5px;border-radius:3px;overflow-wrap:anywhere}pre{background:#172d40;color:#f5faff;padding:18px;border-radius:6px;overflow:auto}pre code{background:transparent;padding:0;color:inherit}.table{overflow:auto}table{border-collapse:collapse;font-size:15px;width:100%}td{border:1px solid #dce5ed;padding:10px;vertical-align:top}tr:first-child{font-weight:700;background:#ecf3f6}.intro{padding:18px;background:#e5f3f0;border-left:4px solid #248477}@media(max-width:700px){main{margin:0;padding:22px}h1{font-size:25px}}'''
    intro='<p class="intro"><strong>Start here:</strong> Source code and data are in the <code>project</code> folder. Follow QUICKSTART.md to run the app. Model weights, credentials and personal saved plans are excluded.</p>'
    (bundle/'START_HERE.html').write_text('<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>PantryPilot project guide</title><style>'+css+'</style><main>'+intro+render(content)+'</main></html>',encoding='utf-8')
    (bundle/'START_HERE.txt').write_text(
        'PantryPilot project snapshot\n\n'
        '1. Read START_HERE.html and project/QUICKSTART.md.\n'
        '2. Code, reviewed data, tests and evidence are in project/.\n'
        '3. Copy project/.env.example to project/.env and configure a standard BigModel key for AI features.\n'
        '4. Run docker compose up --build -d app from project/. Manual tools work without a key.\n'
        '5. Credentials, local state, model weights, virtual environments and Git history are excluded.\n'
        '6. MANIFEST_SHA256.json records file hashes. PACKAGE_CHECK.json exists only after verification.\n\n'
        'A localhost URL works only on the computer running the app; use the hosted URL for remote access.\n',
        encoding='utf-8')
    manifest={p.relative_to(bundle).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(bundle.rglob('*')) if p.is_file()}
    (bundle/'MANIFEST_SHA256.json').write_text(json.dumps({'snapshot_date':SNAPSHOT_DATE,'files':manifest},ensure_ascii=False,indent=2),encoding='utf-8')
    archive=OUT/(name+'.zip')
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(bundle.rglob('*')):
            if p.is_file(): z.write(p,Path(name)/p.relative_to(bundle))
    print(json.dumps({'folder':str(bundle),'zip':str(archive),'files':len(manifest)+1,'zip_MB':round(archive.stat().st_size/1048576,2)},ensure_ascii=False))


if __name__=='__main__': main()
