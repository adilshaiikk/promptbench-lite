# PromptBench Lite for Android

Native Kotlin companion app for offline deterministic prompt evaluation. It supports editable test cases, required and forbidden phrase checks, minimum response length, JSONL case import, and JSON report export. Evaluation happens on device; provider credentials are not stored or transmitted.

## Build

Open this `android/` directory in Android Studio with Android Gradle Plugin 8.11.1 and Gradle 8.13 support, let Gradle sync, then run the `app` configuration on an Android 8.0+ device or emulator. Android 16 / SDK 36 is used for compilation and targeting, matching the current Google Play new-app target requirement.

The Android GitHub Actions workflow runs evaluator unit tests and builds a debug APK plus an unsigned release AAB for changes under `feature/android-*`. Download it from the workflow run's artifacts as `promptbench-lite-android-debug`. Debug APKs are for testing; they are not signed release builds.

## Current scope

The Android app is an alpha companion. It evaluates manually entered responses offline, imports cases as JSONL with `id`, `prompt`, and optional `checks`, and exports a JSON summary. It does not yet sync projects with the web app, persist a project database, call hosted model providers, or support every Python evaluator check (such as regex and maximum length).


## Google Play preparation

A draft [privacy policy](../PRIVACY.md) describes the current offline behavior. The app stores the active draft locally in private app preferences; clearing app storage or uninstalling removes it. The app currently has no network permission and does not send data to a service. Complete Play Console Data safety and content declarations from the final release build and verify them against the manifest and dependencies before submission.

The CI release bundle is unsigned unless all four signing environment variables are configured. Do not upload the unsigned CI bundle to Play. Configure a protected upload keystore and verify the signed AAB, application ID, version code, target API, and Play Console pre-launch report before public release. A physical device and Play Console review are still required.
