import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const frontend = resolve(import.meta.dirname, "../frontend");
const { build, preview } = await import(pathToFileURL(resolve(frontend, "node_modules/vite/dist/node/index.js")));
const { default: config } = await import(pathToFileURL(resolve(frontend, "vite.config.js")));
await build({ ...config, configFile: false, root: frontend, build: { emptyOutDir: false } });
const server = await preview({
  ...config,
  configFile: false,
  root: frontend,
  preview: {
    host: "127.0.0.1",
    port: Number(process.env.FRONTEND_PORT || 5173),
    strictPort: true,
    proxy: { "/api": process.env.API_PROXY_TARGET || "http://127.0.0.1:8001" },
  },
});
server.printUrls();
