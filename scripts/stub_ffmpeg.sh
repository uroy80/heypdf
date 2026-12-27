#!/bin/sh
# Build inert stand-ins for the FFmpeg libraries bundled with opencv-python-headless.
#
#   stub_ffmpeg.sh <site-packages> <output dir>
#
# cv2 links libavcodec, libavformat, libavutil and libswscale for cv2.VideoCapture / VideoWriter, which this app never
# uses. They are the image's largest source of CVEs and cannot be upgraded apart from OpenCV. Each stand-in keeps the
# library's file name, soname and symbol versions, so cv2 loads as before, but holds no FFmpeg code: a call into it
# prints a message and aborts. OPENCV_VIDEOIO_PRIORITY_FFMPEG=0 (set in the Dockerfile) keeps cv2 from trying.
# Needs gcc and readelf. Fails if cv2 starts to need anything a stand-in cannot provide (a data symbol).
set -eu
site=$1 out=$2
mod=$site/cv2/cv2.abi3.so libs=$site/opencv_python_headless.libs
mkdir -p "$out"
syms=$(mktemp)
readelf --dyn-syms --wide "$mod" | awk '$7 == "UND" && $8 ~ /@LIB(AV|SW)/ { print $4, $8 }' > "$syms"
if grep -v '^\(FUNC\|NOTYPE\) ' "$syms"; then echo "stub_ffmpeg: cv2 needs FFmpeg data symbols" >&2; exit 1; fi
n=0
for name in avcodec avformat avutil swscale; do
  so=$(basename "$(ls "$libs/lib$name-"*.so.*)")
  soname=$(readelf -d "$libs/$so" | sed -n 's/.*(SONAME).*\[\(.*\)\]/\1/p')
  tag=$(echo "$name" | tr '[:lower:]' '[:upper:]')
  ver=$(sed -n "s/.*@\(LIB${tag}_[0-9]*\).*/\1/p" "$syms" | sort -u)
  [ "$(echo "$ver" | wc -w)" -eq 1 ] || { echo "stub_ffmpeg: expected one version for $name, got '$ver'" >&2; exit 1; }
  {
    echo '#include <stdio.h>'
    echo '#include <stdlib.h>'
    echo 'static void gone(void) { puts("FFmpeg was removed from this image (scripts/stub_ffmpeg.sh)"); fflush(stdout); abort(); }'
    sed -n "s/^[A-Z]* \([A-Za-z0-9_]*\)@*${ver}.*/void \1(void) { gone(); }/p" "$syms" | sort -u
  } > "/tmp/$name.c"
  echo "$ver { global: *; };" > "/tmp/$name.map"
  gcc -shared -fPIC -Os -fno-builtin -w -Wl,-soname,"$soname" -Wl,--version-script,"/tmp/$name.map" -Wl,-z,now -Wl,-z,relro \
    -s -o "$out/$so" "/tmp/$name.c"
  n=$((n + $(grep -c 'gone(); }' "/tmp/$name.c")))
done
# Libraries only FFmpeg itself uses: nothing calls them any more.
for name in swresample vpx; do
  so=$(basename "$(ls "$libs/lib$name-"*.so.*)")
  if readelf -d "$mod" | grep -q "NEEDED.*lib$name-"; then echo "stub_ffmpeg: cv2 uses $name directly" >&2; exit 1; fi
  echo 'typedef int empty;' > "/tmp/$name.c"
  gcc -shared -fPIC -s -Wl,-soname,"$so" -o "$out/$so" "/tmp/$name.c"
done
echo "stub_ffmpeg: $n functions of $(wc -l < "$syms") replaced"
[ "$n" -eq "$(wc -l < "$syms")" ]
