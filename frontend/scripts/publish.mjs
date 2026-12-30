// Copies the exported site to app/web, where FastAPI serves it from.
import { cpSync, rmSync } from "node:fs";
import { fileURLToPath } from "node:url";

const out = fileURLToPath(new URL("../out", import.meta.url));
const web = fileURLToPath(new URL("../../app/web", import.meta.url));
rmSync(web, { recursive: true, force: true });
cpSync(out, web, { recursive: true });
console.log("Published to app/web");
