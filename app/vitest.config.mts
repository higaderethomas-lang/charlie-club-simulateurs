import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

// Les tests d'écran (.tsx) ont besoin d'un navigateur simulé, les autres non.
export default defineConfig({
  oxc: { jsx: { runtime: "automatic" } },
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  test: {
    projects: [
      { extends: true, test: { name: "calculs", environment: "node", include: ["src/**/*.test.ts"] } },
      { extends: true, test: { name: "ecrans", environment: "jsdom", include: ["src/**/*.test.tsx"] } },
    ],
  },
});
