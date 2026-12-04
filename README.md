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

In Actions, run **准备发版** on the trusted branch containing the desired build
recipe. Enter a new `v*` build tag, an existing LLVM tag and refs for musl,
jemalloc, Linux and TileOP. Use a branch, tag or full commit SHA; use
`refs/heads/...` or `refs/tags/...` to disambiguate identical short names.
The workflow verifies all five commits, then creates an annotated build tag on
the selected recipe commit. No lock-file commit or LLVM tag/release write is needed.

Configure `BUILD_TAG_TOKEN` as a fine-grained PAT with Contents: write for
**this build repository only**. Its tag push triggers both host workflows;
the ordinary workflow token does not trigger downstream push workflows.
Restrict dispatch to trusted maintainers and protect release tags against edits/deletion.

Linux (x86_64/aarch64) and experimental macOS (arm64) independently verify the
same tag manifest and build its exact pins. Lightweight or malformed tags fail
closed. Packages and notes listing the recipe and all source commits are
published only on this build repository's release. Manual tag builds follow
the same path; nightly and manual branch runs resolve branch heads without
publishing. Local `make init-src` continues to follow the configured branches.
