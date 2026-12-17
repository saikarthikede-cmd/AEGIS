//! AEGIS desktop shell.
//!
//! The shell is deliberately thin: it renders the React UI, launches the bundled
//! Python backend sidecar in packaged builds, and provides the local API token to
//! the webview. All security decisions live in the Python backend.

use std::path::PathBuf;
#[cfg(not(debug_assertions))]
use std::net::{SocketAddr, TcpStream};
#[cfg(not(debug_assertions))]
use std::process::{Child, Command};
#[cfg(not(debug_assertions))]
use std::thread;
#[cfg(not(debug_assertions))]
use std::time::{Duration, Instant};
#[cfg(not(debug_assertions))]
use std::sync::Mutex;
use std::sync::OnceLock;

use base64::engine::general_purpose::STANDARD as BASE64;
#[cfg(not(debug_assertions))]
use base64::engine::general_purpose::URL_SAFE_NO_PAD as BASE64URL;
use base64::Engine;
use ed25519_dalek::{Signer, SigningKey};
#[cfg(not(debug_assertions))]
use rand_core::RngCore;
use rand_core::OsRng;
#[cfg(not(debug_assertions))]
use tauri::Manager;

static APPROVAL_SIGNING_KEY: OnceLock<SigningKey> = OnceLock::new();

/// API token generated for this launch. In packaged builds it is shared with the
/// backend child through the environment; the webview obtains it via IPC only.
static API_TOKEN: OnceLock<String> = OnceLock::new();

/// The packaged backend child process, kept alive for the app's lifetime.
#[cfg(not(debug_assertions))]
static BACKEND_CHILD: OnceLock<Mutex<Option<Child>>> = OnceLock::new();

/// Machine policy location for the administrator egress switch (64-bit view).
#[cfg(all(target_os = "windows", not(debug_assertions)))]
const EGRESS_POLICY_KEY: &str = r"SOFTWARE\Policies\AEGIS";
#[cfg(all(target_os = "windows", not(debug_assertions)))]
const EGRESS_POLICY_VALUE: &str = "AllowExternalEgress";

/// Pure rule mapping the policy value to the backend's egress flag.
///
/// Sending is enabled only by a present DWORD equal to `1`. A missing value, any
/// other value, or a read error all mean `"false"` (fail closed).
// Only the release launcher calls this; debug builds use the dev backend.
#[cfg_attr(debug_assertions, allow(dead_code))]
fn egress_flag_to_env(value: Option<u32>) -> &'static str {
    match value {
        Some(1) => "true",
        _ => "false",
    }
}

/// Read the administrator egress switch from the machine policy (release only).
///
/// Uses the 64-bit registry view so the value is found even from a 32-bit
/// process. The app never writes this value and never reads it from a file in
/// the user's profile.
#[cfg(all(target_os = "windows", not(debug_assertions)))]
fn external_egress_enabled() -> &'static str {
    use winreg::enums::{HKEY_LOCAL_MACHINE, KEY_READ, KEY_WOW64_64KEY};
    use winreg::RegKey;

    let value = RegKey::predef(HKEY_LOCAL_MACHINE)
        .open_subkey_with_flags(EGRESS_POLICY_KEY, KEY_READ | KEY_WOW64_64KEY)
        .and_then(|key| key.get_value::<u32, _>(EGRESS_POLICY_VALUE))
        .ok();
    egress_flag_to_env(value)
}

/// Non-Windows release builds cannot read the Windows policy; fail closed.
#[cfg(all(not(target_os = "windows"), not(debug_assertions)))]
fn external_egress_enabled() -> &'static str {
    "false"
}

fn approval_signing_key() -> &'static SigningKey {
    APPROVAL_SIGNING_KEY.get_or_init(|| SigningKey::generate(&mut OsRng))
}

#[cfg(not(debug_assertions))]
fn generate_api_token() -> String {
    let mut bytes = [0u8; 32];
    OsRng.fill_bytes(&mut bytes);
    BASE64URL.encode(bytes)
}

/// Sign the server-provided canonical approval challenge only after an explicit
/// native Windows confirmation. The private key never leaves this Tauri process.
#[tauri::command]
fn sign_disclosure_approval(challenge_b64: String) -> Result<String, String> {
    let message = BASE64
        .decode(challenge_b64)
        .map_err(|_| "Invalid approval challenge".to_string())?;
    if message.len() > 4096 {
        return Err("Approval challenge is too large".to_string());
    }
    let challenge: serde_json::Value =
        serde_json::from_slice(&message).map_err(|_| "Invalid approval challenge".to_string())?;
    let summary = format!(
        "Approve this exact external disclosure?\n\nProvider: {}\nAgent: {}\nTask: {}\nWorkspace: {}\nPayload SHA-256: {}\n\nOnly approve if you reviewed the exact payload shown in AEGIS.",
        challenge["provider"].as_str().unwrap_or("unknown"),
        challenge["agent"].as_str().unwrap_or("unknown"),
        challenge["task"].as_str().unwrap_or("unknown"),
        challenge["workspace_id"].as_str().unwrap_or("unknown"),
        challenge["payload_hash"].as_str().unwrap_or("unknown"),
    );
    if !confirm_approval_native(&summary)? {
        return Err("Approval cancelled by user".to_string());
    }
    let signature = approval_signing_key().sign(&message);
    Ok(BASE64.encode(signature.to_bytes()))
}

#[cfg(target_os = "windows")]
fn confirm_approval_native(summary: &str) -> Result<bool, String> {
    use std::ffi::c_void;
    const MB_YESNO: u32 = 0x0000_0004;
    const MB_ICONWARNING: u32 = 0x0000_0030;
    const MB_DEFBUTTON2: u32 = 0x0000_0100;
    const IDYES: i32 = 6;

    #[link(name = "user32")]
    extern "system" {
        fn MessageBoxW(
            hwnd: *mut c_void,
            text: *const u16,
            caption: *const u16,
            kind: u32,
        ) -> i32;
    }

    let text: Vec<u16> = summary.encode_utf16().chain(std::iter::once(0)).collect();
    let caption: Vec<u16> = "AEGIS — Confirm External Disclosure"
        .encode_utf16()
        .chain(std::iter::once(0))
        .collect();
    // SAFETY: both strings are NUL-terminated UTF-16 buffers that remain alive
    // through the synchronous MessageBoxW call; null HWND is permitted.
    let result = unsafe {
        MessageBoxW(
            std::ptr::null_mut(),
            text.as_ptr(),
            caption.as_ptr(),
            MB_YESNO | MB_ICONWARNING | MB_DEFBUTTON2,
        )
    };
    if result == 0 {
        Err("Native approval dialog failed".to_string())
    } else {
        Ok(result == IDYES)
    }
}

#[cfg(not(target_os = "windows"))]
fn confirm_approval_native(_summary: &str) -> Result<bool, String> {
    Err("Native approval is only supported on Windows".to_string())
}

/// Return this Tauri process's approval verification key to the local UI.
#[tauri::command]
fn get_approval_public_key() -> String {
    BASE64.encode(approval_signing_key().verifying_key().to_bytes())
}

/// Return the local API token to the webview.
///
/// Packaged builds launch the backend sidecar with a token generated for this
/// launch; the shell holds it in memory and hands it to the trusted webview over
/// IPC. It is never written to disk. Debug builds read the dev token written by
/// the backend in dev mode.
#[tauri::command]
fn get_api_token() -> Result<String, String> {
    if !cfg!(debug_assertions) {
        return API_TOKEN
            .get()
            .cloned()
            .ok_or_else(|| "Backend is not running".to_string());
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

/// Locate the bundled backend executable inside the resource directory.
#[cfg(not(debug_assertions))]
fn bundled_backend_exe(resource_dir: &std::path::Path) -> Option<PathBuf> {
    let candidate = resource_dir.join("aegis-backend").join("aegis-backend.exe");
    if candidate.is_file() {
        return Some(candidate);
    }
    // Fall back to a flat layout if a future bundle places the exe directly.
    let flat = resource_dir.join("aegis-backend.exe");
    flat.is_file().then_some(flat)
}

/// Launch the packaged backend sidecar with a per-launch token.
///
/// Only runs in release builds. Debug builds use `scripts/dev.ps1`, which starts
/// the backend under the developer's control. Failure to spawn is non-fatal: the
/// UI reports an unreachable backend rather than the process crashing.
#[cfg(not(debug_assertions))]
fn launch_backend(app: &tauri::AppHandle) {
    let resource_dir = match app.path().resource_dir() {
        Ok(dir) => dir,
        Err(error) => {
            eprintln!("AEGIS: could not resolve resource dir: {error}");
            return;
        }
    };
    let exe = match bundled_backend_exe(&resource_dir) {
        Some(path) => path,
        None => {
            eprintln!("AEGIS: bundled backend not found under {resource_dir:?}");
            return;
        }
    };

    let token = generate_api_token();

    let mut command = Command::new(&exe);
    command
        .current_dir(&resource_dir)
        .env("AEGIS_API_TOKEN", &token)
        .env("AEGIS_ENVIRONMENT", "production")
        .env("AEGIS_DEV_MODE", "false")
        .env("AEGIS_HOST", "127.0.0.1")
        .env("AEGIS_PORT", "8765")
        .env("AEGIS_OPERATING_MODE", "strict_local")
        .env("AEGIS_EXTERNAL_EGRESS_ENABLED", external_egress_enabled())
        .env("AEGIS_ALLOW_NON_LOOPBACK_BIND", "false")
        .env("AEGIS_EXTRA_ORIGINS", "");

    #[cfg(target_os = "windows")]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        command.creation_flags(CREATE_NO_WINDOW);
    }

    match command.spawn() {
        Ok(mut child) => {
            // Wait briefly for the local API to accept this launch's token before
            // exposing the token to the webview. The authenticated probe prevents
            // a stale/foreign listener on the port from being mistaken for AEGIS.
            let address: SocketAddr = "127.0.0.1:8765".parse().expect("static address");
            let request = format!(
                "GET /api/v1/workspaces HTTP/1.1\r\nHost: 127.0.0.1:8765\r\nX-AEGIS-Token: {token}\r\nConnection: close\r\n\r\n"
            );
            let deadline = Instant::now() + Duration::from_secs(20);
            let mut ready = false;
            while Instant::now() < deadline {
                if child.try_wait().ok().flatten().is_some() {
                    break;
                }
                if let Ok(mut stream) = TcpStream::connect_timeout(&address, Duration::from_millis(250)) {
                    use std::io::{Read, Write};
                    let _ = stream.set_read_timeout(Some(Duration::from_millis(500)));
                    if stream.write_all(request.as_bytes()).is_ok() {
                        let mut response = [0u8; 128];
                        if let Ok(count) = stream.read(&mut response) {
                            let header = String::from_utf8_lossy(&response[..count]);
                            if header.starts_with("HTTP/1.1 200") || header.starts_with("HTTP/1.0 200") {
                                ready = true;
                                break;
                            }
                        }
                    }
                }
                thread::sleep(Duration::from_millis(200));
            }

            if !ready {
                eprintln!("AEGIS: backend did not pass the authenticated readiness check");
                let _ = child.kill();
                let _ = child.wait();
                return;
            }

            let _ = API_TOKEN.set(token);
            let holder = BACKEND_CHILD.get_or_init(|| Mutex::new(None));
            if let Ok(mut guard) = holder.lock() {
                *guard = Some(child);
            }
            println!("AEGIS: backend sidecar started and authenticated");
        }
        Err(error) => eprintln!("AEGIS: failed to start backend sidecar: {error}"),
    }
}

#[cfg(debug_assertions)]
fn launch_backend(_app: &tauri::AppHandle) {
    // Development: the backend is started separately (scripts/dev.ps1).
}

#[cfg(not(debug_assertions))]
fn stop_backend() {
    if let Some(holder) = BACKEND_CHILD.get() {
        if let Ok(mut guard) = holder.lock() {
            if let Some(mut child) = guard.take() {
                let _ = child.kill();
                let _ = child.wait();
            }
        }
    }
}

#[cfg(debug_assertions)]
fn stop_backend() {}

pub fn run() {
    tauri::Builder::default()
        .setup(|app| {
            launch_backend(app.handle());
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            get_api_token,
            get_approval_public_key,
            sign_disclosure_approval
        ])
        .build(tauri::generate_context!())
        .expect("error while building AEGIS")
        .run(|_app, event| {
            if let tauri::RunEvent::ExitRequested { .. } | tauri::RunEvent::Exit = event {
                stop_backend();
            }
        });
}

#[cfg(test)]
mod tests {
    use super::egress_flag_to_env;

    #[test]
    fn egress_flag_requires_an_explicit_dword_of_one() {
        // Missing value, zero, or any other value must fail closed.
        assert_eq!(egress_flag_to_env(None), "false");
        assert_eq!(egress_flag_to_env(Some(0)), "false");
        assert_eq!(egress_flag_to_env(Some(2)), "false");
        assert_eq!(egress_flag_to_env(Some(u32::MAX)), "false");
        // Only an explicit 1 enables sending.
        assert_eq!(egress_flag_to_env(Some(1)), "true");
    }
}
