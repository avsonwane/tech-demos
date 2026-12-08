import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig, loadEnv } from "vite"

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, import.meta.dirname, "")
  const tutorPort = env.TUTOR_PORT || process.env.TUTOR_PORT || "8012"
  const vitePort = Number(env.VITE_PORT || process.env.VITE_PORT || "5176")
  return {
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: {
        "@": path.resolve(import.meta.dirname, "./src"),
      },
    },
    server: {
      host: "127.0.0.1",
      port: vitePort,
      strictPort: true,
      proxy: {
        "/api": {
          target: `http://127.0.0.1:${tutorPort}`,
          changeOrigin: true,
        },
      },
    },
  }
})
