import { expect, it } from "vitest";
import type { ValeurPreremplie } from "@/lib/api";
import { calculateur, champ } from "@/test/fabrique";
import { entreesDuClient } from "./ensemble";

const v = (valeur: number): ValeurPreremplie => ({ valeur, detail: null, note: null, alerte: null, champs: [], origine: "saisie", hypothese: null });
const impot = calculateur({ cle: "impot", requis: [["revenu"], ["parts", "enfants"]], champs: [
  champ({ cle: "revenu" }), champ({ cle: "parts" }), champ({ cle: "enfants" }), champ({ cle: "annee", defaut: 2026 }),
] });
const credit = calculateur({ cle: "credit", requis: [["capital"]], champs: [champ({ cle: "capital" })] });

it("prépare les calculs prêts, avec les valeurs proposées", () => {
  const [seul] = entreesDuClient([impot, credit], { impot: { valeurs: { revenu: v(50000), parts: v(2) } } });
  expect(seul).toMatchObject({ qui: null, objet: null, parametres: { revenu: 50000, parts: 2, annee: 2026 }, manquants: [] });
});

it("nomme ce qui manque, une seule fois pour des champs au choix", () => {
  const [seul] = entreesDuClient([impot], { impot: { valeurs: { annee: v(2025) } } });
  expect(seul.manquants.map((c) => c.cle)).toEqual(["revenu", "parts"]);
});

it("sépare les personnes du couple et oublie les calculateurs que la fiche ne remplit pas", () => {
  const entrees = entreesDuClient([impot, credit], {
    impot: { valeurs: { parts: v(2) }, objets: [{ libelle: "Client", valeurs: { revenu: v(1) } }, { libelle: "Conjoint", valeurs: {} }] },
    credit: { valeurs: {}, non_repris: { capital: "absent" } },
  });
  expect(entrees.map((e) => [e.id, e.qui, e.manquants.length])).toEqual([["impot-0", "Client", 0], ["impot-1", "Conjoint", 1]]);
});
