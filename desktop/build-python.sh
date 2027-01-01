#!/bin/sh
# Builds the Python shipped with the desktop application: a relocatable interpreter with T4 Science
# and its dependencies. The figure scripts run with it, in their sandbox.
set -eu
cd "$(dirname "$0")"
version=3.13
if [ ! -f ../src/t4science/web_dist/index.html ]; then
  echo "Build the interface first: cd web && npm ci && npm run build" >&2
  exit 1
fi
rm -rf build/python build/interpreters build/wheel
export UV_PYTHON_INSTALL_DIR="$PWD/build/interpreters"
uv python install --no-bin "$version"
interpreter=$(find build/interpreters -maxdepth 1 -type d -name "cpython-$version.*" | head -n 1)
mv "$interpreter" build/python
rm -rf build/interpreters

uv export --project .. --frozen --no-dev --no-emit-project --quiet -o build/requirements.txt
uv build --wheel --quiet --out-dir build/wheel ..
uv pip install --quiet --python build/python/bin/python3 --break-system-packages \
  -r build/requirements.txt
uv pip install --quiet --python build/python/bin/python3 --break-system-packages --no-deps \
  build/wheel/*.whl

# what the application never uses
library="build/python/lib/python$version"
rm -rf build/python/include build/python/share "$library/test" "$library/idlelib" \
  "$library/ensurepip" "$library/tkinter" "$library/turtledemo" "$library"/config-* \
  "$library/site-packages/pip" "$library"/site-packages/pip-*
rm -rf "$library/site-packages/pyarrow/include" "$library/site-packages/pyarrow/src"
find "$library/site-packages" -type d -name tests -prune -exec rm -rf {} +
# the files are read-only once installed, so the bytecode is written now
build/python/bin/python3 -m compileall -q -j 0 --invalidation-mode unchecked-hash "$library" || true
build/python/bin/python3 -m t4science.cli --version
test -f "$library/site-packages/t4science/web_dist/index.html"
du -sh build/python
