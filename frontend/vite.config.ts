import { fileURLToPath, URL } from "node:url";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

/**
 * The browser always calls the API through the RELATIVE prefix VITE_API_BASE_PATH (default
 * "/api"): no API host is compiled into the bundle. In development, the Vite server proxies
 * that prefix to the FastAPI process given by API_PROXY_TARGET and strips it. In the cloud the
 * same job is done by nginx / the ingress (docs/DEVOPS_HANDOFF.md §1).
 */
export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const basePath = env.VITE_API_BASE_PATH || "/api";
  // Development-only setting (never shipped to the browser): where `npm run dev` forwards /api.
  const proxyTarget = env.API_PROXY_TARGET || "http://127.0.0.1:8000";
  const proxy = {
    [basePath]: {
      target: proxyTarget,
      changeOrigin: true,
      rewrite: (path: string) => path.slice(basePath.length) || "/",
    },
  };

  return {
    plugins: [react(), tailwindcss()],
    resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
    server: { port: 5173, strictPort: true, proxy },
    preview: { port: 4173, strictPort: true, proxy },
    build: { sourcemap: true },
  };
});
