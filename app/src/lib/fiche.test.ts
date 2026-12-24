import { describe, expect, it } from "vitest";
import type { FicheV1, ValeurFiche } from "@/lib/api";
import { champClient, document } from "@/test/fabrique";
import { afficherValeur, age, ajouterLecture, compter, desaccord, ecrireSaisie, lireSaisie, modifier, rejeter, retenir, valider } from "./fiche";

const montant = champClient({ cle: "revenu_salaires" });
const date = champClient({ cle: "date_naissance", genre: "date" });
const parts = champClient({ cle: "nombre_parts", pas: 0.25 });
const proposee = (valeur: number, source = "avis.pdf, page 1"): ValeurFiche => ({ valeur, statut: "proposee", source });
const fiche = (champs: FicheV1["champs"]): FicheV1 => ({ id: "a", nom: "BUFFETT", prenom: "Warren", champs });

describe("saisie", () => {
  it.each(["30/08/1960", "30-8-1960", "30.08.1960", "30081960", " 30 08 1960 "])("lit la date %s", (texte) => {
    expect(lireSaisie(date, texte)).toEqual({ valeur: "1960-08-30" });
  });
  it.each(["31/02/1960", "30/08/60", "08/30/1960", "août 1960"])("refuse la date %s", (texte) => {
    expect(lireSaisie(date, texte)).toHaveProperty("erreur");
  });
  it("lit et écrit les nombres à la française", () => {
    expect(lireSaisie(montant, "120 000,50 €")).toEqual({ valeur: 120000.5 });
    expect(lireSaisie(montant, "120.000")).toHaveProperty("erreur");
    expect(lireSaisie(parts, "2,5")).toEqual({ valeur: 2.5 });
    expect(lireSaisie(champClient({ cle: "enfants", genre: "entier" }), "1,5")).toHaveProperty("erreur");
    expect(ecrireSaisie(date, "1960-08-30")).toBe("30/08/1960");
    expect(afficherValeur(montant, 120000).replace(/\s/g, " ")).toBe("120 000 €");
    expect(afficherValeur(parts, 2.5)).toBe("2,5");
    expect(afficherValeur(champClient({ cle: "dettes" }), 96000.5)).toBe("96\u00a0000,50\u00a0€");
    expect(lireSaisie(montant, "  ")).toEqual({ valeur: null });
  });
  it("vérifie la forme du code postal", () => {
    const code = champClient({ cle: "code_postal", genre: "texte", motif: "[0-9]{5}" });
    expect(lireSaisie(code, "01004")).toEqual({ valeur: "01004" });
    expect(lireSaisie(code, "7500")).toHaveProperty("erreur");
  });
});

it("calcule l'âge avant et après l'anniversaire", () => {
  expect(age("1960-08-30", new Date(2026, 7, 29))).toBe(65);
  expect(age("1960-08-30", new Date(2026, 7, 30))).toBe(66);
});

it("ne compte pas une proposition parmi les valeurs confirmées", () => {
  const f = fiche({ a: proposee(1), b: { valeur: 2, statut: "saisie" }, c: { valeur: 3, statut: "validee" }, d: { valeur: null, statut: "saisie" } });
  expect(compter(f)).toEqual({ confirmees: 2, aValider: 1 });
});

it("ne tranche pas sur une valeur qui a changé depuis l'affichage", () => {
  const f = fiche({ revenu_salaires: proposee(110000) });
  expect(valider(f, "revenu_salaires", proposee(120000))).toBeNull();
  expect(rejeter(f, "revenu_salaires", proposee(120000))).toBeNull();
  expect(retenir(f, "revenu_salaires", proposee(130000), proposee(120000))).toBeNull();
});

it("oublie l'extrait dès que le conseiller a tranché", () => {
  const vue = { ...proposee(120000), extrait: "Salaires 120 000" };
  const f = fiche({ revenu_salaires: vue });
  const validee = { ...proposee(120000), statut: "validee" };
  expect(valider(f, "revenu_salaires", vue)?.champs.revenu_salaires).toEqual(validee);
  expect(retenir(f, "revenu_salaires", vue, vue)?.champs.revenu_salaires).toEqual(validee);
});

it("repasser dans un champ sans le changer ne valide pas sa proposition", () => {
  const f = fiche({ revenu_salaires: proposee(110000) });
  expect(modifier(f, "revenu_salaires", 110000)).toBeNull();
  expect(modifier(f, "revenu_pensions", null)).toBeNull();
  expect(modifier(f, "revenu_salaires", 5)?.champs.revenu_salaires).toEqual({ valeur: 5, statut: "saisie" });
});

it("garde l'ancienne proposition quand un second document la contredit", () => {
  const ancienne = { ...proposee(120000), extrait: "Salaires 120 000" };
  const nouvelle = proposee(110000, "bilan.pdf, page 2");
  const lues = ajouterLecture({}, {
    lecture: document({ valeurs: { revenu_salaires: nouvelle } }),
    conflits: [{ cle: "revenu_salaires", libelle: "Salaires", actuelle: ancienne, proposee: nouvelle }],
  });
  expect(desaccord(nouvelle, lues.revenu_salaires)).toEqual([
    { valeur: nouvelle, extrait: null }, { valeur: ancienne, extrait: "Salaires 120 000" },
  ]);
  expect(desaccord(nouvelle, [{ valeur: nouvelle, extrait: null }])).toBeNull();
});
