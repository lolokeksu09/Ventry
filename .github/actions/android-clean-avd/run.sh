#!/usr/bin/env bash
set -euo pipefail
: "${VENTRY_CI_PACKAGE_PREFIX:?Package namespace required}"
[[ "$VENTRY_CI_PACKAGE_PREFIX" =~ ^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)*$ ]]
[[ "$(adb shell getprop sys.boot_completed | tr -d '\r')" == 1 ]]
packages=$(adb shell pm list packages | tr -d '\r')
while IFS= read -r line; do
  if [[ "$line" == "package:$VENTRY_CI_PACKAGE_PREFIX" || "$line" == "package:$VENTRY_CI_PACKAGE_PREFIX."* ]]; then
    echo 'Unexpected caller package on pristine emulator' >&2
    exit 1
  fi
done <<< "$packages"
third_party=$(adb shell pm list packages -3 | tr -d '\r')
if [[ -n "$third_party" ]]; then
  echo 'Unexpected third-party packages on pristine emulator' >&2
  exit 1
fi

case "${1:-}" in
  seed)
    echo 'VENTRY_PRISTINE_AVD_SEED_OK'
    ;;
  run)
    : "${VENTRY_CI_TEST_COMMAND:?Required emulator test command is missing}"
    start=$(date +%s)
    report_duration() {
      local rc=$?
      echo "VENTRY_EMULATOR_TEST_SECONDS=$(($(date +%s)-start)) exit=$rc"
      if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
        printf 'Emulator test command: %s seconds (exit %s)\n' "$(($(date +%s)-start))" "$rc" >> "$GITHUB_STEP_SUMMARY"
      fi
    }
    trap report_duration EXIT
    bash -c "$VENTRY_CI_TEST_COMMAND"
    ;;
  *)
    echo 'Usage: run.sh seed|run' >&2
    exit 2
    ;;
esac
