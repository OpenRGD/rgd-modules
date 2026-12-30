#!/usr/bin/env bash
# CI material preparation only. Use fixed review commits and no installed modules.
set -euo pipefail
periph="$1"
cog="$2"
work="$3"
test "$(git -C "$periph" rev-parse HEAD)" = 7741790b65da1ebbd3ee1127162ab98bc89e4300
test "$(git -C "$cog" rev-parse HEAD)" = 59a121392aef9a141bdbce15a785bf4e4933b714
mkdir -p "$work/periph" "$work/cognition"
git -C "$periph" archive HEAD | tar -xf - -C "$work/periph"
git -C "$cog" archive HEAD | tar -xf - -C "$work/cognition"
python -IB -m pip download --only-binary=:all: --no-deps --require-hashes \
    -r "$work/periph/requirements-host.lock.txt" --dest "$work/deps"
sample="$(dirname "$0")/cognition-43-foundation.lock"
grep -v '^rgd-cognition==' "$sample" > "$work/dependency-pins.txt"
python -IB -m pip download --only-binary=:all: --no-deps --require-hashes \
    --python-version 3.10 --implementation cp --abi cp310 --platform manylinux2014_x86_64 \
    -r "$work/dependency-pins.txt" --dest "$work/foundation"
export PIP_NO_INDEX=1 SOURCE_DATE_EPOCH=946684800 PYTHONHASHSEED=0
python -IB "$work/periph/packaging/build_host_wheel.py" --output "$work/root"
python -IB -m pip wheel --no-build-isolation --no-deps --no-index "$work/cognition" -w "$work/foundation"
python -IB "$work/cognition/tools/cog_c1_lock.py" "$work/foundation" "$work/observed" foundation
cmp "$sample" "$work/observed/requirements.lock"
