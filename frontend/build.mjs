import { cp, mkdir, readFile, realpath, rm, writeFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";

const origen = process.env.API_BASE_URL?.trim();
if (!/^https:\/\/[a-z0-9.-]+(?::[1-9]\d{0,4})?\/?$/i.test(origen ?? "")) {
    throw new Error("Define API_BASE_URL con el origen público HTTPS de Render, sin rutas ni credenciales.");
}
const backend = new URL(origen);
if (!backend.hostname.includes(".") || /^(?:localhost|127\..*|0\.0\.0\.0)$/.test(backend.hostname)) {
    throw new Error("API_BASE_URL debe apuntar al backend público.");
}

const fuente = new URL("./", import.meta.url);
const salida = new URL("dist/", fuente);
const rutaSalida = fileURLToPath(new URL("dist", fuente));
await mkdir(salida, { recursive: true });
if (await realpath(rutaSalida) !== rutaSalida) {
    throw new Error("dist debe estar dentro de frontend, sin enlaces simbólicos.");
}
await rm(salida, { recursive: true });
await mkdir(new URL("js/", salida), { recursive: true });

const pagina = await readFile(new URL("index.html", fuente), "utf8");
await writeFile(new URL("index.html", salida), pagina.replace(
    '<meta name="api-base-url" content="">',
    `<meta name="api-base-url" content="${backend.origin}">`
));
await Promise.all(["assets", "css", "js/deteccion.js", "js/main.js"].map(ruta =>
    cp(new URL(ruta, fuente), new URL(ruta, salida), { recursive: true })
));
