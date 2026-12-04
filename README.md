# Linx Toolchain Build

This repository contains the top-level build flow for the Linx LLVM + musl toolchain.

This is the **0.59** build track. See [VERSIONS.md](VERSIONS.md) for both
matched component sets, source commit records, and switching instructions.

## Components

`make init-src` creates `src/` and checks out the required component repositories:

| Directory | Repository | Branch |
| --- | --- | --- |
| `src/llvm-project` | `https://github.com/blacksnowprinces/llvm-project.git` | `0.59` |
| `src/musl` | `https://github.com/LinxISA/linx-musl.git` | `0.59` |
| `src/jemalloc` | `https://github.com/LinxISA/jemalloc.git` | `linx` |
| `src/linux-linxisa` | `https://github.com/LinxISA/linux.git` | `main` |
| `src/Linx-TileOP-API` | `https://github.com/LinxISA/Linx-TileOP-API.git` | `0.59` |

## Quick Start

Install the host build tools first:

```sh
sudo apt-get install -y git make cmake ninja-build gcc g++ python3 autoconf m4
```

Initialize component sources:

```sh
make init-src
```

Build the `linx64v5-linux-musl` toolchain:

```sh
make WITH_TARGET=linx64v5-linux-musl
```

Package the build output:

```sh
make package
```

The default install tree is `output/linx_blockisa_llvm_musl`, and the package is written to:

```text
output/linx_blockisa_llvm_musl.tar.gz
```

Only `WITH_TARGET=linx64v5-linux-musl` is supported by the top-level Makefile.

## Releases

Pushing a tag `v*` triggers the GitHub Actions workflows in `.github/workflows/`:

- `build-toolchain-linux.yml` — builds for `x86_64` and `aarch64` Linux hosts
- `build-toolchain-mac.yml` — builds for macOS (Apple Silicon, experimental)

The **Linux test workflow** publishes to `blacksnowprinces/llvm-project`, on
its LLVM release tag rather than the build repository's tag. Before pushing a
`v*` build tag, commit a root `sources.lock` with one `<directory-name> <40-character lowercase commit SHA>`
line for each of the five components above (omit `src/`), plus a metadata line
such as `# llvm_tag linxisa-v0.59.9001`. The locked LLVM commit must be on the
personal repository's `0.59` branch. Manually push the target LLVM tag to
`blacksnowprinces/llvm-project` before refreshing the lock. A missing tag or
one that resolves to a different commit stops the workflow before either Linux
build starts. The release job checks the tag again before uploading packages;
it never creates or moves LLVM tags. A manual run on a tag uses the same release
flow; scheduled and manual branch runs resolve branch heads and do not publish.

For example, build tag `v2026.06.25` adds these assets to the locked LLVM release:

```text
linx_blockisa_llvm_musl-v2026.06.25-x86_64-linux.tar.gz
linx_blockisa_llvm_musl-v2026.06.25-aarch64-linux.tar.gz
```

The separate experimental macOS workflow uses `linx_blockisa_llvm_musl-arm64-macos.tar.gz`.

To refresh the lock intentionally (Git Bash, from the build repository root), specify the existing LLVM tag. The lock uses the commit it points to, peeling annotated tags. A missing tag or failed remote query aborts the refresh without replacing `sources.lock`. Review all changed pins before committing:

```sh
LLVM_SOURCE_TAG=linxisa-v0.59.9001 SOURCE_MODE=update-lock bash scripts/init-src.sh > sources.lock.new && mv sources.lock.new sources.lock
git diff -- sources.lock
```

To trigger the Linux release after committing the lock:

```sh
git tag v2026.06.25
git push origin v2026.06.25
```
