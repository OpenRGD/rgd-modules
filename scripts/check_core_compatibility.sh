#!/usr/bin/env bash
# Run the existing suites against a single integrated Core in separate interpreters.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
core="$(git -C "${1:?pass the Core checkout}" rev-parse --show-toplevel)"
expected=b06d556291883006d530590a12663059c510184e
verify_core() {
    if [[ "$(git -C "$core" rev-parse HEAD)" != "$expected" ]]; then
        echo 'Unexpected Core commit' >&2
        exit 1
    fi
    git -C "$core" diff --exit-code HEAD -- contracts
    if [[ -n "$(git -C "$core" ls-files --others -- contracts)" ]]; then
        echo 'Unexpected untracked Core contract input' >&2
        exit 1
    fi
}
verify_core
echo "Registry compatibility with Core $expected"
export PYTHONDONTWRITEBYTECODE=1 PIP_NO_INDEX=1
# Several contracts have their own conformance.py. Limit visibility per suite.
paths="$PWD"
suites=(tests tests_publication tests_trust tests_ledger tests_provenance tests_admission)
families=('' module-publication publication-trust release-ledger build-provenance release-admission)
python -m tools.generate_index --check
for i in "${!suites[@]}"; do
    suite="${suites[i]}"
    if [[ -n "${families[i]}" ]]; then
        contract="$core/contracts/${families[i]}/v0.1.0"
        test -f "$contract/conformance.py"
        paths="$paths:$contract"
    fi
    for mode in -B -BO; do
        echo "$suite $mode"
        PYTHONPATH="$paths" python "$mode" -m unittest discover -s "$suite" -v
    done
    case "$suite" in
        tests_trust|tests_ledger) paths="$paths:$PWD/$suite" ;;
    esac
done
verify_core
git diff --exit-code HEAD -- registry rgd_registry
