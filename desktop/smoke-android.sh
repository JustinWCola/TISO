#!/usr/bin/env bash
set -euo pipefail

adb install "$TISO_APK"
adb shell am start -W -n com.justinwcola.tiso.mobile/.MainActivity
for _ in {1..12}; do
  if adb shell uiautomator dump /sdcard/tiso-window.xml &&
    adb shell cat /sdcard/tiso-window.xml | grep -F 'TISO 服务地址' > /dev/null; then
    echo 'Android connection screen opened.'
    exit 0
  fi
  sleep 2
done

adb logcat -d -s AndroidRuntime
echo 'The Android connection screen did not open.' >&2
exit 1
