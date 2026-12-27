import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

export default defineConfig({
  resolve: { alias: { "@": fileURLToPath(new URL(".", import.meta.url)) } },
  esbuild: { jsx: "automatic" },
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.{ts,tsx}"],
    setupFiles: ["tests/setup.ts"],
    // A remote address, so tests cover the wait for a sleeping backend. No test sends real requests.
    env: { NEXT_PUBLIC_API_BASE_URL: "https://api.example.test" },
    restoreMocks: true,
    unstubGlobals: true,
    unstubEnvs: true
  }
});
