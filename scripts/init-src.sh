#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC_DIR="${ROOT_DIR}/src"

mkdir -p "${SRC_DIR}"

sync_repo() {
  local name="$1"
  local url="$2"
  local branch="$3"
  local dir="${SRC_DIR}/${name}"

  local sha listing actual
  case ${SOURCE_MODE:-branch} in
    resolve)
      if [[ $name == llvm-project && -n ${LLVM_SOURCE_TAG:-} ]]; then
        local refs_dir="${RUNNER_TEMP:?}/llvm-refs.git"
        git init -q --bare "$refs_dir"
        git -C "$refs_dir" fetch --no-tags --filter=tree:0 "$url" \
          "refs/heads/$branch:refs/remotes/origin/$branch" \
          "refs/tags/$LLVM_SOURCE_TAG:refs/tags/$LLVM_SOURCE_TAG"
        sha=$(git -C "$refs_dir" rev-parse "refs/tags/$LLVM_SOURCE_TAG^{commit}")
        git -C "$refs_dir" merge-base --is-ancestor "$sha" "refs/remotes/origin/$branch" || {
          echo "LLVM tag $LLVM_SOURCE_TAG is not on origin/$branch" >&2; exit 1;
        }
      else
        listing=$(git ls-remote --exit-code --refs "$url" "refs/heads/$branch")
        sha=${listing%%$'\t'*}
      fi
      [[ $sha =~ ^[0-9a-f]{40}$ ]] || exit 1
      printf '%s %s\n' "$name" "$sha"
      return ;;
    pinned)
      sha=$(awk -v name="$name" '$1 == name {print $2}' "${SOURCE_LOCK:?missing source lock}")
      [[ $sha =~ ^[0-9a-f]{40}$ && ! -e $dir ]] || exit 1
      git init -q "$dir"
      git -C "$dir" fetch --no-tags --depth=1 "$url" "$sha"
      git -C "$dir" checkout -q --detach FETCH_HEAD
      actual=$(git -C "$dir" rev-parse HEAD)
      [[ $actual == "$sha" ]] || exit 1
      echo "$name $actual"
      return ;;
    branch) ;;
    *) echo 'Unknown SOURCE_MODE' >&2; exit 1 ;;
  esac

  if [[ -d "${dir}/.git" ]]; then
    echo "Updating ${name} (${branch})"
    git -C "${dir}" remote set-url origin "${url}"
    git -C "${dir}" fetch --prune origin "${branch}"
    git -C "${dir}" checkout -B "${branch}" "origin/${branch}"
  else
    if [[ -e "${dir}" ]]; then
      echo "Refusing to replace non-git path: ${dir}" >&2
      exit 1
    fi
    echo "Cloning ${name} (${branch})"
    git clone --branch "${branch}" --single-branch "${url}" "${dir}"
  fi
}

sync_repo "llvm-project" "https://github.com/blacksnowprinces/llvm-project.git" "0.59"
sync_repo "musl" "https://github.com/LinxISA/linx-musl.git" "0.59"
sync_repo "jemalloc" "https://github.com/LinxISA/jemalloc.git" "linx"
sync_repo "linux-linxisa" "https://github.com/LinxISA/linux.git" "main"
sync_repo "Linx-TileOP-API" "https://github.com/LinxISA/Linx-TileOP-API.git" "0.59"

if [[ ${SOURCE_MODE:-branch} != resolve ]]; then
  echo "Component repositories are ready under ${SRC_DIR}." >&2
fi
