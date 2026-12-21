use std::{env, fs, path::Path};

fn main() {
    // Recompile the desktop shell when the package script changes its build identity.
    println!("cargo:rerun-if-env-changed=AEGIS_BUILD_VERSION");
    println!("cargo:rerun-if-env-changed=AEGIS_BUILD_COMMIT");

    // Generate compile-time constants in the build output. This is more reliable
    // than option_env! when Cargo reuses a prior build, and is inherited by the
    // packaged sidecar through the Tauri launcher.
    let version = env::var("AEGIS_BUILD_VERSION").unwrap_or_else(|_| "unknown".to_string());
    let commit = env::var("AEGIS_BUILD_COMMIT").unwrap_or_else(|_| "unknown".to_string());
    println!("cargo:warning=AEGIS build identity version={version} commit={commit}");
    let out_dir = env::var_os("OUT_DIR").expect("OUT_DIR is set by Cargo");
    let generated = format!(
        "pub const BUILD_VERSION: &str = {version:?};\npub const BUILD_COMMIT: &str = {commit:?};\n"
    );
    fs::write(Path::new(&out_dir).join("build_identity.rs"), generated)
        .expect("write build identity constants");

    // Tauri validates that every configured resource path exists at build time.
    // The packaged backend sidecar is produced by scripts/build_backend.ps1 into
    // packaging/dist/aegis-backend. Create the directory if it is missing so a
    // fresh checkout (or CI) can run `cargo check`/`cargo build` before the
    // sidecar has ever been built. The directory is otherwise empty and ignored.
    if let Some(manifest_dir) = env::var_os("CARGO_MANIFEST_DIR") {
        let resource_dir = Path::new(&manifest_dir)
            .join("..")
            .join("..")
            .join("packaging")
            .join("dist")
            .join("aegis-backend");
        let _ = fs::create_dir_all(&resource_dir);
    }

    tauri_build::build()
}
