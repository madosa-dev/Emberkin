#!/bin/sh
# build.sh [OUT]: emberkinpatch.dylib for the native Mac client (arm64). Needs Apple's command line tools, on the
# computer that builds a release only; players get the finished file. With CFLAGS it is a build for tests: it says so
# in the file, and neither the launcher nor a release takes it. OUT.sha256 is what app.py compares the library with.
set -e
cd "$(dirname "$0")"
out="${1:-emberkinpatch.dylib}"
xcrun clang -arch arm64 -dynamiclib -O2 -Wall -Wextra -Werror -fblocks -mmacosx-version-min=11.0 ${CFLAGS:+-DEMBERKINPATCH_CHANGED} $CFLAGS \
    -framework CoreFoundation -framework Foundation -framework SystemConfiguration -lobjc \
    -install_name @executable_path/../Frameworks/emberkinpatch.dylib -o "$out" emberkinpatch.c
codesign -f -s - "$out"
shasum -a 256 < "$out" | cut -c1-64 > "$out.sha256"
