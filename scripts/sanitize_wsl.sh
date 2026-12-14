set -e
TAR="$1"
ROOT=$HOME/san
rm -rf $ROOT/lobsim && mkdir -p $ROOT/lobsim
tar -x -C $ROOT/lobsim -f "$TAR"
[ -d $ROOT/venv ] || python3 -m venv $ROOT/venv
. $ROOT/venv/bin/activate
pip install -q numpy scipy pandas matplotlib sortedcontainers pydantic pyyaml pytest hypothesis "Cython>=3" setuptools wheel
cd $ROOT/lobsim
rm -f lobsim/engine/_book.cpp lobsim/engine/_book*.so
export CC=gcc CXX=g++
export CFLAGS="-fsanitize=address,undefined -fno-sanitize-recover=undefined -fno-omit-frame-pointer -O1 -g"
export CXXFLAGS="$CFLAGS"
export LDFLAGS="-fsanitize=address,undefined"
python setup.py build_ext --inplace --force > $ROOT/build.log 2>&1
ls lobsim/engine/*.so
export ASAN_OPTIONS=detect_leaks=0:abort_on_error=0
export UBSAN_OPTIONS=print_stacktrace=1:halt_on_error=1
export LD_PRELOAD="$(gcc -print-file-name=libasan.so):$(gcc -print-file-name=libubsan.so)"
python -m pytest tests/test_engine_basic.py tests/test_engine_depth_queue.py tests/test_engine_differential.py tests/test_engine_events.py tests/test_engine_invariants.py tests/test_engine_matching.py tests/test_engine_modify.py tests/test_engine_orders.py tests/test_engine_stp.py tests/test_golden_fixture.py -q -p no:cacheprovider 2>&1 | tail -15
echo "--- canary (must be reported as heap-buffer-overflow)"
cp "$(dirname "$TAR")/sanitize_canary.py" . 2>/dev/null || true
python sanitize_canary.py 2>&1 | grep -m1 -E "ERROR: AddressSanitizer|canary not detected" || true
echo "--- stress: 4 STP modes x 150000 random ops, Cython vs reference"
PYTHONPATH=. python "$(dirname "$TAR")/sanitize_stress.py" 2>&1 | tail -6
echo "--- runtimes"
python -c "m=open('/proc/self/maps').read(); print('libasan', 'libasan' in m, 'libubsan', 'libubsan' in m)"
nm -D lobsim/engine/_book*.so | grep -c __asan | sed 's/^/asan symbols in _book.so: /'
nm -D lobsim/engine/_book*.so | grep -c __ubsan | sed 's/^/ubsan symbols in _book.so: /'
gcc --version | head -1
