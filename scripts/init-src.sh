#!/usr/bin/env bash
set -euo pipefail

# Resolve an existing remote tag, peeling annotated tags to their target.
remote_tag_sha() {
  local ref="refs/tags/$2" listing status
  if listing=$(git ls-remote --exit-code "$1" "$ref" "$ref^{}"); then
    awk -v ref="$ref" '$2 == ref {direct=$1} $2 == ref "^{}" {peeled=$1} END {if (!direct) exit 1; print peeled ? peeled : direct}' <<< "$listing"
  else
    status=$?
    if [[ $status == 2 ]]; then
      echo "Missing $ref in $1; push the LLVM tag before building" >&2
    fi
    return "$status"
  fi
}

if [[ ${1:-} == --tag-sha ]]; then
  [[ $# == 3 ]] || { echo 'Usage: init-src.sh --tag-sha URL TAG' >&2; exit 2; }
  remote_tag_sha "$2" "$3"
  exit 0
fi

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC_DIR="${ROOT_DIR}/src"

if [[ ${1:-} == --update-lock ]]; then
  [[ $# == 2 && -n $2 ]] || { echo 'Usage: init-src.sh --update-lock LLVM_TAG' >&2; exit 2; }
  SOURCE_MODE=update-lock
  LLVM_SOURCE_TAG=$2
fi

if [[ ${SOURCE_MODE:-branch} == verify-lock ]]; then
  declare -A pins=()
  llvm_tag=''
  while read -r name value extra || [[ -n $name ]]; do
    case $name in
      '') continue ;;
      '#')
        [[ $value == llvm_tag ]] || continue
        [[ -z $llvm_tag && -n $extra ]] && git check-ref-format "refs/tags/$extra" || {
          echo 'Invalid or duplicate llvm_tag in lock' >&2; exit 1;
        }
        llvm_tag=$extra ;;
      llvm-project|musl|jemalloc|linux-linxisa|Linx-TileOP-API)
        [[ -z ${pins[$name]:-} && -z $extra && $value =~ ^[0-9a-f]{40}$ ]] || {
          echo "Invalid or duplicate pin: $name" >&2; exit 1;
        }
        pins[$name]=$value ;;
      *) echo "Unknown component: $name" >&2; exit 1 ;;
    esac
  done < "${SOURCE_LOCK:?missing source lock}"
  [[ ${#pins[@]} == 5 && -n $llvm_tag ]] || { echo 'Incomplete source lock' >&2; exit 1; }
elif [[ ${SOURCE_MODE:-branch} == update-lock ]]; then
  lock_tmp=$(mktemp "$ROOT_DIR/sources.lock.XXXXXX")
  trap 'rm -f -- "$lock_tmp"' EXIT
  exec 3>&1 > "$lock_tmp"
else
  mkdir -p "${SRC_DIR}"
fi

sync_repo() {
  local name="$1"
  local url="$2"
  local branch="$3"
  local dir="${SRC_DIR}/${name}"

  local sha listing actual
  case ${SOURCE_MODE:-branch} in
    update-lock)
      if [[ $name == llvm-project ]]; then
        local tag=${LLVM_SOURCE_TAG:?set LLVM_SOURCE_TAG to the target LLVM release tag}
        git check-ref-format "refs/tags/$tag"
        sha=$(remote_tag_sha "$url" "$tag")
        printf '# llvm_tag %s\n' "$tag"
      else
        listing=$(git ls-remote --exit-code --refs "$url" "refs/heads/$branch")
        sha=${listing%%$'\t'*}
      fi
      [[ $sha =~ ^[0-9a-f]{40}$ ]] || exit 1
      printf '%s %s\n' "$name" "$sha"
      return ;;
    verify-lock)
      if [[ $name == llvm-project ]]; then
        local refs_dir="${RUNNER_TEMP:?}/llvm-refs.git"
        git init -q --bare "$refs_dir"
        git -C "$refs_dir" fetch --no-tags --filter=tree:0 "$url" \
          "refs/heads/$branch:refs/remotes/origin/$branch"
        git -C "$refs_dir" merge-base --is-ancestor "${pins[$name]}" "refs/remotes/origin/$branch" || {
          echo "Locked LLVM commit ${pins[$name]} is not on $branch" >&2; exit 1;
        }
        sha=$(remote_tag_sha "$url" "$llvm_tag")
        [[ $sha == "${pins[$name]}" ]] || {
          echo "LLVM tag $llvm_tag does not match ${pins[$name]}" >&2; exit 1;
        }
        printf '# llvm_tag %s\n' "$llvm_tag"
      fi
      printf '%s %s\n' "$name" "${pins[$name]}"
      return ;;
    resolve)
      listing=$(git ls-remote --exit-code --refs "$url" "refs/heads/$branch")
      sha=${listing%%$'\t'*}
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

if [[ ${SOURCE_MODE:-branch} == update-lock ]]; then
  exec >&3 3>&-
  mv -- "$lock_tmp" "$ROOT_DIR/sources.lock"
  cat "$ROOT_DIR/sources.lock"
elif [[ ${SOURCE_MODE:-branch} == branch || ${SOURCE_MODE:-branch} == pinned ]]; then
  echo "Component repositories are ready under ${SRC_DIR}." >&2
fi
