import { describe, expect, it } from "vitest";
import type { Resultat } from "@/lib/api";
import { calculateur, champ } from "@/test/fabrique";
import { comparer, lireMesure, memesReponses } from "./comparaison";

const credit = calculateur({
  champs: [
    champ({ cle: "capital", libelle: "Montant emprunté" }),
    champ({ cle: "duree", libelle: "Durée", genre: "entier", groupement: false }),
    champ({ cle: "differe", libelle: "Différé", genre: "booleen" }),
  ],
});
const resultat = (...kpis: [string, string, number][]): Resultat => ({
  calculateur: "credit", kpis: kpis.map(([libelle, valeur, sens]) => ({ libelle, valeur, sens })), lecture: [], tableau: null,
  tableaux: [], comparaison: null, graphiques: [], hypotheses: [], avertissements: [], internes: [],
});

describe("comparer", () => {
  const vingt = { parametres: { capital: 300000, duree: 20 }, resultat: resultat(["Mensualité", "1 818\u202f€", 0], ["Coût total", "136 000 €", -1], ["Taux d'effort", "36,4 %", -1]) };
  const vingtCinq = { parametres: { capital: 300000, duree: 25, differe: true }, resultat: resultat(["Mensualité", "1 584 €", 0], ["Coût total", "175 200 €", -1], ["Taux d'effort", "31,7 %", -1]) };

  it("ne nomme que les réponses qui changent", () => {
    expect(comparer(credit, [vingt, vingtCinq]).scenarios).toEqual([
      { nom: "Scénario 1", distinctions: ["Durée : 20", "Différé : Non"] },
      { nom: "À l'écran", distinctions: ["Durée : 25", "Différé : Oui"] },
    ]);
  });

  it("donne l'écart signé, en points pour un taux, et le plus favorable", () => {
    expect(comparer(credit, [vingt, vingtCinq]).lignes.map((l) => [l.indicateur, l.ecart, l.meilleur])).toEqual([
      ["Mensualité", "-234\u00a0€", null], ["Coût total", "+39\u00a0200\u00a0€", 0], ["Taux d'effort", "-4,7\u00a0points", 1],
    ]);
  });

  it("n'invente pas d'écart entre deux mots, ni pour un chiffre absent, ni à trois scénarios", () => {
    const mots = { parametres: { duree: 30 }, resultat: resultat(["Mensualité", "Aucune", 0], ["Assurance", "12 €", -1]) };
    const lignes = comparer(credit, [vingt, mots]).lignes;
    expect(lignes[0]).toMatchObject({ ecart: "", meilleur: null });
    expect(lignes.at(-1)).toMatchObject({ indicateur: "Assurance", valeurs: ["-", "12 €"], ecart: "", meilleur: null });
    expect(comparer(credit, [vingt, vingtCinq, vingt]).lignes.every((l) => l.ecart === "")).toBe(true);
  });

  it("ne désigne pas de gagnant à égalité", () => {
    expect(comparer(credit, [vingt, vingt]).lignes.every((l) => l.meilleur === null && l.ecart === "0")).toBe(true);
  });
});

it("lit les montants, pas les phrases", () => {
  expect(lireMesure("-1 250,50 €")).toEqual({ nombre: -1250.5, decimales: 2, unite: "€" });
  expect(lireMesure("12 ans et 3 mois")).toBeNull();
  expect(lireMesure("01/02/2030")).toBeNull();
  expect(lireMesure("Option barème")).toBeNull();
});

it("reconnaît deux jeux de réponses identiques, quel que soit leur ordre", () => {
  expect(memesReponses({ a: 1, b: 2 }, { b: 2, a: 1 })).toBe(true);
  expect(memesReponses({ a: 1 }, { a: 1, b: false })).toBe(false);
});
