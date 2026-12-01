#!/usr/bin/env bash
set -euo pipefail
helper="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/run.sh"
# Exercise the real package guard against the Android system package.
set +e
guard_output=$(VENTRY_CI_PACKAGE_PREFIX=android bash "$helper" seed 2>&1)
guard_rc=$?
set -e
[[ "$guard_rc" == 1 && "$guard_output" == *'Unexpected caller package'* ]]
echo VENTRY_PRISTINE_GUARD_NEGATIVE_PASS
# Failure propagation is checked without suppressing a real caller failure.
set +e
VENTRY_CI_TEST_COMMAND='exit 17' bash "$helper" run
rc=$?
set -e
[[ "$rc" == 17 ]]
echo VENTRY_CALLER_FAILURE_PROPAGATION_PASS
[[ "$(adb shell getprop ro.build.version.sdk | tr -d '\r')" == 35 ]]
echo VENTRY_SHARED_AVD_CONTRACT_PASS
