#!/usr/bin/env bash
# Turn the milestones of CHANGELOG.md into Git tags and GitHub releases.
#
#   tools/make-releases.sh           show what would be done
#   tools/make-releases.sh --apply   create the tags and the releases (needs gh, signed in)
#
# Needs only the GitHub API (gh), no git push of tags. Each "## vX.Y.Z — date" section gives the text of a release; the line "Commit `abc1234`." under it
# says what the tag points at. A release that already exists is left alone, so it can be
# run again. The newest version is the one marked Latest.
#
# Without gh on your machine: the "Release" workflow (Actions tab, Run workflow) does the same
# with GitHub's own token.
set -euo pipefail

root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)
cd "$root"
apply=false
[[ "${1:-}" == "--apply" ]] && apply=true

mapfile -t versions < <(sed -n 's/^## \(v[0-9][0-9.]*\) .*/\1/p' CHANGELOG.md | sort -V)
(( ${#versions[@]} > 0 )) || { echo "no version found in CHANGELOG.md" >&2; exit 1; }
newest=${versions[-1]}

for version in "${versions[@]}"; do
    notes=$(awk -v v="$version" '
        $0 ~ "^## " v " " { on = 1; next }
        /^## / { on = 0 }
        on { print }
    ' CHANGELOG.md | sed '1{/^$/d}')
    commit=$(printf '%s\n' "$notes" | sed -n 's/^Commit `\([0-9a-f]\{7,40\}\)`\.$/\1/p' | head -1)
    [[ -n "$commit" ]] || { echo "$version: no 'Commit `hash`.' line" >&2; exit 1; }
    git rev-parse --verify --quiet "$commit^{commit}" >/dev/null || { echo "$version: commit $commit is not in this clone" >&2; exit 1; }
    flag=--latest=false
    [[ "$version" == "$newest" ]] && flag=--latest
    if ! $apply; then
        printf '%s -> %s%s\n' "$version" "$(git log -1 --format='%h %s' "$commit")" "$([[ $flag == --latest ]] && echo '  (latest)')"
        continue
    fi
    if gh release view "$version" >/dev/null 2>&1; then
        echo "$version: release already exists"
        continue
    fi
    # The tag is created by GitHub together with the release, on the commit given: no `git push` of a
    # tag, which GitHub refuses from a workflow when the history holds workflow files ("without
    # `workflows` permission"). A tag that already exists is used as it is.
    if git ls-remote --exit-code --tags origin "refs/tags/$version" >/dev/null 2>&1; then
        where=(--verify-tag)
    else
        where=(--target "$(git rev-parse "$commit^{commit}")")
    fi
    gh release create "$version" "${where[@]}" --title "Wille $version" --notes "$notes" "$flag"
done
