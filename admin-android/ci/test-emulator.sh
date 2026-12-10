#!/usr/bin/env bash
set -euo pipefail
adb wait-for-device
adb reverse tcp:18081 tcp:18081
adb install -r admin-android/app/build/outputs/apk/debug/app-debug.apk
adb install -r admin-android/app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
# The short-lived CI-only credential is passed at runtime, never compiled into APK.
operator="$(cat "$RUNNER_TEMP/ventry-admin-token")"
adb shell am instrument -w -e class dev.ventry.admin.StagingIntegrationTest -e origin http://127.0.0.1:18081 -e operator "$operator" \
    dev.ventry.admin.staging.test/androidx.test.runner.AndroidJUnitRunner | tee "$RUNNER_TEMP/ventry-admin-instrumentation.txt"
grep -Eq 'OK \(3 tests\)' "$RUNNER_TEMP/ventry-admin-instrumentation.txt"
echo VENTRY_ADMIN_REAL_API_EMULATOR_PASS

adb reverse tcp:2222 tcp:2222
dir="$RUNNER_TEMP/admin-ssh"
# Only ephemeral CI keys. Never use owner credentials.
key="$(base64 -w0 "$dir/client")"
pin="$(awk '{print $1" "$2}' "$dir/host.pub" | base64 -w0)"
wrong="$(awk '{print $1" "$2}' "$dir/wrong-host.pub" | base64 -w0)"
adb shell am instrument -w -e class dev.ventry.admin.SshTransportIntegrationTest \
    -e ssh_key "$key" -e ssh_pin "$pin" -e ssh_wrong_pin "$wrong" \
    dev.ventry.admin.staging.test/androidx.test.runner.AndroidJUnitRunner | tee "$RUNNER_TEMP/ventry-admin-ssh-instrumentation.txt"
grep -Eq 'OK \(1 test\)' "$RUNNER_TEMP/ventry-admin-ssh-instrumentation.txt"
echo VENTRY_ADMIN_SSH_EMULATOR_PASS
