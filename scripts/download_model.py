"""Portable model setup for Docker; no paid API, account or Vulkan runtime.

Run from any directory with Python 3.12+: python scripts/download_model.py
An existing correct model is reused. A wrong existing file is never overwritten.
"""
import argparse
import hashlib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = 'qwen2.5-1.5b-instruct-q4_k_m.gguf'
URL = 'https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/main/' + NAME
SHA256 = '6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e'


def checksum(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify-only', action='store_true')
    args = parser.parse_args()
    destination = ROOT / 'models' / NAME
    if destination.exists():
        if checksum(destination) != SHA256:
            raise SystemExit('Existing model checksum differs. Inspect it manually; nothing was overwritten.')
        print('Verified existing model:', NAME)
        return
    if args.verify_only:
        raise SystemExit('Model not included in the share package. Run without --verify-only to download it.')
    destination.parent.mkdir(parents=True, exist_ok=True)
    partial = destination.with_suffix('.gguf.partial')
    if partial.exists():
        raise SystemExit('A previous partial download exists. Inspect/remove that .partial file before retrying.')
    print('Downloading approximately 1.12 GB from the official Qwen repository...', flush=True)
    with urllib.request.urlopen(URL, timeout=120) as response, partial.open('xb') as output:
        count = 0
        while chunk := response.read(8 * 1024 * 1024):
            output.write(chunk)
            count += len(chunk)
            if count % (64 * 1024 * 1024) == 0:
                print(f'{count / 1024**2:.0f} MiB downloaded', flush=True)
    if checksum(partial) != SHA256:
        raise SystemExit('Downloaded checksum mismatch. Kept .partial for inspection; do not use it.')
    partial.rename(destination)
    print('Model downloaded and SHA256 verified. Next: docker compose --profile ai up --build -d')


if __name__ == '__main__':
    main()
