# PromptBench Lite Desktop

The Windows and macOS desktop launcher starts the local Streamlit app and opens it in the system browser. This uses the operating system's browser engine and avoids bundling Chromium. The launcher shows startup status and a recovery message if the local server does not become ready.

## Development

Install the desktop dependencies, then run `python desktop/launcher.py`. Windows and macOS packages are built by the desktop workflow for branches named `feature/desktop-*`. Artifacts are limited to 500 MB by CI.

## Release validation

CI checks launcher helpers and builds the platform bundles. The bundles have not yet been installed and smoke-tested on physical Windows and macOS machines. Windows code signing and macOS signing and notarization are not configured, so downloaded releases may show operating system trust prompts.
