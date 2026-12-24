import { describe, expect, it } from "vitest";
import type { Graphique } from "@/lib/api";
import { couper, echelle, nomDuPoint, planBarres, planCourbes, resumer, valeurCourte, valeurExacte } from "./graphique";

const simple = (t: string) => t.replace(/\s/g, " ");
const donnees = (g: Partial<Graphique>): Graphique => ({
  titre: "Essai", nature: "colonnes", abscisses: ["A", "B"], series: [{ libelle: "Impôt", valeurs: [100, 50] }],
  unite: "eur", lecture: "", repere: null, repere_libelle: "", ...g,
});

describe("les valeurs", () => {
  it("s'abrègent selon la grandeur de l'axe", () => {
    expect(simple(valeurCourte(120000, "eur", 200000))).toBe("120 k€");
    expect(simple(valeurCourte(1200000, "eur", 2e6))).toBe("1,2 M€");
    expect(simple(valeurCourte(2500, "eur", 5000))).toBe("2 500 €");
    expect(simple(valeurCourte(2500, "eur", 10000))).toBe("2,5 k€");
    expect(simple(valeurCourte(0, "eur", 2e6))).toBe("0 €");
    expect(simple(valeurCourte(-50000, "eur", 50000))).toBe("-50 k€");
    expect(simple(valeurCourte(12.5, "pct", 20))).toBe("12,5 %");
  });

  it("s'écrivent en entier dans l'infobulle", () => {
    expect(simple(valeurExacte(84901.2, "eur"))).toBe("84 901 €");
    expect(simple(valeurExacte(-0.2, "eur"))).toBe("0 €");
    expect(simple(valeurExacte(3.25, "pct"))).toBe("3,25 %");
    expect(valeurExacte(null, "eur")).toBe("pas de valeur");
  });
});

describe("l'échelle", () => {
  it("prend des graduations rondes qui couvrent les valeurs", () => {
    expect(echelle([0, 90383]).graduations).toEqual([0, 25000, 50000, 75000, 100000]);
    const e = echelle([-246697, -1589]);
    expect(e.min).toBeLessThanOrEqual(-246697);
    expect(e.max).toBe(0);
  });

  it("ne laisse pas la moitié du dessin à une petite valeur négative", () => {
    const e = echelle([-50403, 1700000], true, 3);
    expect(e.min).toBeLessThan(-50403);
    expect(e.min).toBeGreaterThan(-200000);
    expect(e.graduations[0]).toBe(0);
  });

  it("supporte des valeurs toutes nulles ou toutes égales", () => {
    for (const v of [[0], [5000, 5000], []]) {
      const e = echelle(v, false);
      expect(e.max).toBeGreaterThan(e.min);
      expect(e.graduations.every(Number.isFinite)).toBe(true);
    }
  });
});

it("coupe un libellé entre les mots, sans rien perdre", () => {
  expect(couper("Épargne déjà programmée", 12)).toEqual(["Épargne déjà", "programmée"]);
  expect(couper("Tranche à 11 %", 12)).toEqual(["Tranche à", "11 %"]);
  expect(couper("Prélèvements", 5)).toEqual(["Prélèvements"]);
});

describe("le plan des barres", () => {
  it("couche les colonnes quand leurs libellés ne tiennent pas dessous", () => {
    const longs = donnees({ abscisses: ["Avec donation entre époux : un quart en pleine propriété et trois quarts en usufruit", "Décès du conjoint en premier", "Décès du client en premier", "Avec la donation envisagée"], series: [{ libelle: "Droits", valeurs: [4, 3, 2, 1] }] });
    expect(planBarres(longs, 640).couche).toBe(true);
    expect(planBarres(donnees({}), 320).couche).toBe(false);
    expect(planBarres(donnees({ nature: "barres" }), 640).couche).toBe(true);
  });

  it("empile les valeurs négatives sous zéro", () => {
    const g = donnees({ nature: "colonnes_empilees", abscisses: ["1"], series: [8, -5, 2].map((v, i) => ({ libelle: `S${i}`, valeurs: [v] })) });
    expect(planBarres(g, 400).segments.map((s) => [s.de, s.a])).toEqual([[0, 8], [0, -5], [8, 10]]);
  });

  it("ne dessine rien pour une valeur absente", () => {
    expect(planBarres(donnees({ series: [{ libelle: "Prêt", valeurs: [null, 3] }] }), 400).segments).toHaveLength(1);
  });
});

describe("les graduations", () => {
  const axe = (unite: string, valeurs: number[]) =>
    planCourbes(donnees({ nature: "courbe", unite, series: [{ libelle: "Capital", valeurs }] }), 640).graduations.map((x) => simple(x.texte));
  it.each([
    ["eur", [100_000, 100_200]], ["eur", [1_000_000, 1_004_000]], ["eur", [10, 11]], ["pct", [3, 3.01]],
  ] as [string, number[]][])("ne se répètent pas quand le pas est petit, en %s de %j", (unite, valeurs) => {
    const textes = axe(unite, valeurs);
    expect(new Set(textes).size).toBe(textes.length);
  });
  it("gardent peu de décimales quand le pas est grand", () => {
    expect(axe("eur", [100_000, 180_000])[1]).toBe("120 k€");
  });
});

describe("le nom d'un point", () => {
  it("dit « Année » devant un simple rang, pas devant une date ou un âge", () => {
    expect(nomDuPoint(donnees({ abscisses: ["1", "2", "3"] }), 2)).toBe("Année 3");
    expect(nomDuPoint(donnees({ abscisses: ["2026", "2027"] }), 0)).toBe("2026");
    expect(nomDuPoint(donnees({ abscisses: ["65", "66"] }), 0)).toBe("65");
  });
});

describe("le plan des courbes", () => {
  it("dit quand l'axe ne part pas de zéro", () => {
    const g = donnees({ nature: "courbe", series: [{ libelle: "Capital", valeurs: [100, 120] }] });
    expect(planCourbes(g, 400).sansZero).toBe(true);
    expect(planCourbes({ ...g, nature: "aire" }, 400).sansZero).toBe(false);
    expect(planCourbes({ ...g, series: [{ libelle: "Capital", valeurs: [-5, 120] }] }, 400).sansZero).toBe(false);
  });

  it("interrompt la ligne où la valeur manque", () => {
    const g = donnees({ nature: "courbe", abscisses: ["1", "2", "3", "4"], series: [{ libelle: "Capital", valeurs: [1, 2, null, 4] }] });
    expect(planCourbes(g, 400).lignes[0].troncons.map((t) => t.length)).toEqual([2, 1]);
  });

  it("espace les libellés de l'axe quand la place manque", () => {
    const abscisses = Array.from({ length: 22 }, (_, i) => String(2026 + i));
    const g = donnees({ nature: "aire", abscisses, series: [{ libelle: "Capital", valeurs: abscisses.map(Number) }] });
    const visibles = planCourbes(g, 320).etiquettes.length;
    expect(visibles).toBeGreaterThan(3);
    expect(visibles).toBeLessThan(10);
  });
});

describe("le résumé", () => {
  it("donne chaque valeur quand elles sont peu nombreuses", () => {
    expect(simple(resumer(donnees({})))).toBe("Impôt. A : 100 €, B : 50 €.");
  });

  it("donne le début, la fin et les extrêmes d'une longue série, et le repère", () => {
    const g = donnees({
      abscisses: ["1", "2", "3", "4", "5", "6", "7"], series: [{ libelle: "Capital", valeurs: [5, 9, 1, 2, 3, 4, 6] }],
      repere: 7, repere_libelle: "Cible",
    });
    expect(simple(resumer(g))).toBe("Capital. De 5 € (Année 1) à 6 € (Année 7), au plus bas 1 € (Année 3), au plus haut 9 € (Année 2). Cible : 7 €.");
  });
});
