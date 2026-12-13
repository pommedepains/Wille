#!/usr/bin/env bash
# Wille update check: is there a newer version, and what would change?
#
#   wille-update.sh --check     compare the installed version with the repository
#   wille-update.sh --version   print the installed version
#
# Nothing is installed, changed or restarted. The installer records which commit it
# installed (installed-version in $XDG_STATE_HOME/wille); this compares that commit
# with the head of the repository's branch and, when they differ, lists the commits
# in between. Exit status: 0 up to date, 10 an update is available, 3 the repository
# cannot be reached, 4 the installed version is not known (installed from an archive).
#
# WILLE_REPO_URL=url   check another repository (a fork)     WILLE_UPDATE_TIMEOUT=seconds
set -u

state_home="${XDG_STATE_HOME:-$HOME/.local/state}"
cache_home="${XDG_CACHE_HOME:-$HOME/.cache}"
version_file="${WILLE_VERSION_FILE:-$state_home/wille/installed-version}"
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P) || exit 3
timeout_s="${WILLE_UPDATE_TIMEOUT:-20}"

field() { sed -n "s/^$1=//p" "$version_file" 2>/dev/null | head -n 1; }
log_event() { "$script_dir/wille-log.sh" "$@" 2>/dev/null || true; }
git_net() { GIT_TERMINAL_PROMPT=0 timeout "$timeout_s" git "$@"; }

case "${1:---check}" in
    --version)
        [[ -r "$version_file" ]] || { echo "unknown (not recorded by the installer)"; exit 4; }
        printf 'commit %s  branch %s  installed %s%s\n' "$(field commit)" "$(field branch)" "$(field date)" \
            "$([[ "$(field dirty)" == yes ]] && echo '  (with local changes)')"
        exit 0
        ;;
    --check) ;;
    *) printf 'usage: wille-update.sh [--check | --version]\n' >&2; exit 2 ;;
esac

command -v git >/dev/null 2>&1 || { echo "git is required to check for updates."; exit 3; }

installed=$(field commit)
repo="${WILLE_REPO_URL:-$(field repo)}"
branch=$(field branch)
[[ "$repo" == http*://* || "$repo" == git@* || "$repo" == /* || "$repo" == file://* ]] || repo=https://github.com/pommedepains/Wille.git
[[ -n "$branch" ]] || branch=main

remote_line=$(git_net ls-remote "$repo" "refs/heads/$branch" 2>/dev/null | head -n 1) || remote_line=""
remote=${remote_line%%[[:space:]]*}
if [[ ! "$remote" =~ ^[0-9a-f]{40}$ ]]; then
    echo "CANNOT REACH $repo (branch $branch)."
    echo "Check the network, and that the repository is public or git has credentials for it."
    log_event PRIORITY UPDATE "check failed: cannot reach $repo"
    exit 3
fi

how_to_update() {
    local slug
    slug=$(printf '%s' "$repo" | sed -n 's#^https://github.com/\([^/]*/[^/.]*\)\(\.git\)\{0,1\}$#\1#p')
    echo
    echo "To update, run the installer again:"
    if [[ -n "$slug" ]]; then
        echo "  bash <(curl -fsSL https://raw.githubusercontent.com/$slug/$branch/install.sh)"
    else
        echo "  ./install.sh   (from a fresh checkout of $repo)"
    fi
    echo "Your hypr/user.lua and settings are kept; the installer backs up the rest."
}

if [[ ! "$installed" =~ ^[0-9a-f]{40}$ ]]; then
    echo "INSTALLED VERSION UNKNOWN (installed from an archive, or by an older installer)."
    echo "Latest on $branch: ${remote:0:7}"
    how_to_update
    log_event ROUTINE UPDATE "installed version unknown; latest is ${remote:0:7}"
    exit 4
fi

if [[ "$installed" == "$remote" ]]; then
    echo "UP TO DATE  ${installed:0:7} ($branch)"
    [[ "$(field dirty)" == yes ]] && echo "The installed copy had local changes that were not committed."
    log_event ROUTINE UPDATE "up to date at ${installed:0:7}"
    exit 0
fi

# Fetch just enough history to say what changed.
cache="$cache_home/wille/update.git"
mkdir -p -- "$cache" 2>/dev/null
[[ -d "$cache/objects" ]] || git init --bare -q "$cache" 2>/dev/null
history_ok=false
if git_net -C "$cache" fetch -q --depth=200 "$repo" "$branch" 2>/dev/null; then history_ok=true; fi

count=""
if $history_ok && git -C "$cache" cat-file -e "${installed}^{commit}" 2>/dev/null; then
    if git -C "$cache" merge-base --is-ancestor "$remote" "$installed" 2>/dev/null; then
        echo "UP TO DATE  the installed ${installed:0:7} already contains ${remote:0:7} ($branch)."
        log_event ROUTINE UPDATE "installed ${installed:0:7} is ahead of ${remote:0:7}"
        exit 0
    fi
    count=$(git -C "$cache" rev-list --count "$installed..FETCH_HEAD" 2>/dev/null)
    echo "UPDATE AVAILABLE  ${installed:0:7} -> ${remote:0:7}  (${count:-?} commits)"
    echo
    git -C "$cache" log --format='  %h  %s' "$installed..FETCH_HEAD" 2>/dev/null | head -n 30
    shortstat=$(git -C "$cache" diff --shortstat "$installed" FETCH_HEAD 2>/dev/null)
    [[ -n "$shortstat" ]] && { echo; echo "  $shortstat"; }
else
    echo "DIFFERENT FROM THE REPOSITORY  installed ${installed:0:7}, $branch is at ${remote:0:7}"
    echo "The installed commit is not in the repository's recent history (it may be newer, a local"
    echo "commit or from a fork, or older than 200 commits), so the changes cannot be listed."
    if $history_ok; then
        echo; echo "Latest commits:"
        git -C "$cache" log --format='  %h  %s' -n 10 FETCH_HEAD 2>/dev/null
    fi
fi
how_to_update
log_event PRIORITY UPDATE "differs from the repository: ${installed:0:7} -> ${remote:0:7}${count:+ ($count commits)}"
exit 10
