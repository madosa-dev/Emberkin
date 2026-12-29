#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
out="$PWD/build"
flags=()
case ${1:-release} in
  release) ;;
  development) flags=(-D DEVELOPMENT); out="$PWD/build/dev" ;;
  *) echo "Usage: $0 [development]" >&2; exit 2 ;;
esac
mkdir -p "$out"
tmp=$(mktemp -d "$out/temp.XXXXXXXX")
trap 'rm -rf "$tmp"' EXIT
app="$tmp/Emberkin.app"
icons="$tmp/Emberkin.iconset"
mkdir -p "$app/Contents/"{MacOS,Resources} "$icons"
cp Info.plist "$app/Contents/"
# The version Finder shows: the newest changelog's, without its "-beta.n" (Apple wants three numbers).
version=$(ls ../../../docs/changelog | sed -nE 's/^([0-9]+\.[0-9]+\.[0-9]+)(-beta\.[0-9]+)?\.md$/\1/p' | sort -V | tail -n 1)
plutil -replace CFBundleShortVersionString -string "${version:?no changelog found}" "$app/Contents/Info.plist"
if [[ ${1:-} == development ]]; then
  plutil -replace CFBundleIdentifier -string dev.madosa.Emberkin.Test "$app/Contents/Info.plist"
fi
for n in 16 32 128 256 512; do
  for scale in 1 2; do
    suffix=""
    if [[ $scale == 2 ]]; then suffix=@2x; fi
    sips -s format png -z "$((n*scale))" "$((n*scale))" ../../linux/emberkin.png \
      --out "$icons/icon_${n}x${n}${suffix}.png" >/dev/null
  done
done
iconutil -c icns "$icons" -o "$app/Contents/Resources/Emberkin.icns"
swiftc -O -target arm64-apple-macos26.0 -enable-bare-slash-regex -import-objc-header Archive.h \
  ${flags[@]+"${flags[@]}"} Archive.swift Bootstrap.swift Service.swift Web.swift App.swift \
  -larchive -o "$app/Contents/MacOS/Emberkin"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
ditto -c -k --keepParent "$app" "$tmp/Emberkin.zip"
ditto -x -k "$tmp/Emberkin.zip" "$tmp/check"
codesign --verify --deep --strict "$tmp/check/Emberkin.app"
rm -rf "$out/Emberkin.app"
mv "$app" "$tmp/Emberkin.zip" "$out/"
echo "$out/Emberkin.zip"
