import type { Calculateur, Champ, ChampClient, DocumentLu } from "@/lib/api";

// De petits calculateurs pour les tests : on ne précise que ce que le test regarde.

export function champ(c: Partial<Champ> & { cle: string }): Champ {
  return {
    libelle: c.cle,
    genre: "nombre",
    choix: [],
    groupe: "",
    defaut: null,
    note_defaut: null,
    defaut_au_dela: null,
    aide: "",
    si: null,
    sauf: null,
    groupement: true,
    ...c,
  };
}

export function calculateur(c: Partial<Calculateur>): Calculateur {
  return {
    cle: "essai",
    nom: "Essai",
    description: "",
    exemple: "",
    famille: "Impôts",
    requis: [],
    essentiels: [],
    champs: [],
    ...c,
  };
}

export function champClient(c: Partial<ChampClient> & { cle: string }): ChampClient {
  return {
    libelle: c.cle, genre: "nombre", groupe: "Revenus de l'année", alimente: true, aide: "", choix: [], pas: null, motif: null, ...c,
  };
}

export function document(d: Partial<DocumentLu["lecture"]>): DocumentLu["lecture"] {
  return { valeurs: {}, ecartees: [], refus: null, avertissements: [], extraits: {}, ...d };
}

/** Une réponse qu'on libère quand on veut. */
export function promesse<T>() {
  let tenir!: (v: T) => void;
  let rompre!: (e: unknown) => void;
  const attente = new Promise<T>((ok, ko) => { tenir = ok; rompre = ko; });
  return { attente, tenir, rompre };
}
