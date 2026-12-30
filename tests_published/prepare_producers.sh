#!/usr/bin/env bash
# CI material preparation only. Use fixed review commits and no installed modules.
set -euo pipefail
periph="$1"
cog="$2"
work="$3"
python310="$4"
archives="$5"
test "$(git -C "$periph" rev-parse HEAD)" = 7741790b65da1ebbd3ee1127162ab98bc89e4300
test "$(git -C "$cog" rev-parse HEAD)" = e05e3dc6766ea2c68d8de6b951859485f1b13d84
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
mkdir "$work/tools"
cp "$archives/setuptools-80.9.0-py3-none-any.whl" "$archives/wheel-0.45.1-py3-none-any.whl" "$work/tools/"
(cd "$work/tools" && sha256sum *.whl) > "$work/build-wheel-sha256.txt"
"$python310" -IB -m venv "$work/builder"
builder="$work/builder/bin/python"
"$builder" -IB -m pip install --no-index --no-deps --force-reinstall "$work/tools/"*.whl
"$builder" -IB -m pip wheel --no-build-isolation --no-deps --no-index "$work/cognition" -w "$work/foundation"
"$builder" -IB "$work/cognition/tools/cog_c1_lock.py" "$work/foundation" "$work/observed" foundation
cmp "$sample" "$work/observed/requirements.lock"
git -C "$cog" rev-parse HEAD > "$work/observed/source-commit.txt"
git -C "$cog" rev-parse 'HEAD^{tree}' > "$work/observed/source-tree.txt"
cp "$work/build-wheel-sha256.txt" "$work/observed/"
cp -a "$work/foundation" "$work/observed/wheelhouse"
