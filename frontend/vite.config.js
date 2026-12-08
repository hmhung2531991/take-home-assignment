import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  test: {
    coverage: {
      include: ["src/**/*.{js,jsx}"],
      reporter: ["text"],
      thresholds: { lines: 100, statements: 100, functions: 100, branches: 100 },
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": "http://localhost:8000",
      "/admin": "http://localhost:8000",
    },
  },
});
