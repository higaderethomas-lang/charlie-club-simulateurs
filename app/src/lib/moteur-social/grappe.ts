// Un partage du dirigeant demande une centaine d'évaluations, à vingt millisecondes chacune. Deux
// moyens de ne pas faire attendre, sans toucher aux règles : ne jamais refaire la même évaluation, et
// répartir les nouvelles sur plusieurs cœurs.
import { availableParallelism } from "node:os";
import { Worker } from "node:worker_threads";
import { type Demande, type Reponse, evaluer, verifierTout } from "./moteur";

/** En dessous, répartir coûte plus que calculer. */
const PART_MINIMALE = 8;
const OUVRIERS_MAX = 4;
/** Chacun occupe une centaine de Mo : sans calcul pendant une minute, ils sont libérés. */
const REPOS_MS = 60_000;
/** Une grille complète compte une centaine de réponses : de quoi en garder une quarantaine. */
const MEMOIRE_MAX = 4000;

const memoire = new Map<string, Reponse>();

const cleDe = (d: Demande) => JSON.stringify([d.modele, Object.entries(d.situation ?? {}).sort(), d.sorties, Object.entries(d.unites ?? {}).sort()]);

function retenir(cle: string, reponse: Reponse) {
  memoire.delete(cle);
  memoire.set(cle, reponse);
  if (memoire.size > MEMOIRE_MAX) memoire.delete(memoire.keys().next().value!);
}

interface Ouvrier {
  fil: Worker;
  attentes: Map<number, (reponses: Reponse[] | null) => void>;
}

let ouvriers: Ouvrier[] = [];
let numero = 0;
let repos: NodeJS.Timeout | undefined;

/** Repousse la libération des ouvriers. Un calcul en cours les garde. */
function reporterLeRepos() {
  clearTimeout(repos);
  repos = setTimeout(() => {
    if (ouvriers.some((o) => o.attentes.size > 0)) return reporterLeRepos();
    for (const { fil } of ouvriers) void fil.terminate();
    ouvriers = [];
  }, REPOS_MS);
  repos.unref();
}

function embaucher(): Ouvrier {
  const fil = new Worker(new URL("./ouvrier.ts", import.meta.url));
  const ouvrier: Ouvrier = { fil, attentes: new Map() };
  // Il ne retient pas l'arrêt de l'outil.
  fil.unref();
  fil.on("message", (m: { numero: number; reponses: Reponse[] | null }) => {
    ouvrier.attentes.get(m.numero)?.(m.reponses);
    ouvrier.attentes.delete(m.numero);
  });
  const quitter = () => {
    ouvriers = ouvriers.filter((o) => o !== ouvrier);
    for (const rendre of ouvrier.attentes.values()) rendre(null);
    ouvrier.attentes.clear();
  };
  fil.on("error", quitter);
  fil.on("exit", quitter);
  return ouvrier;
}

/** La part d'un ouvrier. S'il est tombé, le calcul se fait ici : plus lent, mais juste. */
async function confier(ouvrier: Ouvrier, demandes: Demande[]): Promise<Reponse[]> {
  const n = ++numero;
  const reponses = await new Promise<Reponse[] | null>((rendre) => {
    ouvrier.attentes.set(n, rendre);
    ouvrier.fil.postMessage({ numero: n, demandes });
  });
  return reponses ?? evaluer(demandes);
}

async function repartir(demandes: Demande[]): Promise<Reponse[]> {
  const parts = Math.min(OUVRIERS_MAX, availableParallelism() - 1, Math.floor(demandes.length / PART_MINIMALE));
  if (parts < 2) return evaluer(demandes);
  try {
    while (ouvriers.length < parts) ouvriers.push(embaucher());
  } catch {
    return evaluer(demandes);
  }
  reporterLeRepos();
  // Une demande sur `parts` à chacun : les plus longues se suivent, elles ne tombent pas toutes au même.
  const lots = Array.from({ length: parts }, (_, i) => demandes.filter((_, j) => j % parts === i));
  const equipe = ouvriers.slice(0, parts);
  const rendus = await Promise.all(equipe.map((o, i) => confier(o, lots[i])));
  return demandes.map((_, j) => rendus[j % parts][Math.floor(j / parts)]);
}

/** Les réponses, dans l'ordre des demandes. Lève `DemandeRefusee` comme `evaluer`. */
export async function evaluerEnParallele(demandes: Demande[]): Promise<Reponse[]> {
  verifierTout(demandes);
  const cles = demandes.map(cleDe);
  const nouvelles = new Map(cles.flatMap((cle, i) => (memoire.has(cle) ? [] : [[cle, demandes[i]] as const])));
  const trouvees = new Map(cles.flatMap((cle) => { const r = memoire.get(cle); return r ? [[cle, r] as const] : []; }));
  if (nouvelles.size > 0) {
    const reponses = await repartir([...nouvelles.values()]);
    [...nouvelles.keys()].forEach((cle, i) => trouvees.set(cle, reponses[i]));
  }
  trouvees.forEach((reponse, cle) => retenir(cle, reponse));
  return cles.map((cle) => trouvees.get(cle)!);
}
