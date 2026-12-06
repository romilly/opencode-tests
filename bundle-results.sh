#!/usr/bin/env bash
# Bundle experiment results into one .tgz for sharing.
#
#   ./bundle-results.sh                      # every experiment in results/
#   ./bundle-results.sh acronyms-local ...   # just these experiments
#
# Writes ~/results-<date-time>.tgz and prints its path and size.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/results"

if [[ $# -gt 0 ]]; then
    experiments=("$@")
else
    mapfile -t experiments < <(find . -mindepth 1 -maxdepth 1 -type d -printf '%f\n' | sort)
fi
for name in "${experiments[@]}"; do
    [[ -d $name ]] || { echo "No results/$name" >&2; exit 1; }
done

out="$HOME/results-$(date +%Y%m%d-%H%M).tgz"
tar czf "$out" "${experiments[@]}"
echo "$out ($(du -h "$out" | cut -f1)): ${experiments[*]}"
