import { expect, it } from "vitest";
import { auPas } from "@/components/ui/Curseur";
import { curseurs, ecrireAvecUnite } from "@/lib/leviers";
import { calculateur, champ } from "@/test/fabrique";

const essai = calculateur({
  champs: [champ({ cle: "montant" }), champ({ cle: "annee_revenus", genre: "entier" }), champ({ cle: "vide" }), champ({ cle: "duree_ans", genre: "entier" })],
});

it("propose les nombres déjà remplis, jamais une année", () => {
  const vus = curseurs(essai, { montant: 100_000, annee_revenus: 2025, duree_ans: 15 });
  expect(vus.map((c) => [c.cle, c.minimum, c.maximum])).toEqual([["montant", 0, 200_000], ["duree_ans", 1, 30]]);
});

it("ne fait varier que ce qui touche au chiffre montré", () => {
  const prevoyance = calculateur({ cle: "diagnostic_prevoyance", champs: [champ({ cle: "ij_contrats_jour" }), champ({ cle: "capital_deces_contrats" })] });
  expect(curseurs(prevoyance, {}, "Décès : capital à couvrir").map((c) => c.cle)).toEqual(["capital_deces_contrats"]);
});

it("garde une valeur de départ hors des bornes habituelles", () => {
  const credit = calculateur({ cle: "credit", champs: [champ({ cle: "taux_annuel_pct" })] });
  expect(curseurs(credit, { taux_annuel_pct: 12 })[0].maximum).toBe(12);
});

it("avance d'un pas rond, sans sortir des bornes", () => {
  expect(auPas(0.31, 0, 8, 0.1)).toBe(0.3);
  expect(auPas(99, 0, 8, 0.25)).toBe(8);
  expect(ecrireAvecUnite(2041, "année")).toBe("2041");
});
