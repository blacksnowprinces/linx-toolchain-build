"""Create or verify the canonical annotation on a build tag (never push).

Component repositories and their default branches come from the `sync_repo`
calls in scripts/init-src.sh, so local builds and release tagging always agree.
"""
from pathlib import Path
import os
import re
import subprocess
import sys
import tempfile

INPUT_ENVS = (
    ('llvm-project', 'LLVM_TAG'),
    ('musl', 'MUSL_TAG'),
    ('jemalloc', 'JEMALLOC_TAG'),
    ('linux-linxisa', 'LINUX_TAG'),
    ('Linx-TileOP-API', 'TILEOP_TAG'),
)
SHA = r'[0-9a-f]{40}'
REF_TOKEN = r'[A-Za-z0-9][A-Za-z0-9._/+\-]{0,199}'
SYNC_REPO = re.compile(r'^sync_repo\s+"([^"]+)"\s+"([^"]+)"\s+"([^"]+)"\s*$', re.M)


def git(*args, cwd=None):
    return subprocess.check_output(['git', *args], cwd=cwd).decode('ascii')


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def load_components():
    script = Path(__file__).resolve().with_name('init-src.sh')
    entries = SYNC_REPO.findall(script.read_text(encoding='utf-8'))
    require(len(entries) == len(INPUT_ENVS), f'Expected {len(INPUT_ENVS)} sync_repo lines in {script.name}, found {len(entries)}')
    components = {}
    for name, url, branch in entries:
        require(name not in components, f'Duplicate component in {script.name}: {name}')
        components[name] = (url, branch)
    expected = tuple(name for name, _ in INPUT_ENVS)
    require(tuple(components) == expected, f'Component list in {script.name} does not match release inputs')
    return components


def safe_tag(name, label='tag'):
    require(re.fullmatch(REF_TOKEN, name), f'Unsafe {label} name: {name!r}')
    require(not name.startswith('refs/'), f'Enter bare {label} name without refs/ prefix: {name}')
    git('check-ref-format', 'refs/tags/' + name)
    return name


def safe_branch(name):
    require(re.fullmatch(REF_TOKEN, name), f'Unsafe branch name: {name!r}')
    git('check-ref-format', 'refs/heads/' + name)
    return name


def current_branch():
    return os.environ.get('GITHUB_REF_NAME') or git('rev-parse', '--abbrev-ref', 'HEAD').strip()


def fetch_commit(url, ref, expected=None):
    with tempfile.TemporaryDirectory() as tmp:
        git('init', '-q', '--bare', tmp)
        git('fetch', '-q', '--no-tags', '--depth=1', '--filter=tree:0', url, ref, cwd=tmp)
        sha = git('rev-parse', '--verify', 'FETCH_HEAD^{commit}', cwd=tmp).strip()
        require(re.fullmatch(SHA, sha) and expected in (None, sha), 'Component commit mismatch')
        return sha


def resolve_component(name, url, default_branch, raw_tag):
    tag = raw_tag.strip()
    if not tag:
        branch = safe_branch(default_branch)
        target_ref = 'refs/heads/' + branch
    else:
        tag = safe_tag(tag, f'{name} tag')
        target_ref = 'refs/tags/' + tag
    rows = [line.split('\t') for line in git('ls-remote', '--refs', url, target_ref).splitlines() if line.strip()]
    matches = [oid for oid, ref in rows if ref == target_ref]
    if len(matches) != 1:
        branch = current_branch()
        context = (
            f'\n  workflow branch: {branch}\n'
            f'  resolved repo:   {url}\n'
            f'  default ref:     refs/heads/{default_branch}'
        )
        if tag:
            raise SystemExit(
                f'Tag {tag!r} not found in component {name!r}.{context}\n'
                f'Tip: components resolve against the repo mapped by the selected branch '
                f'({branch}). If {tag!r} only exists in another track, re-run the workflow '
                f'from the branch of that track.'
            )
        raise SystemExit(f'Default branch {default_branch!r} not found in component {name!r}.{context}')
    # Fetch and peel the ref (handles both lightweight and annotated component tags).
    sha = fetch_commit(url, target_ref)
    return target_ref, sha


def find_build_tag(tag):
    if git('tag', '--list', tag).strip():
        return 'locally'
    if git('ls-remote', '--refs', 'origin', 'refs/tags/' + tag).strip():
        return 'on origin'
    return None


def write_preview(tag, recipe, resolved):
    lines = [
        f'### Release Preparation: `{tag}`',
        '',
        f'- **Build recipe commit**: `{recipe}`',
        '',
        '| Component | Source Ref | Resolved Commit |',
        '| --- | --- | --- |',
    ]
    for name, source_ref, sha in resolved:
        lines.append(f'| `{name}` | `{source_ref}` | `{sha}` |')
    summary_md = '\n'.join(lines) + '\n'
    print(summary_md, end='')
    summary_path = os.environ.get('GITHUB_STEP_SUMMARY')
    if summary_path:
        with open(summary_path, 'a', encoding='utf-8') as fh:
            fh.write(summary_md)


def main(mode):
    components = load_components()
    tag = safe_tag(os.environ['BUILD_TAG'].strip(), 'build_tag')
    require(tag.startswith('v'), 'Expected v* build tag')
    recipe = git('rev-parse', 'HEAD').strip()
    require(recipe == os.environ['GITHUB_SHA'], 'Wrong recipe checkout')
    header_prefix = f'linx-build-v1\nrecipe {recipe}\n'

    if mode == 'prepare':
        conflict = find_build_tag(tag)
        if conflict:
            raise SystemExit(
                f'Build tag {tag!r} already exists {conflict}. '
                'Release tags are immutable: delete the old tag explicitly before republishing.'
            )
        resolved = []
        ref_lines = []
        pin_lines = []
        for name, env_key in INPUT_ENVS:
            url, default_branch = components[name]
            source_ref, sha = resolve_component(name, url, default_branch, os.environ.get(env_key, ''))
            resolved.append((name, source_ref, sha))
            ref_lines.append(f'# source {name} {source_ref}\n')
            pin_lines.append(f'{name} {sha}\n')
        body = header_prefix + ''.join(ref_lines) + ''.join(pin_lines)
        write_preview(tag, recipe, resolved)
        git(
            '-c', 'user.name=Release preparation',
            '-c', 'user.email=release@users.noreply.github.com',
            'tag', '-a', '--cleanup=verbatim', '-m', body, tag, recipe,
        )
        return

    require(mode == 'verify', 'Unknown mode')
    remote_ref = 'refs/tags/' + tag
    ref = 'refs/linx-release/verify'
    git('fetch', '-q', '--no-tags', 'origin', '+' + remote_ref + ':' + ref)
    require(git('cat-file', '-t', ref) == 'tag\n', 'Annotated tag required')
    header, body = git('cat-file', 'tag', ref).split('\n\n', 1)
    require(header.splitlines()[:3] == ['object ' + recipe, 'type commit', 'tag ' + tag], 'Wrong tag target or name')
    pattern = (
        re.escape(header_prefix)
        + ''.join(rf'# source {re.escape(name)} (refs/(?:heads|tags)/{REF_TOKEN})\n' for name in components)
        + ''.join(rf'{re.escape(name)} ({SHA})\n' for name in components)
    )
    match = re.fullmatch(pattern, body)
    require(match, 'Malformed or incomplete release manifest')
    groups = match.groups()
    count = len(components)
    source_refs = groups[:count]
    pins = groups[count:]
    for (name, (url, _)), source_ref, pin in zip(components.items(), source_refs, pins):
        if source_ref.startswith('refs/tags/'):
            safe_tag(source_ref[len('refs/tags/'):], f'{name} tag')
            fetch_commit(url, source_ref, pin)
        else:
            safe_branch(source_ref[len('refs/heads/'):])
            fetch_commit(url, pin, pin)
    print(body.split('\n', 2)[2], end='')


if __name__ == '__main__':
    main(sys.argv[1])
