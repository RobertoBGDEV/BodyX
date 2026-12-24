#!/bin/bash
# Type-check the iPhone app where there is no Xcode: every Swift file of App/ against small stand-ins for Apple's
# frameworks (stubs/). It finds wrong names, types and arguments in the app's own code in about 15 seconds.
# It does not build, link or run anything, and the stand-ins are written by hand: only Xcode has the last word.
#   tools/app_check/check.sh            needs swiftc on the PATH
set -u
here=$(cd "$(dirname "$0")" && pwd); root=$(cd "$here/../.." && pwd); out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
module() { # name, files
  swiftc -swift-version 5 -emit-module -module-name "$1" -o "$out/$1.swiftmodule" -I "$out" -parse-as-library "${@:2}" > "$out/log" 2>&1 \
    || { echo "stand-in $1 does not compile:"; grep -E "^/.*error: " "$out/log"; exit 1; }
}
for m in Combine simd CoreGraphics ImageIO Metal MetalPerformanceShaders UIKit RealityKit ARKit SwiftUI SwiftData; do
  module $m "$here/stubs/$m.swift"
done
module BodyXCore "$root"/Packages/BodyXCore/Sources/BodyXCore/*.swift
# no Objective-C selectors and no macros here: @objc, #selector, SwiftData's @Model and #Predicate are taken out of a copy
(cd "$root/App" && find . -name '*.swift') | while read -r f; do
  mkdir -p "$out/src/$(dirname "$f")"
  sed -E 's/@objc (private )?func/\1func/; s/#selector\([^)]*(\([^)]*\))?\)/Selector()/; s/^@Model$//; s/^(final class Workout[A-Za-z]+) \{/\1: PersistentModel {/; s/@(Relationship|Attribute)\([^)]*\)//; s/#Predicate<[A-Za-z]+> \{[^}]*\}/nil/' "$root/App/$f" > "$out/src/$f"
done
problems=$(swiftc -frontend -typecheck -swift-version 5 -module-name BodyX -I "$out" $(find "$out/src" -name '*.swift') 2>&1 \
  | grep -E "^/.*(error|warning): " | sort -u | sed "s#$out/src/#App/#")
echo "${problems:-the app type-checks}"
! grep -q "error: " <<< "$problems"
