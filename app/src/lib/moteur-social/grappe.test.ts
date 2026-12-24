import { describe, expect, it } from "vitest";

import { evaluerEnParallele } from "./grappe";
import { type Demande, DemandeRefusee, evaluer } from "./moteur";

const NETTE = "indépendant . rémunération . nette";
const partage = (cout: number): Demande => ({
  modele: "independant",
  situation: { "entreprise . imposition": "'IS'", "indépendant . rémunération . brute": `${cout} €/an`, date: "01/01/2025" },
  sorties: [NETTE],
});

describe("les évaluations réparties", () => {
  it("rendent la même chose que l'évaluation directe, dans l'ordre, doublons compris", async () => {
    const grille = [...Array.from({ length: 24 }, (_, i) => partage(2000 + i * 4000)), partage(2000), partage(50000)];
    expect(await evaluerEnParallele(grille)).toEqual(evaluer(grille));
    // La seconde fois, tout vient de la mémoire.
    const debut = performance.now();
    expect(await evaluerEnParallele(grille)).toEqual(evaluer(grille.slice(0, 1)).concat(await evaluerEnParallele(grille.slice(1))));
    expect(performance.now() - debut).toBeLessThan(1000);
  }, 60_000);

  it("ne confondent pas deux demandes qui ne diffèrent que par une valeur, une sortie ou une unité", async () => {
    const mensuelle = { ...partage(60000), unites: { [NETTE]: "€/mois" } };
    const [annee, mois, autre] = await evaluerEnParallele([partage(60000), mensuelle, partage(61000)]);
    expect(mois.valeurs[NETTE]! * 12).toBeCloseTo(annee.valeurs[NETTE]!, 0);
    expect(autre.valeurs[NETTE]).not.toBe(annee.valeurs[NETTE]);
  });

  it("refusent la liste entière si une demande ne convient pas", async () => {
    await expect(evaluerEnParallele([partage(1000), { ...partage(1000), sorties: ["inconnue"] }])).rejects.toBeInstanceOf(DemandeRefusee);
  });
});
