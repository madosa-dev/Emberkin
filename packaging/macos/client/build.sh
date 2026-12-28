#!/bin/sh
# build.sh [OUT]: emberkinpatch.dylib for the native Mac client (arm64). Needs Apple's command line tools, on the
# computer that builds a release only; players get the finished file.
set -e
cd "$(dirname "$0")"
out="${1:-emberkinpatch.dylib}"
xcrun clang -arch arm64 -dynamiclib -O2 -Wall -Wextra -Werror -fblocks -mmacosx-version-min=11.0 $CFLAGS \
    -framework CoreFoundation -framework Foundation -framework SystemConfiguration -lobjc \
    -install_name @executable_path/../Frameworks/emberkinpatch.dylib -o "$out" emberkinpatch.c
codesign -f -s - "$out"
