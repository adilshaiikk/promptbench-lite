# PromptBench Lite Desktop

This desktop package hosts the existing Streamlit interface inside a native window using PySide6. It keeps the CLI and web app unchanged.

## Development

Install the optional desktop dependencies, then run `python desktop/launcher.py`. Windows and macOS release packages are built by the desktop workflow for branches named `feature/desktop-*`.

The desktop packaging is experimental until installed and smoke-tested on real Windows and macOS machines. The signed/notarized macOS release and Windows code-signing setup are not configured yet.
