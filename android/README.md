# PromptBench Lite for Android

Native Kotlin companion app for offline deterministic prompt evaluation. It supports editable test cases, required and forbidden phrase checks, minimum response length, JSONL case import, and JSON report export. Evaluation happens on device; provider credentials are not stored or transmitted.

## Build

Open this `android/` directory in Android Studio (recent version with Android Gradle Plugin 8.7 support), let Gradle sync, then run the `app` configuration on an Android 8.0+ device or emulator. Android SDK 35 is used for compilation.

The app is an early companion implementation. It does not yet sync workspaces or call hosted model providers.
