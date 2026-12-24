// Les cotisations d'un dirigeant, par les règles publiques de l'URSSAF (paquets npm sous licence MIT).
// Ce module évalue des règles sur une situation et rend des nombres ; impôts, arbitrage et
// présentation sont l'affaire du moteur Python. Rien ne sort du poste.
// L'entrée est fermée : règles existantes et valeurs de forme connue, jamais une expression libre.
import Engine from "publicodes";
import reglesAssimileSalarie from "modele-as";
import reglesIndependant from "modele-ti";

type Modele = "assimile_salarie" | "independant";

export type Demande = {
  modele: Modele;
  /** Ce qui est connu : `{ "règle": "valeur" }`, dans la syntaxe des règles. */
  situation: Record<string, string>;
  /** Les règles à évaluer, en euros par an sauf unité donnée dans `unites`. */
  sorties: string[];
  /** L'unité des sorties qui ne sont pas un montant annuel : trimestres, points, indemnités. */
  unites?: Record<string, string>;
};

export type Reponse = {
  valeurs: Record<string, number | null>;
  /** Les règles prises à leur valeur par défaut : les hypothèses du calcul. */
  manquantes: string[];
};

/** Le nombre de demandes d'un appel, et le poids de son corps en octets. */
export const DEMANDES_MAX = 400;
export const CORPS_MAX = 1024 * 1024;

const REGLES: Record<Modele, Record<string, unknown>> = {
  assimile_salarie: reglesAssimileSalarie as Record<string, unknown>,
  independant: reglesIndependant as Record<string, unknown>,
};

// Un montant annuel, un choix entre apostrophes, oui ou non, une date.
const VALEUR_ADMISE =
  /^(?:\d{1,12}(?:\.\d{1,2})? €\/an|'[\p{L}\p{N} .'’-]{1,80}'|oui|non|\d{2}\/\d{2}\/\d{4})$/u;

const UNITES_ADMISES = new Set([
  "€/an",
  "€/mois",
  "€/jour",
  "€",
  "trimestre validé/an",
  "point/an",
  "point",
]);

const moteurs = new Map<Modele, Engine>();
const connues = new Map<Modele, Set<string>>();
const SILENCE = { log() {}, warn() {}, error() {} };

function moteur(modele: Modele): Engine {
  let e = moteurs.get(modele);
  if (!e) {
    e = new Engine(REGLES[modele] as ConstructorParameters<typeof Engine>[0], { logger: SILENCE });
    moteurs.set(modele, e);
  }
  return e;
}

/** Les règles du modèle une fois analysé : certaines n'existent pas dans la liste à plat du paquet. */
function reglesConnues(modele: Modele): Set<string> {
  let noms = connues.get(modele);
  if (!noms) {
    noms = new Set(Object.keys(moteur(modele).getParsedRules()));
    connues.set(modele, noms);
  }
  return noms;
}

export class DemandeRefusee extends Error {}

function verifier(demande: Demande): void {
  if (typeof demande !== "object" || demande === null) throw new DemandeRefusee("Demande illisible.");
  // hasOwnProperty et non `in`, qui accepterait « toString ».
  if (typeof demande.modele !== "string" || !Object.prototype.hasOwnProperty.call(REGLES, demande.modele)) {
    throw new DemandeRefusee("Modèle inconnu.");
  }
  const regles = reglesConnues(demande.modele);
  if (!Array.isArray(demande.sorties) || demande.sorties.length === 0 || demande.sorties.length > 60) {
    throw new DemandeRefusee("Sorties attendues : de une à soixante règles.");
  }
  for (const nom of demande.sorties) {
    if (typeof nom !== "string" || !regles.has(nom)) throw new DemandeRefusee(`Règle inconnue : ${String(nom)}.`);
  }
  const unites = demande.unites ?? {};
  if (typeof unites !== "object" || Array.isArray(unites)) throw new DemandeRefusee("Unités illisibles.");
  for (const [nom, unite] of Object.entries(unites)) {
    if (!demande.sorties.includes(nom)) throw new DemandeRefusee(`Unité d'une sortie non demandée : ${nom}.`);
    if (typeof unite !== "string" || !UNITES_ADMISES.has(unite)) throw new DemandeRefusee(`Unité refusée pour « ${nom} ».`);
  }
  const situation = demande.situation ?? {};
  if (typeof situation !== "object" || Array.isArray(situation)) throw new DemandeRefusee("Situation illisible.");
  for (const [nom, valeur] of Object.entries(situation)) {
    if (!regles.has(nom)) throw new DemandeRefusee(`Règle inconnue : ${nom}.`);
    if (typeof valeur !== "string" || !VALEUR_ADMISE.test(valeur)) {
      throw new DemandeRefusee(`Valeur refusée pour « ${nom} ».`);
    }
  }
}

function evaluerUne(demande: Demande): Reponse {
  // Une copie par demande : la situation ne doit pas rester sur le moteur partagé.
  const e = moteur(demande.modele).shallowCopy();
  e.setSituation(demande.situation);
  const valeurs: Record<string, number | null> = {};
  const manquantes = new Set<string>();
  for (const nom of demande.sorties) {
    const r = e.evaluate({ valeur: nom, unité: demande.unites?.[nom] ?? "€/an" });
    valeurs[nom] = typeof r.nodeValue === "number" && Number.isFinite(r.nodeValue) ? r.nodeValue : null;
    for (const m of Object.keys(r.missingVariables ?? {})) manquantes.add(m);
  }
  return { valeurs, manquantes: [...manquantes].sort() };
}

/** Lève `DemandeRefusee` si une demande ne convient pas. */
export function verifierTout(demandes: Demande[]): void {
  if (!Array.isArray(demandes) || demandes.length === 0) throw new DemandeRefusee("Aucune demande.");
  if (demandes.length > DEMANDES_MAX) {
    throw new DemandeRefusee(`Un appel porte au plus ${DEMANDES_MAX} demandes.`);
  }
  demandes.forEach(verifier);
}

export function evaluer(demandes: Demande[]): Reponse[] {
  verifierTout(demandes);
  return demandes.map(evaluerUne);
}

/** Les versions des règles, rendues avec chaque réponse. */
export const VERSIONS = { publicodes: "1.10.3", "modele-as": "0.1.0", "modele-ti": "0.1.0" } as const;
