/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_API_BASE?: string;
  readonly VITE_AEGIS_TOKEN?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
