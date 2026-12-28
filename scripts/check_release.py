"""Validate deploy/VERSION against the installable and documented release."""
import ast
import json
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def check(root=ROOT, tag=None):
    def read(path):
        return (root / path).read_text(encoding='utf-8')

    version = read('deploy/VERSION').strip()
    if not re.fullmatch(r'\d+\.\d+\.\d+(?:-(?:rc|alpha|beta)\.\d+)?', version):
        raise ValueError('Invalid deploy/VERSION')
    if tag is not None and tag != 'v' + version:
        raise ValueError('Tag does not match deploy/VERSION')
    lock = json.loads(read('frontend/package-lock.json'))
    packages = tomllib.loads(read('uv.lock'))['package']
    versions = {
        'pyproject.toml': tomllib.loads(read('pyproject.toml'))['project']['version'],
        'uv.lock': next(p['version'] for p in packages if p['name'] == 'paperbox'),
        'app/__init__.py': ast.literal_eval(re.search(r'^__version__ = (.+)$', read('app/__init__.py'), re.M)[1]),
        'frontend/package.json': json.loads(read('frontend/package.json'))['version'],
        'frontend/package-lock.json': lock['version'],
        'frontend lock root': lock['packages']['']['version'],
    }
    for name, value in versions.items():
        if value != version:
            raise ValueError(f'{name}: {value} != {version}')
    for name in ('deploy/compose.yaml', 'docker-compose.yml', 'deploy/.env.example'):
        for service in ('api', 'webui'):
            if re.findall(rf'paperbox/{service}:([^}}\s]+)', read(name)) != [version]:
                raise ValueError(f'{name}: expected {service}:{version}')
    if f'当前版本 **{version}**' not in read('README.md'):
        raise ValueError(f'README.md: expected {version}')
    if not re.search(r'(?:对应|适用)版本[： ]\*\*' + re.escape(version) + r'\*\*', read('UserManual.md')[:200]):
        raise ValueError(f'UserManual.md: expected {version}')
    if read('CHANGELOG.md').split('\n## ', 1)[1].splitlines()[0] != f'[{version}]':
        raise ValueError('Missing current CHANGELOG entry')
    return version


if __name__ == '__main__':
    print(check(tag=sys.argv[1] if len(sys.argv) > 1 else None))
