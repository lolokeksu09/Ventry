#!/usr/bin/env bash
set -euo pipefail
umask 077
for name in ADMIN_KEYSTORE ADMIN_STORE_PASSWORD ADMIN_KEY_ALIAS ADMIN_KEY_PASSWORD EXPECTED_CERT; do
    [[ -n "${!name:-}" ]] || { echo "Missing configured owner signing input: $name" >&2; exit 1; }
done
[[ "$EXPECTED_CERT" =~ ^[0-9a-fA-F]{64}$ ]]
tools="$ANDROID_HOME/build-tools/35.0.0"
tmp="$(mktemp -d "$RUNNER_TEMP/admin-sign.XXXXXXXX")"
trap 'rm -rf "$tmp"' EXIT
printf '%s' "$ADMIN_KEYSTORE" | base64 --decode > "$tmp/owner.jks"
unset ADMIN_KEYSTORE
input=admin-android/app/build/outputs/apk/owner/app-owner-unsigned.apk
bash admin-android/ci/verify-owner-apk.sh "$input"
"$tools/zipalign" -P 16 -f 4 "$input" "$tmp/aligned.apk"
"$tools/apksigner" sign --ks "$tmp/owner.jks" --ks-key-alias "$ADMIN_KEY_ALIAS" \
    --ks-pass env:ADMIN_STORE_PASSWORD --key-pass env:ADMIN_KEY_PASSWORD \
    --out "$tmp/signed.apk" "$tmp/aligned.apk"
unset ADMIN_STORE_PASSWORD ADMIN_KEY_PASSWORD ADMIN_KEY_ALIAS
"$tools/apksigner" verify --verbose --print-certs "$tmp/signed.apk" > "$tmp/cert.txt"
mapfile -t signers < <(awk -F': ' '/^Signer #[0-9]+ certificate SHA-256 digest: /{print tolower($2)}' "$tmp/cert.txt")
[[ "${#signers[@]}" = 1 && "${signers[0]}" == "${EXPECTED_CERT,,}" ]] || { echo 'Owner signing certificate mismatch' >&2; exit 1; }
"$tools/zipalign" -c -P 16 4 "$tmp/signed.apk"
bash admin-android/ci/verify-owner-apk.sh "$tmp/signed.apk"
out="$RUNNER_TEMP/admin-owner"
mkdir -m 700 "$out"
cp "$tmp/signed.apk" "$out/Ventry-Admin-owner.apk"
printf '%s\n' "${signers[0]}" > "$out/CERT_SHA256"
printf '%s\n' "$GITHUB_SHA" > "$out/REVISION"
(cd "$out" && sha256sum Ventry-Admin-owner.apk > SHA256SUMS)
echo OWNER_APK_SIGNATURE_OK
