//! AEGIS desktop shell.
//!
//! The shell is deliberately thin: it renders the React UI and provides the
//! local API token to the webview. All security decisions live in the Python
//! backend.

use std::path::PathBuf;

/// Return the local API token to the webview.
///
/// In debug builds the token is read from the dev token file written by the
/// backend when `AEGIS_DEV_MODE=true`. Packaged builds must obtain the token
/// through a production provisioning mechanism (tracked for Phase 8); until
/// that exists this command fails closed.
#[tauri::command]
fn get_api_token() -> Result<String, String> {
    if !cfg!(debug_assertions) {
        return Err(
            "Token provisioning for packaged builds is not implemented yet (Phase 8).".to_string(),
        );
    }

    let base = std::env::var("LOCALAPPDATA")
        .map_err(|_| "LOCALAPPDATA is not set".to_string())?;
    let path: PathBuf = PathBuf::from(base)
        .join("AEGIS")
        .join("secrets")
        .join("dev_token.txt");

    let token = std::fs::read_to_string(&path)
        .map_err(|_| "AEGIS dev token not found. Start the backend in dev mode first.".to_string())?;
    Ok(token.trim().to_string())
}

pub fn run() {
    tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![get_api_token])
        .run(tauri::generate_context!())
        .expect("error while running AEGIS");
}
