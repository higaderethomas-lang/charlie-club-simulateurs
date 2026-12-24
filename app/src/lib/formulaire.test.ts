import { describe, expect, it } from "vitest";
import { calculateur, champ } from "@/test/fabrique";
import { besoins, caseCochee, champsVisibles, defautsEffaces, erreurDuNombre, preparer, unite, valeursParDefaut } from "./formulaire";

const locatif = calculateur({
  champs: [
    champ({ cle: "dispositif", genre: "choix", choix: ["aucun", "pinel"], defaut: "aucun" }),
    champ({ cle: "surface", genre: "entier", sauf: { champ: "dispositif", valeur: "aucun" } }),
    champ({ cle: "zone", genre: "choix", choix: ["a", "b"], si: { champ: "dispositif", valeur: "pinel" } }),
    champ({ cle: "loyer_zone_a", si: { champ: "zone", valeur: "a" } }),
  ],
});
const cles = (valeurs: Record<string, string>) => champsVisibles(locatif, valeurs).map((c) => c.cle);

describe("champsVisibles", () => {
  it("respecte si et sauf", () => {
    expect(cles({ dispositif: "aucun" })).toEqual(["dispositif"]);
    expect(cles({ dispositif: "pinel" })).toEqual(["dispositif", "surface", "zone"]);
  });

  it("cache aussi ce qui dépend d'un champ caché", () => {
    expect(cles({ dispositif: "pinel", zone: "a" })).toContain("loyer_zone_a");
    expect(cles({ dispositif: "aucun", zone: "a" })).not.toContain("loyer_zone_a");
  });
});

describe("preparer", () => {
  it("n'envoie ni un champ vide ni un champ caché", () => {
    const { parametres } = preparer(locatif, { dispositif: "aucun", surface: "50", loyer_zone_a: "" });
    expect(parametres).toEqual({ dispositif: "aucun" });
  });

  it("convertit les nombres écrits à la française", () => {
    const c = calculateur({ champs: [champ({ cle: "prix" }), champ({ cle: "tmi", genre: "choix", choix: ["30"] })] });
    expect(preparer(c, { prix: "120 000,50 €", tmi: "30" }).parametres).toEqual({ prix: 120000.5, tmi: "30" });
  });

  it("signale un texte illisible et ne l'envoie pas", () => {
    const c = calculateur({ champs: [champ({ cle: "prix" }), champ({ cle: "duree", genre: "entier" })] });
    const { parametres, erreurs } = preparer(c, { prix: "beaucoup", duree: "2,5" });
    expect(parametres).toEqual({});
    expect(erreurs).toEqual({
      prix: "Entrez un nombre, par exemple 120 000 ou 1 250,50.",
      duree: "Entrez un nombre entier, sans virgule.",
    });
  });

  it.each(["1.000", "25,000", "2.5", "3 5"])("refuse %s dans un nombre entier", (texte) => {
    const c = calculateur({ champs: [champ({ cle: "duree", genre: "entier", groupement: false })] });
    expect(preparer(c, { duree: texte })).toEqual({ parametres: {}, erreurs: { duree: "Entrez un nombre entier, sans virgule." } });
  });

  it("envoie le défaut d'un champ vidé, celui que l'écran va remontrer", () => {
    const c = calculateur({ champs: [
      champ({ cle: "taux_pct", defaut: 4.87, groupement: false }), champ({ cle: "apport" }),
      champ({ cle: "statut", genre: "choix", choix: ["salarie", "tns"], defaut: "salarie" }),
    ] });
    const vides = { taux_pct: " ", apport: "", statut: "" };
    expect(preparer(c, vides).parametres).toEqual({ taux_pct: 4.87, statut: "salarie" });
    expect(defautsEffaces(c, vides)).toEqual({ taux_pct: 4.87, statut: "salarie" });
    expect(defautsEffaces(c, { taux_pct: "0", statut: "tns" })).toEqual({});
  });

  it("envoie une case décochée à la main, pas une case jamais touchée", () => {
    const c = calculateur({ champs: [champ({ cle: "a", genre: "booleen" }), champ({ cle: "b", genre: "booleen", defaut: true })] });
    expect(preparer(c, valeursParDefaut(c)).parametres).toEqual({ b: true });
    expect(preparer(c, { a: false, b: false }).parametres).toEqual({ a: false, b: false });
  });
});

describe("la case qui se coche au-delà d'un seuil", () => {
  const travaux = champ({ cle: "forfait", genre: "booleen", defaut_au_dela: { champ: "duree", seuil: 5 } });
  const c = calculateur({ champs: [champ({ cle: "duree", genre: "entier" }), travaux] });

  it("suit la durée tant que personne n'y touche", () => {
    expect(caseCochee(travaux, { duree: "5" })).toBe(false);
    expect(caseCochee(travaux, { duree: "6" })).toBe(true);
    expect(preparer(c, { duree: "6" }).parametres).toEqual({ duree: 6, forfait: true });
    expect(preparer(c, { duree: "5" }).parametres).toEqual({ duree: 5 });
  });

  it("garde ensuite le choix du conseiller", () => {
    expect(caseCochee(travaux, { duree: "6", forfait: false })).toBe(false);
    expect(preparer(c, { duree: "6", forfait: false }).parametres.forfait).toBe(false);
  });
});

it("explique comment saisir un département ou une commune de Corse", () => {
  const departement = champ({ cle: "departement", genre: "entier", groupement: false });
  const commune = champ({ cle: "code_insee", genre: "entier", groupement: false });
  expect(erreurDuNombre(departement, "2B")).toBe("Pour la Corse, entrez 20 : le taux est le même en 2A et en 2B.");
  expect(erreurDuNombre(commune, "2A004")).toBe("Les communes de Corse ne sont pas prises en charge : laissez ce champ vide.");
  expect(erreurDuNombre(departement, "2C")).toBe("Entrez un nombre entier, sans virgule.");
});

describe("besoins", () => {
  const c = calculateur({
    requis: [["prix"], ["loyer", "revenu"], ["rente", "capital"]],
    champs: [
      champ({ cle: "prix" }), champ({ cle: "loyer" }), champ({ cle: "revenu" }), champ({ cle: "capital" }),
      champ({ cle: "rente", si: { champ: "prix", valeur: "1" } }), champ({ cle: "frais" }),
    ],
  });

  it("sépare ce qui est obligatoire de ce qui se choisit", () => {
    const { obligatoires, auChoix } = besoins(c, {});
    expect(obligatoires).toEqual(["prix", "capital"]);
    expect(auChoix.map((g) => g.map((x) => x.cle))).toEqual([["loyer", "revenu"]]);
  });
});

describe("unite", () => {
  it("met € sur un montant et % sur un taux", () => {
    expect(unite(champ({ cle: "prix", groupement: true }))).toBe("€");
    expect(unite(champ({ cle: "rente_invalidite_66", libelle: "Rente au-delà de 66 % (par an)" }))).toBe("€");
    expect(unite(champ({ cle: "taux_annuel_pct", libelle: "Taux annuel", groupement: false }))).toBe("%");
  });

  it("ne répète pas le % déjà écrit dans le libellé", () => {
    expect(unite(champ({ cle: "taux_pct", libelle: "Taux du prêt (%)", groupement: false }))).toBeNull();
  });

  it("ne met rien sur des points, un nombre de parts ou une année", () => {
    expect(unite(champ({ cle: "points_rci" }))).toBeNull();
    expect(unite(champ({ cle: "nombre_parts_sortie" }))).toBeNull();
    expect(unite(champ({ cle: "annee", genre: "entier", groupement: false }))).toBeNull();
  });
});
