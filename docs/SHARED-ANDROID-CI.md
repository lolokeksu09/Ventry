# Shared Android CI

## Scope and ownership

Ventry owns the reusable Build & Delivery components in `.github/actions/`. The public architecture repository remains the specification and evidence index, not an execution repository. First component: `android-clean-avd`, extracted from the measured dolg-book pilot (PRs #45/#47/#48/#50). No product, website, Admin, Delivery, release or signing workflow has been migrated by this PR.

## Contract v1

- Hosted Linux x64, Android 35 Google APIs x86_64, Pixel 6; caller enables KVM before invocation. Fixed profile intentionally limits the initial compatibility surface.
- Cache key fingerprints runner OS/image, emulator/system image metadata, action configuration and guard script contents. Restore only an exact key; cache only AVD files in the caller repository's GitHub Actions cache namespace. This is shared implementation, **not a cross-repository cache**.
- AVD seed must be booted and contain no caller package namespace or third-party packages. Save before tests; never save post-test state. A miss or unavailable seed uses a clean boot; the package guard and caller test failures remain fatal.
- Required `package-prefix` and trusted Bash `script` inputs. Use only in ordinary isolated QA jobs with contents:read; never in a privileged pull_request_target job or a signing context. Inputs are passed via environment, not inserted into shell source. Do not pass user-supplied commands.
- Pin the shared action to an accepted full commit SHA when calling from another repository. Each caller seeds its own main-branch cache. No changes to test assertions or variant boundaries. Rollback: restore original local action or emulator runner.
- The API UI probe from dolg-book is separately verified but still product-specific in its selectors and active-window expectations. Do not copy it blindly to other apps. Adopt after testing compatibility, including dialogs, lifecycle and accessibility. Gradle/Rust/artifact wrappers require separate measurements; do not wrap tools merely for uniformity.

## Verification

The Shared Android AVD contract workflow exercises actual prepare/reuse jobs on both hosted Linux runner types. It checks boot, API, snapshot availability, the real package rejection path using the Android system package and propagation of a synthetic failing caller exit status (17). The reuse jobs require exact cache hits. This tests the shared component, not any product's Android scenarios. No production deployment. Record cold and warm logs, exact tested SHA and runner/image keys before promoting; cross-repository consumers require their own real test run.

## Rollout

1. Shared contract passes, then pin the accepted revision.
2. Ventry Admin staging: retain its real Rust API, SSH fixture, instrumentation tests and owner-signed separation; use the shared AVD only after verifying prerequisites and the active release chain.
3. MONOLITH and Legion Control: inventory actual profiles and tests, pilot individually; maintain existing check names and release identity.
4. Only then consider reusable Gradle/Rust/APK verification layers and architecture registry evidence.

Measured original pilot: Native Smoke 1225s -> 639s, 88 tests, 317 hierarchy requests at the final promotion revision ([dolg-book PR #50](https://github.com/lolokeksu09/dolg-book/pull/50)). These results do not establish this new shared component's performance.
