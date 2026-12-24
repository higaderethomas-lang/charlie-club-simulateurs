import { describe, expect, it } from "vitest";

import { DEMANDES_MAX, DemandeRefusee, VERSIONS, evaluer } from "./moteur";

// Montants épinglés aux versions installées : une montée de version qui les déplace se voit ici.
const AS = "assimilé salarié . rémunération";
const TI = "indépendant";

describe("le moteur social", () => {
  it("un président de SAS : du coût pour la société au net avant impôt", () => {
    const [r] = evaluer([
      {
        modele: "assimile_salarie",
        situation: { [`${AS} . totale`]: "100000 €/an", date: "01/01/2026" },
        sorties: [`${AS} . totale`, `${AS} . brute`, `${AS} . nette . à payer avant impôt`, `${AS} . nette . imposable`],
      },
    ]);
    expect(r.valeurs[`${AS} . totale`]).toBeCloseTo(100000, 0);
    expect(r.valeurs[`${AS} . brute`]).toBeCloseTo(71329.85, 0);
    expect(r.valeurs[`${AS} . nette . à payer avant impôt`]).toBeCloseTo(56291.25, 0);
    expect(r.valeurs[`${AS} . nette . imposable`]).toBeCloseTo(59312.39, 0);
  });

  it("un gérant majoritaire à l'impôt sur les sociétés : cotisations et net", () => {
    const [r] = evaluer([
      {
        modele: "independant",
        situation: {
          "entreprise . imposition": "'IS'",
          [`${TI} . rémunération . brute`]: "80000 €/an",
          date: "01/01/2026",
        },
        sorties: [`${TI} . cotisations et contributions`, `${TI} . rémunération . nette`],
      },
    ]);
    expect(r.valeurs[`${TI} . cotisations et contributions`]).toBeCloseTo(25120, 0);
    expect(r.valeurs[`${TI} . rémunération . nette`]).toBeCloseTo(54880, 0);
    expect(
      (r.valeurs[`${TI} . cotisations et contributions`] ?? 0) + (r.valeurs[`${TI} . rémunération . nette`] ?? 0),
    ).toBeCloseTo(80000, 0);
  });

  it("les cotisations d'un gérant retombent sur les taux officiels, poste par poste", () => {
    // Taux publics de 2025, écrits ici à la main : un contrôle indépendant des règles.
    const PASS = 47100;
    const assiette = 80000 * 0.74; // abattement de 26 %
    const auDela = assiette - PASS;
    const C = `${TI} . cotisations et contributions`;
    const [r] = evaluer([
      {
        modele: "independant",
        situation: {
          "entreprise . imposition": "'IS'",
          [`${TI} . rémunération . brute`]: "80000 €/an",
          date: "01/01/2025",
        },
        sorties: [
          `${C} . assiette sociale`,
          `${C} . CSG-CRDS`,
          `${C} . cotisations . retraite de base`,
          `${C} . cotisations . retraite complémentaire`,
          `${C} . cotisations . invalidité et décès`,
        ],
      },
    ]);
    expect(r.valeurs[`${C} . assiette sociale`]).toBeCloseTo(assiette, 0);
    expect(Math.abs((r.valeurs[`${C} . CSG-CRDS`] ?? 0) - assiette * 0.097)).toBeLessThan(1);
    expect(
      Math.abs((r.valeurs[`${C} . cotisations . retraite de base`] ?? 0) - (PASS * 0.1787 + auDela * 0.0072)),
    ).toBeLessThan(1);
    expect(
      Math.abs(
        (r.valeurs[`${C} . cotisations . retraite complémentaire`] ?? 0) - (PASS * 0.081 + auDela * 0.091),
      ),
    ).toBeLessThan(1);
    expect(
      Math.abs((r.valeurs[`${C} . cotisations . invalidité et décès`] ?? 0) - PASS * 0.013),
    ).toBeLessThan(1);
  });

  it("répond aux deux demandes que construit le moteur Python", () => {
    const [president, gerant] = evaluer([
      {
        modele: "assimile_salarie",
        situation: { "assimilé salarié . rémunération . totale": "100000.00 €/an", date: "01/01/2025" },
        sorties: [
          "assimilé salarié . rémunération . nette . à payer avant impôt",
          "assimilé salarié . rémunération . nette . imposable",
          "assimilé salarié . cotisations . employeur",
          "assimilé salarié . cotisations . salarié",
        ],
      },
      {
        modele: "independant",
        situation: {
          "entreprise . imposition": "'IS'",
          "entreprise . activité": "'commerciale'",
          "indépendant . rémunération . brute": "80000.00 €/an",
          date: "01/01/2025",
          "indépendant . dividendes . soumis à prélèvements sociaux": "5000.00 €/an",
          "indépendant . dividendes . soumis à cotisations sociales": "51750.00 €/an",
        },
        sorties: [
          "indépendant . rémunération . nette",
          "indépendant . revenu professionnel",
          "indépendant . cotisations et contributions",
        ],
      },
    ]);
    expect(president.valeurs["assimilé salarié . rémunération . nette . à payer avant impôt"]).toBeCloseTo(56333.51, 1);
    expect(president.valeurs["assimilé salarié . rémunération . nette . imposable"]).toBeCloseTo(59340.87, 1);
    const cotisations =
      (president.valeurs["assimilé salarié . cotisations . employeur"] ?? 0) +
      (president.valeurs["assimilé salarié . cotisations . salarié"] ?? 0);
    expect(cotisations).toBeCloseTo(100000 - 56333.51, 0);
    for (const nom of Object.keys(gerant.valeurs)) expect(gerant.valeurs[nom]).not.toBeNull();
    expect(gerant.valeurs["indépendant . cotisations et contributions"]).toBeGreaterThan(25120);
  });

  it("un gérant établi en Martinique : son assiette et ses cotisations", () => {
    const [gerant] = evaluer([
      {
        modele: "independant",
        situation: {
          "entreprise . imposition": "'IS'",
          "entreprise . activité": "'commerciale'",
          "indépendant . rémunération . brute": "80000.00 €/an",
          date: "01/01/2025",
          "établissement . commune . département": "'Martinique'",
        },
        sorties: [
          "indépendant . rémunération . nette",
          "indépendant . revenu professionnel",
          "indépendant . cotisations et contributions",
          "indépendant . cotisations et contributions . assiette sociale",
        ],
      },
    ]);
    expect(gerant.valeurs["indépendant . cotisations et contributions . assiette sociale"]).toBeCloseTo(59200, 0);
    expect(gerant.valeurs["indépendant . cotisations et contributions"]).toBeCloseTo(27056, 0);
  });

  it("nomme les hypothèses que la situation ne renseigne pas", () => {
    const [r] = evaluer([
      {
        modele: "assimile_salarie",
        situation: { [`${AS} . brute`]: "80000 €/an" },
        sorties: [`${AS} . totale`],
      },
    ]);
    expect(r.manquantes).toContain("établissement . taux ATMP . taux collectif");
    expect(r.manquantes).not.toContain(`${AS} . brute`);
  });

  it("une grille se rend dans l'ordre, et chaque demande garde sa situation", () => {
    const reponses = evaluer(
      [40000, 60000, 80000].map((cout) => ({
        modele: "assimile_salarie" as const,
        situation: { [`${AS} . totale`]: `${cout} €/an` },
        sorties: [`${AS} . nette . à payer avant impôt`],
      })),
    );
    const nets = reponses.map((r) => r.valeurs[`${AS} . nette . à payer avant impôt`] ?? 0);
    expect(nets).toHaveLength(3);
    expect(nets[0]).toBeLessThan(nets[1]);
    expect(nets[1]).toBeLessThan(nets[2]);
  });

  it("refuse une règle que le modèle ne connaît pas", () => {
    expect(() =>
      evaluer([{ modele: "assimile_salarie", situation: {}, sorties: ["une règle inventée"] }]),
    ).toThrow(DemandeRefusee);
    expect(() =>
      evaluer([{ modele: "assimile_salarie", situation: { "règle inventée": "oui" }, sorties: [`${AS} . brute`] }]),
    ).toThrow(DemandeRefusee);
  });

  it("refuse une valeur qui n'est ni un montant, ni un choix, ni oui ou non, ni une date", () => {
    for (const valeur of ["80000", "80000 €/mois", "1 + 1", "indépendant . rémunération . brute * 2", ""]) {
      expect(() =>
        evaluer([{ modele: "assimile_salarie", situation: { [`${AS} . brute`]: valeur }, sorties: [`${AS} . brute`] }]),
      ).toThrow(DemandeRefusee);
    }
  });

  it("refuse un modèle inconnu, une liste vide et une grille trop longue", () => {
    expect(() => evaluer([])).toThrow(DemandeRefusee);
    expect(() =>
      evaluer([{ modele: "micro" as never, situation: {}, sorties: ["x"] }]),
    ).toThrow(DemandeRefusee);
    const une = { modele: "assimile_salarie" as const, situation: {}, sorties: [`${AS} . brute`] };
    expect(() => evaluer(Array.from({ length: DEMANDES_MAX + 1 }, () => une))).toThrow(DemandeRefusee);
  });
  it("un médecin gérant de SELARL : sa caisse, ses points de retraite de base, ses indemnités", () => {
    const [r] = evaluer([
      {
        modele: "independant",
        situation: {
          "entreprise . imposition": "'IS'",
          "entreprise . activité": "'libérale'",
          "entreprise . activité . libérale . réglementée": "oui",
          "indépendant . profession libérale . réglementée . métier": "'santé . médecin'",
          [`${TI} . rémunération . brute`]: "80000 €/an",
          date: "01/01/2026",
        },
        sorties: [
          `${TI} . cotisations et contributions`,
          "protection sociale . retraite . base . trimestres",
          "protection sociale . retraite . base . CNAVPL . points acquis",
          "protection sociale . maladie . arrêt maladie",
        ],
        unites: {
          "protection sociale . retraite . base . trimestres": "trimestre validé/an",
          "protection sociale . retraite . base . CNAVPL . points acquis": "point",
          "protection sociale . maladie . arrêt maladie": "€/jour",
        },
      },
    ]);
    expect(r.valeurs[`${TI} . cotisations et contributions`]).toBeCloseTo(19784.8, 0);
    expect(r.valeurs["protection sociale . retraite . base . trimestres"]).toBe(4);
    expect(r.valeurs["protection sociale . retraite . base . CNAVPL . points acquis"]).toBeCloseTo(563.2, 1);
    expect(r.valeurs["protection sociale . maladie . arrêt maladie"]).toBeCloseTo(81.1, 1);
  });

  it("une entreprise individuelle à l'impôt sur le revenu : le résultat fiscal se déduit des cotisations", () => {
    const [r] = evaluer([
      {
        modele: "independant",
        situation: {
          "entreprise . imposition": "'IR'",
          "entreprise . imposition . IR . type de bénéfices": "'BIC'",
          "entreprise . imposition . IR . régime micro-fiscal": "non",
          "entreprise . chiffre d'affaires": "120000 €/an",
          "entreprise . charges": "0 €/an",
          date: "01/01/2026",
        },
        sorties: [`${TI} . cotisations et contributions`, `${TI} . rémunération . nette`],
      },
    ]);
    expect(r.valeurs[`${TI} . cotisations et contributions`]).toBeCloseTo(35697, 0);
    expect(r.valeurs[`${TI} . rémunération . nette`]).toBeCloseTo(84303, 0);
  });

  it("refuse une demande qui n'est pas un objet", () => {
    for (const demande of [null, "x", 3]) expect(() => evaluer([demande as never])).toThrow(DemandeRefusee);
  });

  it("refuse une unité hors liste, ou posée sur une sortie non demandée", () => {
    const base = { modele: "assimile_salarie" as const, situation: {}, sorties: [`${AS} . brute`] };
    expect(() => evaluer([{ ...base, unites: { [`${AS} . brute`]: "kg" } }])).toThrow(DemandeRefusee);
    expect(() => evaluer([{ ...base, unites: { [`${AS} . nette`]: "€/mois" } }])).toThrow(DemandeRefusee);
  });

  it("annonce les versions réellement installées", async () => {
    const { readFileSync } = await import("node:fs");
    const { join } = await import("node:path");
    for (const [paquet, version] of Object.entries(VERSIONS)) {
      const installe = JSON.parse(
        readFileSync(join(process.cwd(), "node_modules", paquet, "package.json"), "utf8"),
      ) as { version: string };
      expect(installe.version).toBe(version);
    }
  });
});
