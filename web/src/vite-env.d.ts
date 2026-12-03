/// <reference types="vite/client" />

interface ImportMetaEnv {
  /** The site listing the hosted demos; the header links to it only when this is set. */
  readonly VITE_HOME_URL?: string;
}
