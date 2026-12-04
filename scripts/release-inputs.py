"""Create or verify the canonical annotation on a build tag (never push)."""
import os
import re
import subprocess
import sys
import tempfile

REPOS = {
    'llvm-project': 'blacksnowprinces/llvm-project',
    'musl': 'LinxISA/linx-musl',
    'jemalloc': 'LinxISA/jemalloc',
    'linux-linxisa': 'LinxISA/linux',
    'Linx-TileOP-API': 'LinxISA/Linx-TileOP-API',
}
SHA = r'[0-9a-f]{40}'


def git(*args, cwd=None):
    return subprocess.check_output(['git', *args], cwd=cwd).decode('ascii')


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def safe(name):
    require(re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/+\-]{0,199}', name), 'Unsafe ref name')
    git('check-ref-format', 'refs/tags/' + name)
    return name


def fetch_commit(url, ref, expected=None):
    with tempfile.TemporaryDirectory() as tmp:
        git('init', '-q', '--bare', tmp)
        git('fetch', '-q', '--no-tags', '--depth=1', '--filter=tree:0', url, ref, cwd=tmp)
        sha = git('rev-parse', '--verify', 'FETCH_HEAD^{commit}', cwd=tmp).strip()
        require(re.fullmatch(SHA, sha) and expected in (None, sha), 'Component commit mismatch')
        return sha


def resolve(name, value):
    value = safe(value)
    url = 'https://github.com/' + REPOS[name] + '.git'
    if name == 'llvm-project':
        return fetch_commit(url, 'refs/tags/' + value)
    if re.fullmatch(SHA, value.lower()):
        return fetch_commit(url, value.lower(), value.lower())
    refs = [value] if value.startswith(('refs/heads/', 'refs/tags/')) else [p + value for p in ('refs/heads/', 'refs/tags/')]
    rows = [line.split('\t') for line in git('ls-remote', '--refs', url, *refs).splitlines()]
    matches = [(oid, ref) for oid, ref in rows if ref in refs]
    require(len(matches) == 1, 'Missing or ambiguous component ref: ' + value)
    oid, ref = matches[0]
    # Fetch the advertised object, not the mutable name a second time.
    return fetch_commit(url, oid)


def main(mode):
    tag = safe(os.environ['BUILD_TAG'])
    require(tag.startswith('v'), 'Expected v* build tag')
    recipe = git('rev-parse', 'HEAD').strip()
    require(recipe == os.environ['GITHUB_SHA'], 'Wrong recipe checkout')
    prefix = f'linx-build-v1\nrecipe {recipe}\n# llvm_tag '
    if mode == 'prepare':
        llvm = safe(os.environ['LLVM_TAG'])
        values = [llvm] + [os.environ[k] for k in ('MUSL_REF', 'JEMALLOC_REF', 'LINUX_REF', 'TILEOP_REF')]
        body = prefix + llvm + '\n'
        for name, value in zip(REPOS, values):
            body += f'{name} {resolve(name, value)}\n'
        git('-c', 'user.name=Release preparation', '-c', 'user.email=release@users.noreply.github.com', 'tag', '-a', '--cleanup=verbatim', '-m', body, tag, recipe)
        return
    require(mode == 'verify', 'Unknown mode')
    ref = 'refs/tags/' + tag
    require(git('cat-file', '-t', ref) == 'tag\n', 'Annotated tag required')
    header, body = git('cat-file', 'tag', ref).split('\n\n', 1)
    require(header.splitlines()[:3] == ['object ' + recipe, 'type commit', 'tag ' + tag], 'Wrong tag target or name')
    pattern = re.escape(prefix) + r'([^\n]+)\n' + ''.join(re.escape(n) + f' ({SHA})\n' for n in REPOS)
    match = re.fullmatch(pattern, body)
    require(match, 'Malformed or incomplete release manifest')
    llvm, *pins = match.groups()
    safe(llvm)
    for (name, repo), pin in zip(REPOS.items(), pins):
        fetch_commit('https://github.com/' + repo + '.git', 'refs/tags/' + llvm if name == 'llvm-project' else pin, pin)
    print(body.split('\n', 2)[2], end='')


if __name__ == '__main__':
    main(sys.argv[1])
