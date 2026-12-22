# PromptBench Lite for Android

Native Kotlin companion app for offline deterministic prompt evaluation. It supports editable test cases, required and forbidden phrase checks, minimum response length, JSONL case import, and JSON report export. Evaluation happens on device; provider credentials are not stored or transmitted.

## Build

Open this `android/` directory in Android Studio with Android Gradle Plugin 8.11.1 and Gradle 8.13 support, let Gradle sync, then run the `app` configuration on an Android 8.0+ device or emulator. Android 16 / SDK 36 is used for compilation and targeting, matching the current Google Play new-app target requirement.

The Android GitHub Actions workflow runs evaluator unit tests, builds a debug APK and release AAB, then runs Android UI tests on an API 36 emulator for changes under `feature/android-*`. The release AAB is signed only when all four protected signing secrets below are configured. Debug APKs are for testing; they are not signed release builds.

## Current scope

The Android app is an alpha companion. It evaluates manually entered responses offline, imports cases as JSONL with `id`, `prompt`, and optional `checks`, and exports a JSON summary. It does not yet sync projects with the web app, persist a project database, call hosted model providers, or support every Python evaluator check (such as regex and maximum length).


## Google Play preparation

A draft [privacy policy](../PRIVACY.md) describes the current offline behavior. The app stores the active draft locally in private app preferences; clearing app storage or uninstalling removes it. The app currently has no network permission and does not send data to a service. Complete Play Console Data safety and content declarations from the final release build and verify them against the manifest and dependencies before submission.

The CI release bundle is unsigned unless all four signing secrets are configured. The Android workflow accepts these GitHub Actions secrets:

- `ANDROID_KEYSTORE_BASE64`: base64-encoded upload keystore file
- `ANDROID_KEYSTORE_PASSWORD`
- `ANDROID_KEY_ALIAS`
- `ANDROID_KEY_PASSWORD`

Create a new upload keystore in Android Studio using **Build > Generate Signed Bundle / APK > Android App Bundle > Create new**. Keep the `.jks` file and passwords out of Git and this repository. Back up the keystore securely: losing it can prevent future uploads unless Play support resets the upload key. Convert the keystore file to base64 locally, then add the four values under **GitHub repository Settings > Secrets and variables > Actions**. Never paste private key material or passwords into an issue, PR, or chat. With no secrets configured, CI continues to produce an unsigned AAB. If only some signing secrets are configured, the signing setup fails instead of silently producing a release.

On Windows PowerShell, encode the keystore locally with:

```powershell
$keystorePath = "C:\\secure\\promptbench-upload.jks"
[Convert]::ToBase64String([IO.File]::ReadAllBytes($keystorePath))
```

Copy that command's output directly into the `ANDROID_KEYSTORE_BASE64` GitHub secret. Enter the three passwords/alias into their matching secrets. Do not paste any of these values into chat or commit them to the repository.

For first publication, enroll in Play App Signing and let Google manage the app-signing key; use the local upload key for future AAB uploads. Verify the signed AAB, application ID, version code, target API, declarations, store assets, and Play Console pre-launch report before public release. Physical-device testing and Play Console review are still required.
