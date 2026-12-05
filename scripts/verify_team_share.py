"""Validate a produced share ZIP by extracting and running its own tests/data checks."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path


def write(path, data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('archive',type=Path)
    args=parser.parse_args()
    archive=args.archive.resolve(); bundle=archive.with_suffix('')
    assert archive.is_file() and bundle.is_dir()
    verify=archive.parent/'_verification'/archive.stem
    verify.mkdir(parents=True,exist_ok=False)
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for name in z.namelist():
            assert (verify/name).resolve().is_relative_to(verify.resolve())
            assert not ({'.venv','.runtime','.git','models','state','__pycache__','.pytest_cache'} & set(Path(name).parts)), name
            assert (not Path(name).name.startswith('.env') or Path(name).name == '.env.example') and not name.endswith('.log'), name
        z.extractall(verify)
    snapshot=verify/archive.stem
    manifest=json.loads((snapshot/'MANIFEST_SHA256.json').read_text(encoding='utf-8'))
    for name,expected in manifest['files'].items():
        assert hashlib.sha256((snapshot/name).read_bytes()).hexdigest()==expected,name
    project=snapshot/'project'
    tests=subprocess.run([sys.executable,'-X','utf8','-m','pytest','-q'],cwd=project,capture_output=True,text=True,encoding='utf-8')
    print(tests.stdout,flush=True)
    if tests.returncode:
        raise SystemExit(tests.stderr or 'Packaged tests failed')
    count=re.search(r'(\d+) passed',tests.stdout)
    assert count and int(count.group(1)) > 0
    tests_passed = int(count.group(1))
    check=subprocess.run([sys.executable,'-X','utf8','-m','data_import.verify_library'],cwd=project,capture_output=True,text=True,encoding='utf-8')
    if check.returncode: raise SystemExit(check.stdout+check.stderr)
    data=json.loads(check.stdout)
    assert data['selectable_meal_options'] > 0 and data['explicitly_reviewed_sources'] > 0
    report={'checked_at_utc':datetime.now(timezone.utc).isoformat(), 'zip_crc':'passed',
        'extracted_file_hashes_verified':len(manifest['files']), 'private_state_and_runtime_exclusion':'passed',
        'tests_on_extracted_package':{'command':'python -m pytest -q','exit_code':0,'passed':tests_passed},
        'source_and_catalog_check':data,
        'environment_note':'Extracted snapshot tested on the current Windows host using its existing Python 3.12 environment. This is not a clean dependency reinstall or an independent Mac/Linux test.',
        'model_note':'No live model inference performed. GLM credentials and optional local-model weights are excluded.',
        'external_send':'No files sent to other people or uploaded to external services.'}
    write(bundle/'PACKAGE_CHECK.json',report)
    final_manifest={p.relative_to(bundle).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(bundle.rglob('*')) if p.is_file() and p.name!='MANIFEST_SHA256.json'}
    write(bundle/'MANIFEST_SHA256.json',{'snapshot_date':manifest['snapshot_date'],'files':final_manifest})
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in sorted(bundle.rglob('*')):
            if p.is_file():z.write(p,Path(archive.stem)/p.relative_to(bundle))
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        for relative,expected in final_manifest.items():
            assert hashlib.sha256(z.read(archive.stem+'/'+relative)).hexdigest()==expected,relative
    print(json.dumps({'verified_zip':str(archive),'zip_MB':round(archive.stat().st_size/1048576,2),
                      'files':len(final_manifest)+1,'tests_passed':tests_passed,'all_hashes_verified':True},ensure_ascii=False),flush=True)


if __name__=='__main__':main()
