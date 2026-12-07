# Packaging notes

`requirements.txt` pins the packaging-only PyInstaller toolchain; these packages are not part of the runtime application dependencies. They are installed only by `scripts/build_backend.ps1`.

PyInstaller is distributed under GPL-2.0-or-later **with the Bootloader Exception** (and Apache-2.0 for a limited set of files). Its official license terms explicitly permit using PyInstaller to bundle proprietary/commercial applications and distributing the generated executable under the application's own license, subject to the licenses of bundled runtime dependencies. This project does not modify PyInstaller itself. Preserve the dependency/license notices applicable to bundled runtime packages in any external release materials.

The generated onedir bundle includes Python runtime/native dependencies, not model weights or credentials. Model provisioning is explicit; provider egress defaults OFF. Windows code signing and a full dependency/license manifest for the final installer remain release gates.
