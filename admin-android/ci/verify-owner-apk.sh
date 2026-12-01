#!/usr/bin/env bash
set -euo pipefail
[[ $# = 1 && -f "$1" ]]
aapt="$ANDROID_HOME/build-tools/35.0.0/aapt"
apk="$1"
version_code="$(sed -nE 's/^[[:space:]]*versionCode = ([0-9]+)$/\1/p' admin-android/app/build.gradle.kts)"
version_name="$(sed -nE 's/^[[:space:]]*versionName = "([^"]+)"$/\1/p' admin-android/app/build.gradle.kts)"
[[ "$version_code" =~ ^[1-9][0-9]*$ && "$version_name" =~ ^[0-9]+\.[0-9]+\.[0-9]+-alpha\.[0-9]+$ ]]
badging="$("$aapt" dump badging "$apk")"
grep -Fq "package: name='dev.ventry.admin.staging' versionCode='$version_code' versionName='$version_name'" <<< "$badging"
if grep -q '^application-debuggable' <<< "$badging"; then
    echo 'Owner APK must not be debuggable' >&2
    exit 1
fi
manifest="$("$aapt" dump xmltree "$apk" AndroidManifest.xml)"
grep -F 'android:allowBackup' <<< "$manifest" | grep -Fq '0x0'
grep -F 'android:usesCleartextTraffic' <<< "$manifest" | grep -Fq '0x0'
echo "OWNER_APK_IDENTITY_OK $version_name ($version_code)"
