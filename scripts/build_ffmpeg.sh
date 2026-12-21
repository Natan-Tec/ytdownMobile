#!/usr/bin/env bash
# Compila FFmpeg + LAME (MP3) para Android armeabi-v7a (bionic) -> libs/armeabi-v7a/libffmpeg.so
set -euo pipefail
NDK="${ANDROID_NDK_HOME:?ANDROID_NDK_HOME não definido}"
TC="$NDK/toolchains/llvm/prebuilt/linux-x86_64"
API=24
CC="$TC/bin/armv7a-linux-androideabi${API}-clang"
OUT="$(pwd)/libs/armeabi-v7a"
WORK="$(pwd)/ffbuild"
PREFIX="$WORK/prefix"
mkdir -p "$WORK" "$OUT" "$PREFIX"
cd "$WORK"

echo "== LAME =="
curl -fL --retry 5 -o lame.tgz "https://downloads.sourceforge.net/project/lame/lame/3.100/lame-3.100.tar.gz"
tar xzf lame.tgz
cd lame-3.100
sed -i '/lame_init_old/d' include/libmp3lame.sym
./configure --host=arm-linux-androideabi --disable-shared --enable-static \
  --disable-frontend --disable-decoder --prefix="$PREFIX" \
  CC="$CC" AR="$TC/bin/llvm-ar" RANLIB="$TC/bin/llvm-ranlib" STRIP="$TC/bin/llvm-strip" \
  CFLAGS="-O2 -fPIC"
make -j"$(nproc)"
make install
cd "$WORK"

echo "== FFmpeg =="
git clone --depth 1 --branch n6.1.1 https://github.com/FFmpeg/FFmpeg.git ffmpeg
cd ffmpeg
./configure \
  --prefix="$PREFIX/ff" \
  --enable-cross-compile --target-os=android --arch=arm --cpu=armv7-a \
  --cc="$CC" --cross-prefix="$TC/bin/llvm-" \
  --disable-asm --disable-shared --enable-static --enable-pic \
  --disable-doc --disable-debug --disable-ffplay --disable-ffprobe \
  --disable-avdevice --disable-network --disable-autodetect --enable-small \
  --enable-zlib --enable-libmp3lame \
  --extra-cflags="-I$PREFIX/include -fPIC" \
  --extra-ldflags="-L$PREFIX/lib -pie"
make -j"$(nproc)"

"$TC/bin/llvm-strip" ffmpeg
cp ffmpeg "$OUT/libffmpeg.so"
chmod +x "$OUT/libffmpeg.so"
file "$OUT/libffmpeg.so"
"$TC/bin/llvm-readelf" -d "$OUT/libffmpeg.so" | grep -E "NEEDED|Shared" || true
ls -la "$OUT/libffmpeg.so"
