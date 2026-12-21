# PromptBench Lite for Android

Native Kotlin companion app for offline deterministic prompt evaluation. It supports editable test cases, required and forbidden phrase checks, minimum response length, JSONL case import, and JSON report export. Evaluation happens on device; provider credentials are not stored or transmitted.

## Build

Open this `android/` directory in Android Studio (recent version with Android Gradle Plugin 8.7 support), let Gradle sync, then run the `app` configuration on an Android 8.0+ device or emulator. Android SDK 35 is used for compilation.

A debug APK is built by the Android GitHub Actions workflow for changes under `feature/android-*`. Download it from the workflow run's artifacts as `promptbench-lite-android-debug`. Debug APKs are for testing; they are not signed release builds.

## Current scope

The Android app is an alpha companion. It evaluates manually entered responses offline, imports cases as JSONL with `id`, `prompt`, and optional `checks`, and exports a JSON summary. It does not yet sync projects with the web app, persist a project database, call hosted model providers, or support every Python evaluator check (such as regex and maximum length).
