# Tauri shell (Rust)

The native side is deliberately small; the UI talks to the backend over HTTPS/WSS itself.

| File | Purpose |
|---|---|
| `src/lib.rs` | Commands: `credential_get/set/delete` (refresh token in the OS credential store: Windows Credential Manager, macOS Keychain, Linux keyutils) and `save_text_file` (native save dialog, writes only to the chosen path) |
| `tauri.conf.json` | Window, CSP, bundle (NSIS current-user installer and MSI), WebView2 bootstrapper |
| `capabilities/default.json` | Web-view permissions: `core:default` only |
| `icons/` | Generated from `../app-icon.svg` with `npm run tauri -- icon app-icon.svg -o src-tauri/icons` |

Security notes: the credential commands use one fixed entry (service `FixWithClicks`, account `refresh-token`); the web view cannot read arbitrary secrets or files. File names for exports are sanitised.

Tests: `cargo test` (file-name sanitising). Local USB/serial access does not belong here; see `apps/hardware-bridge`.
