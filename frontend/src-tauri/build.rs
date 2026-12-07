use std::path::Path;

fn main() {
    // Tauri validates that every configured resource path exists at build time.
    // The packaged backend sidecar is produced by scripts/build_backend.ps1 into
    // packaging/dist/aegis-backend. Create the directory if it is missing so a
    // fresh checkout (or CI) can run `cargo check`/`cargo build` before the
    // sidecar has ever been built. The directory is otherwise empty and ignored.
    if let Some(manifest_dir) = std::env::var_os("CARGO_MANIFEST_DIR") {
        let resource_dir = Path::new(&manifest_dir).join("..").join("..").join("packaging").join("dist").join("aegis-backend");
        let _ = std::fs::create_dir_all(&resource_dir);
    }
    tauri_build::build()
}
