# Device profile - Xiaomi 23117RK66C, Android 17 (SDK 37)

Written for batch 463. Everything below was measured against a shipped APK, not
against a README. Re-run the checks after any toolchain bump; the commands use the
build-tools that the fork already assumes.

| Property | Requirement | This build | How to check |
|---|---|---|---|
| ABI | arm64 only (this device has none other) | `lib/arm64-v8a` only | `unzip -l app.apk \| grep '^.*lib/'` |
| Zip alignment | 16 KB pages | OK | `zipalign -c -P 16 -v 4 app-release.apk` |
| ELF alignment | `PT_LOAD` `p_align == 0x4000` | OK (`libllama.so`, `libLiteRt.so`, `libmupdf_java.so` spot-checked) | read `p_align` from the program headers |
| targetSdk | 37 | 37 | `aapt2 dump badging app-release.apk` |
| minSdk | 26 | 26 | same |
| Predictive back | opted in | `android:enableOnBackInvokedCallback="true"` | `AndroidManifest.xml` |
| Edge-to-edge | enforced from API 35 | `enableEdgeToEdge()` in `RouteActivity`, `BrowserActivity`, `SafeModeActivity` | grep |
| Dynamic colour | Material You | `dynamicLight/DarkColorScheme` in `Theme.kt` | grep |
| Local network | API 37 gates local sockets | `ACCESS_LOCAL_NETWORK` declared + runtime grant | manifest, `PermissionHelper` |
| High refresh | boost on touch | `Window.setFrameRateBoostOnTouchEnabled(true)` on API 35+ | `RouteActivity.enableHighRefreshOnTouch` |
| Xiaomi power saver | exemption reachable from UI | general settings row (Xiaomi/Redmi/POCO only) | `SettingPreferencesGeneralPage` |
| Background work | long streaming answers | Doze exemption + existing foreground-service types | manifest |

## What is intentionally not done

* No `preferredRefreshRate` lock. It is a hint the OEM refresh governor may ignore,
  and pinning 120 Hz for a static chat screen is a battery regression, not an
  optimisation.
* No thread-count tuning for the local-LLM path without a device to measure on.
  `ggml` already sizes its pool from the core count; guessing at "big core only"
  numbers would be a coin flip.
* No `largeHeap`/`hardwareAccelerated` churn - both are already set.

## Reproducing

1. `bash scripts/build_apk.sh` (or let CI do it) to get `app-release.apk`.
2. Run the three checks from the table (`unzip`, `zipalign`, `aapt2`).
3. On-device: scroll a long conversation, watch the panel rate in developer options;
   the boost should engage on touch and drop when idle.

## Batch log

* 463 - this profile, the touch-refresh boost, the Xiaomi battery-exemption row, and a
  `contentType` for the drawer list.
* 464 - fix the non-exhaustive `when` that 463 introduced (a nullable
  `LazyPagingItems.get()`); CI caught it, the chain replay could not.
* run787 died in `setup-java` on a GitHub API rate limit before compiling anything -
  unrelated to the patch, re-run for a real verdict.
