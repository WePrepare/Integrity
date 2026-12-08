import { defineConfig } from "vitest/config";

/** `@ai/core` ships TSX source from node_modules, which esbuild would otherwise compile the pre-React-17 way. */
export default defineConfig({ esbuild: { jsx: "automatic" } });
