/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Relative prefix of the API (same origin), e.g. "/api". */
  readonly VITE_API_BASE_PATH?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
