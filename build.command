#!/bin/bash
set -eu
cd "$(dirname "$0")"
app="${1:-build/奶蛙桌宠.app}"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
cp Info.plist "$app/Contents/Info.plist"
cp Assets/* "$app/Contents/Resources/"
xcrun swiftc -O -target "$(uname -m)-apple-macosx13.0" Pet.swift main.swift -o "$app/Contents/MacOS/MilkFrog"
codesign --force --sign - "$app"
printf '已构建 %s\n' "$app"
