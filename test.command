#!/bin/bash
set -eu
cd "$(dirname "$0")"
tmp="$(mktemp -d)"
trap 'rm -f "$tmp/verify"; rmdir "$tmp"' EXIT
xcrun swiftc Pet.swift Tests/main.swift -o "$tmp/verify"
"$tmp/verify" "$PWD/Assets"
