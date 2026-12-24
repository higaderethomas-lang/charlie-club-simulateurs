// Le lanceur, appelé par « Lancer Calculateurs.command » (Mac) et « Lancer Calculateurs.bat »
// (Windows). Node suffit pour le lire : il ne dépend d'aucun paquet.
//
// 1. Vérifie Node et Python, et dit quoi installer s'il en manque un.
// 2. Installe les composants la première fois, et quand leur liste a changé.
// 3. Prépare l'application quand son code a changé : elle démarre ensuite en quelques secondes.
// 4. Démarre l'API (port 8765) et l'application (port 3765), attend qu'elles répondent, puis ouvre
//    le navigateur. Fermer la fenêtre arrête les deux.
//
//    node lancer.mjs                      tout le parcours
//    node lancer.mjs --sans-navigateur    sans ouvrir le navigateur
//    node lancer.mjs --preparer           les étapes 1 à 3 seulement

import { spawn, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import {
  accessSync, constants, existsSync, mkdirSync, openSync, readFileSync, readdirSync, statSync, writeFileSync, writeSync,
} from "node:fs";
import http from "node:http";
import { homedir } from "node:os";
import { delimiter, dirname, join } from "node:path";
import { createInterface } from "node:readline";
import { fileURLToPath } from "node:url";
import { ligneSansDonnees } from "./outils/journal_sans_donnees.mjs";

const RACINE = dirname(fileURLToPath(import.meta.url));
const APP = join(RACINE, "app");
const WINDOWS = process.platform === "win32";
const MAC = process.platform === "darwin";
const PREPARER = process.argv.includes("--preparer");
const SANS_NAVIGATEUR = PREPARER || process.argv.includes("--sans-navigateur");

const PORT_API = 8765;
const PORT_APP = 3765;
const ADRESSE = `http://127.0.0.1:${PORT_APP}`;

// Sans point au début du nom : sur le Bureau d'un Mac, Python ignore certains fichiers des dossiers cachés.
const ENVIRONNEMENT = join(RACINE, "environnement-python");
const PYTHON = join(ENVIRONNEMENT, ...(WINDOWS ? ["Scripts", "python.exe"] : ["bin", "python"]));
/** Relatif au dossier de l'outil, où pip est lancé. */
const COMPOSANTS_PYTHON = "requirements.txt";
const NEXT = join(APP, "node_modules", "next", "dist", "bin", "next");
const TEMOIN_PYTHON = join(ENVIRONNEMENT, "installe.txt");
const TEMOIN_APP = join(APP, "node_modules", ".calculateurs-installe");
const TEMOIN_CONSTRUCTION = join(APP, ".next", "calculateurs-construit.txt");
const JOURNAL = join(RACINE, "journaux", "dernier-demarrage.txt");
/** Ce qui entre dans l'application préparée. */
const SOURCES = [
  "src", "public", "package.json", "package-lock.json", "next.config.ts", "tsconfig.json", "postcss.config.mjs",
];

const PYTHON_MINIMUM = 12; // 3.12
const PYTHON_CONSEILLE = "3.14";

const dire = (message) => console.log(`\n${message}`);
const attendre = (ms) => new Promise((r) => setTimeout(r, ms));
const secondes = (debut) => Math.round((Date.now() - debut) / 1000);

/** Un arrêt prévu, avec une phrase à montrer. */
class Arret extends Error {}

// --- Le journal

let journal = null;

function ouvrirJournal() {
  mkdirSync(dirname(JOURNAL), { recursive: true });
  journal = openSync(JOURNAL, "w", 0o600);
  noter(`Démarrage du ${new Date().toLocaleString("fr-FR")}, Node ${process.versions.node}, ${process.platform} ${process.arch}`);
}

/** Écrit une ligne. Les chemins y sont raccourcis : ils portent souvent le nom de l'utilisateur. */
function noter(ligne) {
  if (journal !== null) writeSync(journal, `${ligne.replaceAll(RACINE, ".").replaceAll(homedir(), "~")}\n`);
}

/** Les dernières lignes du journal, pour comprendre un échec sans l'ouvrir. */
function finDuJournal(nombre = 12) {
  const lignes = readFileSync(JOURNAL, "utf8").split("\n").filter((l) => l.trim());
  return lignes.slice(-nombre).map((l) => `    ${l.slice(0, 200)}`).join("\n");
}

const echec = (message) => new Arret(`${message}\n\nLes derniers messages :\n${finDuJournal()}\n\nLe journal complet est ici :\n${JOURNAL}`);

// --- Les programmes lancés d'ici. Aucun autre n'est jamais arrêté.

const enfants = new Set();
let arretEnCours = false;
let pret = false;

function environnement() {
  const env = { ...process.env };
  // Des réglages d'un autre projet changeraient l'installation.
  for (const nom of ["NODE_ENV", "PYTHONHOME", "PYTHONSTARTUP", "MOTEUR_SOCIAL_URL"]) delete env[nom];
  return {
    ...env,
    NEXT_TELEMETRY_DISABLED: "1",
    PYTHONPATH: [join(RACINE, "moteur"), join(RACINE, "api")].join(delimiter),
    PYTHONUTF8: "1",
    PYTHONUNBUFFERED: "1",
  };
}

/** Lance un programme. `garder` choisit ce que le journal retient de chaque ligne. */
function lancer(commande, args, { cwd = RACINE, shell = false, garder = (l) => l } = {}) {
  const enfant = spawn(commande, args, { cwd, shell, env: environnement(), stdio: ["ignore", "pipe", "pipe"] });
  enfants.add(enfant);
  for (const flux of [enfant.stdout, enfant.stderr]) {
    createInterface({ input: flux }).on("line", (ligne) => {
      const gardee = garder(ligne);
      if (gardee !== null) noter(gardee);
    });
  }
  enfant.fin = new Promise((resoudre) => {
    enfant.once("error", (e) => { noter(`${commande} : ${e.message}`); enfants.delete(enfant); resoudre(-1); });
    enfant.once("close", (code) => { enfants.delete(enfant); resoudre(code ?? -1); });
  });
  return enfant;
}

/** Attend la fin d'une étape, en donnant un signe de vie toutes les quinze secondes. */
async function etape(message, commande, args, options) {
  dire(message);
  noter(`\n--- ${message}`);
  const debut = Date.now();
  const rappel = setInterval(() => console.log(`  toujours en cours (${secondes(debut)} s)`), 15_000);
  const code = await lancer(commande, args, options).fin;
  clearInterval(rappel);
  if (code === 0) console.log(`  terminé en ${secondes(debut)} s`);
  return code === 0;
}

function tuer(enfant, signal) {
  if (enfant.pid === undefined || enfant.exitCode !== null || enfant.signalCode !== null) return;
  // Sous Windows, arrêter un programme laisse vivre ceux qu'il a lancés : /T les prend aussi.
  if (WINDOWS) spawnSync("taskkill", ["/pid", String(enfant.pid), "/T", "/F"], { stdio: "ignore" });
  else enfant.kill(signal);
}

async function arreter(code) {
  if (arretEnCours) return;
  arretEnCours = true;
  const restants = [...enfants];
  for (const enfant of restants) tuer(enfant, "SIGTERM");
  await Promise.race([Promise.all(restants.map((e) => e.fin)), attendre(5000)]);
  for (const enfant of enfants) tuer(enfant, "SIGKILL");
  process.exit(code);
}

// --- Qui occupe les ports

/** La réponse d'une adresse du poste : son texte, "" si elle ne répond pas du HTTP, null si rien n'écoute. */
function lireAdresse(port, chemin) {
  return new Promise((resoudre) => {
    // Un agent neuf : aucun proxy réglé sur le poste ne s'applique.
    const demande = http.get({ host: "127.0.0.1", port, path: chemin, agent: new http.Agent(), timeout: 10_000 }, (reponse) => {
      let texte = "";
      reponse.setEncoding("utf8");
      reponse.on("data", (morceau) => {
        texte += morceau;
        if (texte.length > 2_000_000) demande.destroy();
      });
      reponse.on("close", () => resoudre(texte));
    });
    demande.on("timeout", () => demande.destroy());
    demande.on("error", (e) => resoudre(e.code === "ECONNREFUSED" ? null : ""));
  });
}

const PREPARATION = "calculateurs-du-club : préparation en cours";

/** "libre", "outil" (déjà lancé), "preparation" (une autre fenêtre installe) ou "autre". */
async function occupant(port) {
  const texte = await lireAdresse(port, port === PORT_API ? "/openapi.json" : "/");
  if (texte === null) return "libre";
  if (texte === PREPARATION) return "preparation";
  return texte.includes(port === PORT_API ? '"title":"Calculateurs du club"' : "<title>Calculateurs du Club</title>")
    ? "outil" : "autre";
}

/** Tient le port de l'application pendant l'installation : un second double-clic n'en lance pas une autre. */
function reserver() {
  const gardien = http.createServer((_, reponse) => reponse.end(PREPARATION));
  return new Promise((resoudre, rejeter) => {
    gardien.once("error", (e) => rejeter(new Arret(`Le port ${PORT_APP} n'est pas utilisable sur cet ordinateur (${e.code}). Redémarrez-le, puis réessayez.`)));
    gardien.listen(PORT_APP, "127.0.0.1", () => resoudre(() => new Promise((r) => {
      gardien.close(r);
      gardien.closeAllConnections();
    })));
  });
}

/** true si l'outil tourne déjà. Refuse de continuer si un port est pris. */
async function dejaLance() {
  const [api, app] = await Promise.all([occupant(PORT_API), occupant(PORT_APP)]);
  if (api === "outil" && app === "outil") return true;
  if (app === "preparation") throw new Arret("L'outil est déjà en cours d'installation dans une autre fenêtre. Attendez qu'elle ait fini.");
  for (const [port, qui] of [[PORT_API, api], [PORT_APP, app]]) {
    if (qui === "autre") {
      throw new Arret(`Un autre logiciel utilise le port ${port}, dont l'outil a besoin. Fermez ce logiciel, ou redémarrez l'ordinateur, puis relancez.`);
    }
  }
  if (api === "outil" || app === "outil") {
    throw new Arret("Une partie de l'outil tourne encore, ou il démarre dans une autre fenêtre. Attendez quelques secondes et relancez. Si le message revient, fermez l'autre fenêtre ou redémarrez l'ordinateur.");
  }
  return false;
}

// --- L'installation

function empreinte(...morceaux) {
  const h = createHash("sha256");
  for (const m of morceaux) h.update(m).update("\0");
  return h.digest("hex");
}

const aJour = (temoin, attendu) => existsSync(temoin) && readFileSync(temoin, "utf8").trim() === attendu;

/** Un Python assez récent mais en 32 bits a été vu : les composants n'existent pas pour lui. */
let python32Bits = false;

function versionDePython(commande, args = []) {
  const code = "import sys, venv, ensurepip; print(sys.version_info[0], sys.version_info[1], sys.maxsize > 2**32)";
  const r = spawnSync(commande, [...args, "-c", code], { encoding: "utf8", timeout: 20_000, env: environnement() });
  const lu = /^3 (\d+) (True|False)\s*$/.exec(r.stdout ?? "");
  if (lu?.[2] === "False" && Number(lu[1]) >= PYTHON_MINIMUM) python32Bits = true;
  return lu?.[2] === "True" ? Number(lu[1]) : 0;
}

/** Les Python du poste, du plus éprouvé avec cet outil au moins connu. */
function* pythonsPossibles() {
  const numeros = [12, 13, 14, 15, 16, 17];
  if (WINDOWS) {
    for (const n of numeros) yield ["py", [`-3.${n}`]];
    yield ["py", ["-3"]];
    yield ["python", []];
    yield ["python3", []];
    return;
  }
  const dossiers = [...(process.env.PATH ?? "").split(delimiter), "/opt/homebrew/bin", "/usr/local/bin"];
  for (const n of numeros) {
    for (const d of dossiers) yield [join(d, `python3.${n}`), []];
    if (MAC) yield [`/Library/Frameworks/Python.framework/Versions/3.${n}/bin/python3`, []];
  }
  for (const d of dossiers) {
    // Celui d'Apple est trop ancien, et l'appeler peut ouvrir une fenêtre d'installation.
    if (!(MAC && d === "/usr/bin")) yield [join(d, "python3"), []];
  }
}

function executable(chemin) {
  try {
    accessSync(chemin, constants.X_OK);
    return true;
  } catch {
    return false;
  }
}

function trouverPython() {
  for (const [commande, args] of pythonsPossibles()) {
    if (!WINDOWS && !executable(commande)) continue;
    if (versionDePython(commande, args) >= PYTHON_MINIMUM) return [commande, args];
  }
  const page = WINDOWS ? "https://www.python.org/downloads/windows/" : "https://www.python.org/downloads/macos/";
  if (!SANS_NAVIGATEUR) ouvrir(page);
  throw new Arret(
    (python32Bits
      ? "Le Python de cet ordinateur est en version 32 bits. L'outil demande la version 64 bits.\n"
      : `Il manque Python, version 3.${PYTHON_MINIMUM} ou plus récente.\n`) +
    `Téléchargez Python ${PYTHON_CONSEILLE} sur ${page} et installez-le.\n` +
    (WINDOWS ? "Dans la première fenêtre de l'installeur, cochez « Add python.exe to PATH ».\n" : "") +
    "Relancez ensuite ce fichier.",
  );
}

async function installerPython() {
  const attendu = empreinte(readFileSync(join(RACINE, COMPOSANTS_PYTHON)));
  if (aJour(TEMOIN_PYTHON, attendu) && versionDePython(PYTHON) >= PYTHON_MINIMUM) return;
  const [commande, args] = trouverPython();
  // --clear ne vide que ce dossier, que le lanceur est seul à remplir.
  if (!await etape("Préparation de Python…", commande, [...args, "-m", "venv", "--clear", ENVIRONNEMENT])) {
    throw echec("L'environnement Python n'a pas pu être créé.");
  }
  const pip = ["-m", "pip", "install", "--no-input", "--disable-pip-version-check", "--only-binary=:all:", "-r", COMPOSANTS_PYTHON];
  if (!await etape("Installation des composants de calcul (environ une minute)…", PYTHON, pip)) {
    throw echec(`L'installation des composants Python a échoué. Vérifiez la connexion internet, puis relancez. Si l'échec se répète, installez Python ${PYTHON_CONSEILLE}.`);
  }
  writeFileSync(TEMOIN_PYTHON, attendu);
}

async function installerApplication() {
  const attendu = empreinte(readFileSync(join(APP, "package-lock.json")), process.platform, process.arch);
  if (aJour(TEMOIN_APP, attendu)) return;
  // Sous Windows, npm est un fichier .cmd : Node refuse de le lancer sans passer par l'invite de
  // commandes. La ligne est fixe, sans rien du poste ; le dossier passe par `cwd`.
  const options = "ci --include=dev --no-audit --no-fund";
  const [commande, args, shell] = WINDOWS ? [`npm.cmd ${options}`, [], true] : ["npm", options.split(" "), false];
  if (!await etape("Installation des composants de l'écran (une à trois minutes)…", commande, args, { cwd: APP, shell })) {
    throw echec("L'installation des composants de l'écran a échoué. Vérifiez la connexion internet, puis relancez.");
  }
  writeFileSync(TEMOIN_APP, attendu);
}

/** Le code de l'application : le contenu de ses fichiers, et sa place sur le disque. */
function empreinteDuCode() {
  const h = createHash("sha256").update(APP);
  const parcourir = (relatif) => {
    const chemin = join(APP, relatif);
    if (!existsSync(chemin)) return;
    if (statSync(chemin).isDirectory()) {
      for (const nom of readdirSync(chemin).sort()) if (nom !== ".DS_Store") parcourir(join(relatif, nom));
    } else {
      h.update(`\0${relatif}\0`).update(readFileSync(chemin));
    }
  };
  SOURCES.forEach(parcourir);
  return h.digest("hex");
}

async function construire() {
  const attendu = empreinteDuCode();
  if (existsSync(join(APP, ".next", "BUILD_ID")) && aJour(TEMOIN_CONSTRUCTION, attendu)) return;
  if (!await etape("Préparation de l'écran (environ une minute, seulement quand le code a changé)…", process.execPath, [NEXT, "build"], { cwd: APP })) {
    throw echec("La préparation de l'écran a échoué. Si vous avez modifié le code, l'erreur est sans doute dans votre dernier changement.");
  }
  writeFileSync(TEMOIN_CONSTRUCTION, attendu);
}

// --- Le démarrage

function ouvrir(adresse) {
  const [commande, args] = WINDOWS ? ["cmd", ["/c", "start", "", adresse]] : [MAC ? "open" : "xdg-open", [adresse]];
  const enfant = spawn(commande, args, { stdio: "ignore", detached: true, windowsHide: true });
  enfant.on("error", () => dire(`Ouvrez ${adresse} dans votre navigateur.`));
  enfant.unref();
}

/** Démarre un serveur et surveille sa vie. Une fois prêt, le journal n'en garde que des lignes sûres. */
function demarrer(nom, commande, args, options) {
  const serveur = { nom, pret: false };
  const enfant = lancer(commande, args, {
    ...options, garder: (ligne) => (serveur.pret || nom === "l'API" ? ligneSansDonnees(ligne) : ligne),
  });
  enfant.fin.then((code) => {
    if (arretEnCours) return;
    noter(`${nom} s'est arrêtée, code ${code}`);
    afficherErreur(echec(`Une partie de l'outil s'est arrêtée : ${nom}.`));
    arreter(1);
  });
  return serveur;
}

async function attendreQueToutReponde(serveurs) {
  const limite = Date.now() + 120_000;
  for (const [port, serveur] of serveurs) {
    while (await occupant(port) !== "outil") {
      if (arretEnCours) return false;
      if (Date.now() > limite) throw echec(`L'outil ne répond pas après deux minutes : ${serveur.nom}.`);
      await attendre(200);
    }
    serveur.pret = true;
  }
  return true;
}

function afficherErreur(e) {
  console.error(`\n${e instanceof Arret ? e.message : `Erreur imprévue du lanceur : ${e?.stack ?? e}`}\n`);
}

async function main() {
  const debut = Date.now();
  const [majeure, mineure] = process.versions.node.split(".").map(Number);
  if (majeure < 20 || (majeure === 20 && mineure < 9)) {
    throw new Arret(`Node.js ${process.versions.node} est trop ancien : il faut la version 20.9 ou plus récente. Installez la version LTS depuis https://nodejs.org/fr/download, puis relancez.`);
  }
  if (await dejaLance()) {
    if (PREPARER) throw new Arret("L'outil est en marche. Fermez sa fenêtre avant de le préparer de nouveau.");
    dire(`L'outil tourne déjà : ${ADRESSE}`);
    if (!SANS_NAVIGATEUR) ouvrir(ADRESSE);
    return;
  }
  const liberer = await reserver();
  ouvrirJournal();
  await installerPython();
  await installerApplication();
  await construire();
  await liberer();
  if (PREPARER) {
    dire("Les calculateurs sont installés et prêts à démarrer.");
    return;
  }

  dire("Démarrage des calculateurs…");
  noter("\n--- Démarrage");
  const api = demarrer("l'API", PYTHON, [
    "-m", "uvicorn", "club_api.main:app", "--host", "127.0.0.1", "--port", String(PORT_API),
    // Les adresses appelées portent l'identifiant des clients : elles ne s'écrivent nulle part.
    "--no-access-log", "--timeout-graceful-shutdown", "3",
  ]);
  const app = demarrer("l'application", process.execPath, [NEXT, "start", "-H", "127.0.0.1", "-p", String(PORT_APP)], { cwd: APP });
  if (!await attendreQueToutReponde([[PORT_API, api], [PORT_APP, app]])) return;
  pret = true;
  noter(`Prêt en ${secondes(debut)} s`);
  dire(`Les calculateurs sont prêts : ${ADRESSE}`);
  console.log("Gardez cette fenêtre ouverte : la fermer arrête l'outil. Ctrl+C l'arrête aussi.");
  if (!SANS_NAVIGATEUR) ouvrir(ADRESSE);
}

// Ctrl+C, fermeture de la fenêtre, arrêt de l'ordinateur.
for (const signal of ["SIGINT", "SIGTERM", "SIGHUP"]) process.on(signal, () => arreter(pret ? 0 : 130));
// Écrire dans une fenêtre déjà fermée ne doit pas empêcher l'arrêt des deux serveurs.
for (const flux of [process.stdout, process.stderr]) flux.on("error", () => {});
process.on("exit", () => { for (const enfant of enfants) tuer(enfant, "SIGKILL"); });

main().catch((e) => {
  if (arretEnCours) return;
  afficherErreur(e);
  arreter(1);
});
