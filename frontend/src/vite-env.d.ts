/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** Base URL of the k:inventory API. Defaults to the same origin (the dev server proxies it). */
  readonly VITE_API_URL?: string;
}

interface ImportMeta {
  readonly env: ImportMetaEnv;
}
