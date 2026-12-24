// Les appels à l'API locale. Elle tourne sur ce poste : aucune donnée n'en sort.

const ADRESSE = "http://127.0.0.1:8765";

export type Scalaire = string | number | boolean;

export interface Condition {
  champ: string;
  valeur: string;
}

export interface Champ {
  cle: string;
  libelle: string;
  genre: "nombre" | "entier" | "booleen" | "choix";
  choix: string[];
  groupe: string;
  defaut: Scalaire | null;
  /** La source d'une valeur de marché proposée. */
  note_defaut: string | null;
  /** La case se coche d'office au-delà de ce seuil. */
  defaut_au_dela: { champ: string; seuil: number } | null;
  aide: string;
  /** Le champ ne se montre que pour cette réponse. */
  si: Condition | null;
  /** Le champ se cache pour cette réponse. */
  sauf: Condition | null;
  /** Vrai si le nombre s'écrit avec des espaces : 12 500. */
  groupement: boolean;
}

export interface Calculateur {
  cle: string;
  nom: string;
  description: string;
  exemple: string;
  famille: string;
  /** Pour calculer, il faut au moins un champ de chaque groupe. */
  requis: string[][];
  /** Les champs à montrer d'abord. Vide : les montrer tous. */
  essentiels: string[];
  champs: Champ[];
}

export interface Kpi {
  libelle: string;
  valeur: string;
  /** 1 : plus haut est favorable, -1 : plus bas, 0 : non précisé. */
  sens: number;
}

export interface Tableau {
  titre: string;
  colonnes: string[];
  lignes: string[][];
}

export interface Comparaison {
  titre: string;
  scenarios: { nom: string; distinctions: string[] }[];
  /** `meilleur` : le rang du scénario le plus favorable sur cette ligne. */
  lignes: { indicateur: string; valeurs: string[]; ecart: string; meilleur: number | null }[];
  synthese: string[];
}

export interface Graphique {
  titre: string;
  nature: string;
  abscisses: string[];
  series: { libelle: string; valeurs: (number | null)[] }[];
  unite: string;
  lecture: string;
  repere: number | null;
  repere_libelle: string;
}

/** Un résultat prêt à afficher : les montants sont déjà écrits en français. */
export interface Resultat {
  calculateur: string;
  kpis: Kpi[];
  lecture: string[];
  tableau: Tableau | null;
  tableaux: Tableau[];
  comparaison: Comparaison | null;
  graphiques: Graphique[];
  hypotheses: string[];
  avertissements: string[];
  /** Parmi les avertissements, ceux qui s'adressent au conseiller seul. */
  internes: string[];
}

export interface Refus {
  calculateur: string;
  refus: string;
}

export type Sortie = Resultat | Refus;

/** Un champ de la fiche client, avec ce que l'écran doit savoir pour le saisir. */
export interface ChampClient {
  cle: string;
  libelle: string;
  genre: "texte" | "date" | "nombre" | "entier" | "booleen" | "choix";
  groupe: string;
  /** Faux : une simple information, qu'aucun calculateur ne reprend. */
  alimente: boolean;
  aide: string;
  choix: { valeur: string; libelle: string }[];
  /** La valeur est un multiple de ce pas. */
  pas: number | null;
  /** L'expression régulière que le texte entier doit suivre. */
  motif: string | null;
}

export interface ValeurFiche {
  valeur: Scalaire | null;
  statut: "saisie" | "proposee" | "validee";
  source?: string | null;
  /** Le passage du document. L'API l'efface dès que la valeur n'est plus une proposition. */
  extrait?: string | null;
}

export interface FicheV1 {
  id: string;
  nom: string;
  prenom: string;
  champs: Record<string, ValeurFiche>;
  /** Change à chaque écriture. L'API refuse (409) une fiche plus ancienne que la sienne. */
  revision?: number;
}

export interface ListeDesClients {
  clients: FicheV1[];
  /** Les fichiers abîmés du dossier des clients. */
  illisibles: string[];
}

export interface ValeurPreremplie {
  valeur: Scalaire | null;
  detail: string | null;
  note: string | null;
  alerte: string | null;
  champs: string[];
  /** Le document cité, ou la saisie à la main. */
  origine: string;
  /** Ce que l'on suppose en reprenant la valeur. */
  hypothese: string | null;
}

/** Vide si la fiche ne pose rien dans ce calculateur. */
export interface Preremplissage {
  valeurs?: Record<string, ValeurPreremplie>;
  non_repris?: Record<string, string>;
  objets?: { libelle: string; valeurs: Record<string, ValeurPreremplie>; non_repris?: Record<string, string> }[];
  objet_libelle?: string | null;
}

export interface DocumentLu {
  lecture: {
    valeurs: Record<string, ValeurFiche>;
    ecartees: { cle: string; libelle: string; valeur: string; motif: string }[];
    refus: string | null;
    avertissements: string[];
    extraits: Record<string, string>;
  };
  fiche: FicheV1;
  conflits: { cle: string; libelle: string; actuelle: ValeurFiche; proposee: ValeurFiche }[];
}

export type Fournisseur = "mistral" | "anthropic";

export interface Reglages {
  fournisseur: Fournisseur;
  cle_posee: boolean;
  cles_posees: Record<Fournisseur, boolean>;
  /** Le nom écrit en tête des synthèses, ou rien. */
  cabinet: string;
}

/** Une demande sans réponse utile. Le message se montre tel quel. */
export class ErreurApi extends Error {
  constructor(
    message: string,
    readonly status: number | null,
  ) {
    super(message);
    this.name = "ErreurApi";
  }

  /** Vrai si l'API est arrêtée. */
  get injoignable(): boolean {
    return this.status === null;
  }
}

async function appeler<T>(chemin: string, options?: RequestInit): Promise<T> {
  let reponse: Response;
  try {
    reponse = await fetch(ADRESSE + chemin, options);
  } catch (e) {
    if (e instanceof DOMException && e.name === "AbortError") throw e;
    throw new ErreurApi("Le moteur de calcul ne répond pas.", null);
  }
  if (reponse.status === 204) return undefined as T;
  if (reponse.ok) return reponse.json();
  const corps = await reponse.json().catch(() => null);
  const detail = typeof corps?.detail === "string" ? corps.detail : "Le moteur de calcul a rencontré un problème.";
  throw new ErreurApi(detail, reponse.status);
}

function envoyer<T>(methode: "POST" | "PUT", chemin: string, corps: unknown, signal?: AbortSignal) {
  return appeler<T>(chemin, {
    method: methode,
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(corps),
    signal,
  });
}

const id = encodeURIComponent;

export const catalogue = () => appeler<Calculateur[]>("/calculateurs");

export const calculer = (cle: string, parametres: Record<string, Scalaire>, signal?: AbortSignal) =>
  envoyer<Sortie>("POST", `/calculateurs/${id(cle)}`, { parametres }, signal);

/** Ce qu'une phrase désigne : un calculateur, et les réponses qu'elle contient. */
export interface Compris {
  calculateur: string | null;
  parametres: Record<string, Scalaire>;
  lancable: boolean;
  manquants: string[];
  remarque: string | null;
  candidats: Compris[];
}

export const comprendre = (phrase: string, signal?: AbortSignal) => envoyer<Compris>("POST", "/comprendre", { phrase }, signal);

/** Un exemple publié, refait à l'instant par un calculateur. */
export interface ExempleVerifie {
  calculateur: string;
  titre: string;
  enonce: string;
  parametres: Record<string, Scalaire>;
  source: string;
  url: string;
  annee: number;
  note: string;
  chiffres: { libelle: string; publie: string; obtenu: string; accord: boolean }[];
}

export const verifications = () => appeler<ExempleVerifie[]>("/verifications");

export const champsClient = () => appeler<ChampClient[]>("/champs-client");

export const clients = () => appeler<ListeDesClients>("/clients");

export const client = (idClient: string) => appeler<FicheV1>(`/clients/${id(idClient)}`);

/** Sans `id`, crée le client. Avec, remplace toute sa fiche. */
export const enregistrerClient = (fiche: Omit<FicheV1, "id"> & { id?: string }) =>
  fiche.id
    ? envoyer<FicheV1>("PUT", `/clients/${id(fiche.id)}`, fiche)
    : envoyer<FicheV1>("POST", "/clients", { nom: fiche.nom, prenom: fiche.prenom, champs: fiche.champs });

export const supprimerClient = (idClient: string) =>
  appeler<void>(`/clients/${id(idClient)}`, { method: "DELETE" });

/** Une personne fictive du dossier `exemples/clients`. */
export interface Exemple {
  cle: string;
  nom: string;
  prenom: string;
}

export const exemples = () => appeler<Exemple[]>("/exemples");

/** Crée une fiche neuve à chaque appel. La source de chaque valeur dit qu'elle est fictive. */
export const ajouterExemple = (cle: string) => appeler<FicheV1>(`/exemples/${id(cle)}`, { method: "POST" });

export const preremplissage = (idClient: string, cle: string) =>
  appeler<Preremplissage>(`/clients/${id(idClient)}/preremplissage/${id(cle)}`);

export const toutPreremplir = (idClient: string) =>
  appeler<Record<string, Preremplissage>>(`/clients/${id(idClient)}/preremplissage`);

/** Un sujet à étudier avec le client, et le calcul qui le chiffre. */
export interface Piste {
  cle: string;
  theme: string;
  titre: string;
  chiffre: string;
  legende: string;
  constat: string;
  suppose: string[];
  questions: string[];
  /** La date à ne pas manquer. */
  echeance: string | null;
  calculateur: string;
  /** Le chiffre clé du calculateur qui porte la piste. Vide : le premier. */
  kpi: string;
  objet: number | null;
  /** Ce que la piste ajoute aux réponses de la fiche. */
  ajouts: Record<string, Scalaire>;
  parametres: Record<string, Scalaire>;
  lancable: boolean;
  enjeu: number;
}

export const pistes = (idClient: string) => appeler<Piste[]>(`/clients/${id(idClient)}/pistes`);

export interface Preparation {
  connus: number;
  attendus: number;
  a_valider: string[];
  questions: { theme: string; questions: string[] }[];
  documents: { nom: string; pourquoi: string }[];
  pistes: Piste[];
}

export const preparation = (idClient: string) => appeler<Preparation>(`/clients/${id(idClient)}/preparation`);

/** Une hypothèse de la frise, réglée par un curseur. */
export interface Levier {
  cle: string;
  libelle: string;
  valeur: number;
  minimum: number;
  maximum: number;
  pas: number;
  unite: "€" | "%" | "ans" | "année";
  /** La fiche ne la donne pas : elle est à vérifier. */
  propose: boolean;
  aide: string;
}

export type GenreDeVie = "famille" | "retraite" | "credit" | "transmission";

export interface Frise {
  leviers: Levier[];
  evenements: { date: string; titre: string; detail: string; genre: GenreDeVie; age: number | null }[];
  annees: number[];
  ages: number[];
  net: number[];
  immobilier: number[];
  epargne: number[];
  dettes: number[];
  revenus: number[];
  depenses: number[];
  lecture: string[];
  hypotheses: string[];
  alertes: string[];
}

export const frise = (idClient: string, hypotheses: Record<string, number>, signal?: AbortSignal) =>
  envoyer<Frise | { refus: string }>("POST", `/clients/${id(idClient)}/frise`, hypotheses, signal);

/** `annoncee` : l'IA nommée à l'écran. Si les réglages ont changé depuis, l'API refuse (409) sans rien envoyer. */
export function deposerDocument(idClient: string, fichier: File, annoncee: Fournisseur) {
  const corps = new FormData();
  corps.append("fournisseur", annoncee);
  corps.append("fichier", fichier);
  return appeler<DocumentLu>(`/clients/${id(idClient)}/documents`, { method: "POST", body: corps });
}

export const reglages = () => appeler<Reglages>("/reglages");

/** Sans `cle`, seul le fournisseur change. */
export const enregistrerReglages = (r: { fournisseur: Fournisseur; cle?: string }) =>
  envoyer<Reglages>("PUT", "/reglages", r);

export const nommerCabinet = (nom: string) => envoyer<Reglages>("PUT", "/reglages/cabinet", { nom });

export const supprimerCle = (fournisseur: Fournisseur) =>
  appeler<Reglages>(`/reglages/cle/${fournisseur}`, { method: "DELETE" });
