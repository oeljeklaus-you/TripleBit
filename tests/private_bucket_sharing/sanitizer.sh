set -euo pipefail
test "$(git rev-parse HEAD)" = "$GITHUB_SHA"
git diff --exit-code
scope=$(mktemp -d "$RUNNER_TEMP/triplebit-bucket-sharing-asan.XXXXXXXX")
mkdir "$scope/source"
git archive "$GITHUB_SHA" | tar -xf - -C "$scope/source"
cd "$scope/source"
echo "58031539af2f5356bbb42566ab3eb60e2473c5a0adb19fbc9349d20c49affa7d  tests/private_bucket_sharing/friend-only.patch" | sha256sum -c -
echo "2934a32219e3edda7c6517951d017240b86ef7c051b49a7f394909092957cd3f  tests/private_bucket_sharing/bucket_sharing.cpp" | sha256sum -c -
echo "ea7c939502aff1110bb2559d2377f832a5594c927646f63fb3501fb9bb0d545e  tests/private_bucket_sharing/guard.py" | sha256sum -c -
git apply --check tests/private_bucket_sharing/friend-only.patch
git apply tests/private_bucket_sharing/friend-only.patch
cat >> CMakeLists.txt <<'CMAKE'
add_executable(triplebit_bucket_sharing_friend_test tests/private_bucket_sharing/bucket_sharing.cpp)
target_include_directories(triplebit_bucket_sharing_friend_test PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}/src")
target_link_libraries(triplebit_bucket_sharing_friend_test PRIVATE triplebit_core)
CMAKE
cmake -S . -B "$scope/build" -DCMAKE_BUILD_TYPE=Debug -DBUILD_TESTING=OFF \
  -DCMAKE_CXX_COMPILER=clang++ \
  -DCMAKE_CXX_FLAGS="-O1 -g -fsanitize=address,undefined -fno-omit-frame-pointer" \
  -DCMAKE_EXE_LINKER_FLAGS="-fsanitize=address,undefined"
cmake --build "$scope/build" --parallel 2 --target triplebit_bucket_sharing_friend_test
ASAN_OPTIONS=detect_leaks=1:halt_on_error=1:abort_on_error=1 UBSAN_OPTIONS=halt_on_error=1:print_stacktrace=1 \
  python3 tests/private_bucket_sharing/guard.py "$scope/build/triplebit_bucket_sharing_friend_test"
cd "$GITHUB_WORKSPACE"
git diff --exit-code
