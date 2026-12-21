#!/usr/bin/env bash
# Compila QuickJS-NG (qjs) para Android armeabi-v7a -> libs/armeabi-v7a/libqjs.so
set -euo pipefail
NDK="${ANDROID_NDK_HOME:?ANDROID_NDK_HOME não definido}"
OUT="$(pwd)/libs/armeabi-v7a"
WORK="$(pwd)/qjsbuild"
mkdir -p "$OUT" "$WORK"
cd "$WORK"
git clone --depth 1 --branch v0.18.0 https://github.com/quickjs-ng/quickjs.git src
cmake -S src -B build -G "Unix Makefiles" \
  -DCMAKE_TOOLCHAIN_FILE="$NDK/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI=armeabi-v7a -DANDROID_PLATFORM=android-24 \
  -DCMAKE_BUILD_TYPE=Release -DBUILD_EXAMPLES=OFF -DBUILD_TESTING=OFF
cmake --build build -j"$(nproc)"
QJS="$(find build -type f -name qjs | head -1)"
test -n "$QJS" || { echo "qjs não foi gerado"; find build -maxdepth 2 -type f -perm -u+x | head; exit 1; }
"$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-strip" "$QJS"
cp "$QJS" "$OUT/libqjs.so"
chmod +x "$OUT/libqjs.so"
file "$OUT/libqjs.so"
"$NDK/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-readelf" -d "$OUT/libqjs.so" | grep NEEDED || true
ls -la "$OUT/libqjs.so"
