// Lance tous les tests à la fois, et n'affiche que ce qui échoue.
//
//    node outils/verifier.mjs
//
// L'outil doit avoir été installé une fois : node lancer.mjs --preparer

import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const RACINE = join(dirname(fileURLToPath(import.meta.url)), "..");
const APP = join(RACINE, "app");
const PYTHON = join(RACINE, "environnement-python", ...(process.platform === "win32" ? ["Scripts", "python.exe"] : ["bin", "python"]));
const module = (...chemin) => join(APP, "node_modules", ...chemin);

function lancer(commande, args, cwd = RACINE) {
  return new Promise((resoudre) => {
    const enfant = spawn(commande, args, { cwd, env: { ...process.env, PYTHONUTF8: "1" } });
    let texte = "";
    for (const flux of [enfant.stdout, enfant.stderr]) flux.on("data", (morceau) => { texte += morceau; });
    enfant.once("error", (e) => resoudre({ code: 1, texte: e.message }));
    enfant.once("close", (code) => resoudre({ code, texte }));
  });
}

if (!existsSync(PYTHON) || !existsSync(module("vitest"))) {
  console.error("Installez d'abord l'outil : node lancer.mjs --preparer");
  process.exit(1);
}
if ((await lancer(PYTHON, ["-c", "import pytest"])).code !== 0) {
  console.log("Installation de pytest");
  const { code, texte } = await lancer(PYTHON, ["-m", "pip", "install", "--quiet", "pytest>=8"]);
  if (code !== 0) { console.error(texte); process.exit(1); }
}

const pytest = (...dossiers) => [PYTHON, ["-m", "pytest", "-q", ...dossiers]];
const ETAPES = [
  ["Moteur de calcul", ...pytest("moteur")],
  ["API, exemples et documentation", ...pytest("api", "outils")],
  ["Écrans", process.execPath, [module("vitest", "vitest.mjs"), "run"], APP],
  ["Types des écrans", process.execPath, [module("typescript", "bin", "tsc"), "--noEmit"], APP],
];

const debut = Date.now();
const codes = await Promise.all(ETAPES.map(async ([nom, commande, args, cwd]) => {
  const { code, texte } = await lancer(commande, args, cwd);
  console.log(`${code === 0 ? "Réussi" : "ÉCHEC "}  ${nom}, ${Math.round((Date.now() - debut) / 1000)} s`);
  if (code !== 0) console.log(texte.slice(-6000));
  return code;
}));
process.exitCode = codes.every((c) => c === 0) ? 0 : 1;
