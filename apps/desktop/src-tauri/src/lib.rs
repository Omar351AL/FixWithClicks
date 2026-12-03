//! Native side of the FixWithClicks desktop application.
//!
//! Deliberately small: the UI talks to the backend over HTTPS/WebSocket itself. The
//! native layer only provides what a web view cannot do safely:
//!
//! * storing the refresh token in the operating-system credential store
//!   (a single fixed entry; the web view cannot read or write arbitrary secrets);
//! * saving exported reports to a file the user picks in a native dialog
//!   (no general file-system access is exposed to the web view).
//!
//! Local USB/serial instrument access will live in a separate hardware bridge
//! (see `apps/hardware-bridge`), not in this process.

use tauri_plugin_dialog::DialogExt;

const CREDENTIAL_SERVICE: &str = "FixWithClicks";
const CREDENTIAL_ACCOUNT: &str = "refresh-token";
const MAX_TOKEN_LENGTH: usize = 512;
const MAX_EXPORT_BYTES: usize = 20 * 1024 * 1024;

fn credential_entry() -> Result<keyring::Entry, String> {
    keyring::Entry::new(CREDENTIAL_SERVICE, CREDENTIAL_ACCOUNT).map_err(|e| e.to_string())
}

/// Read the remembered refresh token, if any.
#[tauri::command]
fn credential_get() -> Result<Option<String>, String> {
    match credential_entry()?.get_password() {
        Ok(value) => Ok(Some(value)),
        Err(keyring::Error::NoEntry) => Ok(None),
        Err(e) => Err(e.to_string()),
    }
}

/// Store the refresh token (replacing any previous one).
#[tauri::command]
fn credential_set(value: String) -> Result<(), String> {
    if value.is_empty() || value.len() > MAX_TOKEN_LENGTH {
        return Err("Invalid token length".into());
    }
    credential_entry()?.set_password(&value).map_err(|e| e.to_string())
}

/// Remove the remembered refresh token. Succeeds when nothing is stored.
#[tauri::command]
fn credential_delete() -> Result<(), String> {
    match credential_entry()?.delete_credential() {
        Ok(()) | Err(keyring::Error::NoEntry) => Ok(()),
        Err(e) => Err(e.to_string()),
    }
}

/// Keep only safe characters for the suggested file name.
fn sanitize_file_name(name: &str) -> String {
    let cleaned: String = name
        .chars()
        .filter(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.'))
        .take(120)
        .collect();
    if cleaned.is_empty() || cleaned.starts_with('.') {
        "fixwithclicks-export.txt".to_string()
    } else {
        cleaned
    }
}

/// Show a native "Save as" dialog and write `content` to the chosen path.
/// Returns `false` when the user cancels.
#[tauri::command]
async fn save_text_file(app: tauri::AppHandle, default_name: String, content: String) -> Result<bool, String> {
    if content.len() > MAX_EXPORT_BYTES {
        return Err("Export is too large".into());
    }
    let picked = app
        .dialog()
        .file()
        .set_file_name(sanitize_file_name(&default_name))
        .blocking_save_file();
    let Some(file_path) = picked else {
        return Ok(false);
    };
    let path = file_path.into_path().map_err(|e| e.to_string())?;
    std::fs::write(&path, content).map_err(|e| e.to_string())?;
    Ok(true)
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .invoke_handler(tauri::generate_handler![
            credential_get,
            credential_set,
            credential_delete,
            save_text_file
        ])
        .run(tauri::generate_context!())
        .expect("error while running the FixWithClicks desktop application");
}

#[cfg(test)]
mod tests {
    use super::sanitize_file_name;

    #[test]
    fn file_names_are_sanitised() {
        assert_eq!(sanitize_file_name("report-1.md"), "report-1.md");
        // Path separators are dropped; names that would start with a dot fall back to the default.
        assert_eq!(sanitize_file_name("../../etc/passwd"), "fixwithclicks-export.txt");
        assert_eq!(sanitize_file_name("..\\windows"), "fixwithclicks-export.txt");
        assert_eq!(sanitize_file_name("reports/../x.md"), "reports..x.md");
        assert_eq!(sanitize_file_name(""), "fixwithclicks-export.txt");
        assert_eq!(sanitize_file_name("a b&c.json"), "abc.json");
    }
}
