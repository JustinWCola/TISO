#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

tauri=./node_modules/.bin/tauri
"$tauri" android init --ci --skip-targets-install
app_dir=src-tauri/gen/android/app
# Keep local and CI builds on the same stable Android SDK.
sed -i -E 's/(compileSdk|targetSdk) = [0-9]+/\1 = 36/' "$app_dir/build.gradle.kts"
cp android/MainActivity.kt "$app_dir/src/main/java/com/justinwcola/tiso/mobile/MainActivity.kt"
icons="$(mktemp -d)"
trap 'rm -rf "$icons"' EXIT
"$tauri" icon ../assets/tiso-logo.svg --output "$icons"
cp -a "$icons/android/." "$app_dir/src/main/res/"
export CARGO_PROFILE_DEV_DEBUG="${CARGO_PROFILE_DEV_DEBUG:-0}"
"$tauri" android build --ci --apk --target aarch64 x86_64 "$@" -- --locked
