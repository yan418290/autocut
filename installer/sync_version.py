#!/usr/bin/env python3
"""版本号同步：以 backend/__init__.py 的 __version__ 为唯一来源。

把版本号写入 installer/windows/version_info.txt（PyInstaller 的版本资源），
并只向 stdout 打印版本号本身，方便构建脚本与 CI 直接取值：

    version = python installer/sync_version.py        # 同步 + 打印
    python installer/sync_version.py --check          # 只打印，不写文件
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'backend' / '__init__.py'
TARGET = ROOT / 'installer' / 'windows' / 'version_info.txt'

VERSION_RE = re.compile(r"""^__version__\s*=\s*['"]([^'"]+)['"]""", re.M)


def read_version() -> str:
    match = VERSION_RE.search(SOURCE.read_text(encoding='utf-8'))
    if not match:
        raise SystemExit(f'未能从 {SOURCE} 解析 __version__')
    return match.group(1)


def sync(version: str) -> None:
    raw = TARGET.read_bytes()
    encoding = 'utf-8-sig' if raw.startswith(b'\xef\xbb\xbf') else 'utf-8'
    text = raw.decode(encoding)
    numbers = [int(part) if part.isdigit() else 0 for part in version.split('.')]
    numbers += [0] * (4 - len(numbers))
    tuple_text = '({}, {}, {}, {})'.format(*numbers[:4])
    text = re.sub(r'(filevers|prodvers)=\([^)]*\)', lambda m: f'{m.group(1)}={tuple_text}', text)
    for field in ('FileVersion', 'ProductVersion'):
        text = re.sub(rf"('{field}',\s*)'[^']*'", rf"\g<1>'{version}'", text)
    TARGET.write_bytes(text.encode(encoding))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--check', action='store_true', help='只校验并打印版本号，不修改文件')
    args = parser.parse_args()
    version = read_version()
    if not args.check:
        sync(version)
    print(version)
    return 0


if __name__ == '__main__':
    sys.exit(main())
