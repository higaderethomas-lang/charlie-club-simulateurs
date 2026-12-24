import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { Resultat as Donnees, Sortie } from "@/lib/api";
import { espacesVisibles } from "@/lib/format";
import { aUnLibelle } from "@/lib/libelles-choix";
import { Resultat } from "./Resultat";

afterEach(cleanup);

// Les résultats de référence du moteur : un par calculateur, au format exact de l'API.
const DOSSIER = join(process.cwd(), "../moteur/tests/references");
const references = readdirSync(DOSSIER)
  .filter((f) => f.endsWith(".json"))
  .map((f) => JSON.parse(readFileSync(join(DOSSIER, f), "utf8")) as { attendu: Donnees; parametres: object });

const vide: Donnees = {
  calculateur: "essai", kpis: [], lecture: [], tableau: null, tableaux: [], comparaison: null,
  graphiques: [], hypotheses: [], avertissements: [], internes: [],
};

describe("Resultat", () => {
  it("a une référence par calculateur", () => {
    expect(references.length).toBeGreaterThan(0);
    expect(new Set(references.map((r) => r.attendu.calculateur)).size).toBe(references.length);
  });

  it.each(references.map((r) => [r.attendu.calculateur, r.attendu] as const))("affiche tout le résultat de %s", (_, attendu) => {
    const { container } = render(<Resultat sortie={attendu} />);
    const affiche = container.textContent!;
    const tableaux = [attendu.tableau, ...attendu.tableaux].filter((t) => t !== null);
    const textes = [
      ...attendu.kpis.flatMap((k) => [k.libelle, k.valeur]),
      ...attendu.lecture,
      ...tableaux.flatMap((t) => [t.titre, ...t.colonnes, ...t.lignes.flat()]),
      ...(attendu.comparaison?.scenarios.map((s) => s.nom) ?? []),
      ...(attendu.comparaison?.lignes.flatMap((l) => [l.indicateur, ...l.valeurs]) ?? []),
      ...attendu.graphiques.flatMap((g) => [g.titre, g.lecture]),
      ...attendu.hypotheses,
      ...attendu.avertissements,
    ];
    for (const texte of textes) expect(affiche).toContain(espacesVisibles(texte));
    const dessins = screen.queryAllByRole("figure");
    expect(dessins.map((d) => d.querySelector("h3")!.textContent)).toEqual(attendu.graphiques.map((g) => g.titre));
    expect(affiche).not.toContain("\u202f");
    for (const dessin of dessins) {
      expect(dessin.querySelectorAll("[data-marque]").length).toBeGreaterThan(0);
      expect(dessin.innerHTML).not.toMatch(/NaN|Infinity|undefined/);
    }
    expect(affiche).not.toMatch(/undefined|null|NaN|\[object/);
    expect(container.querySelectorAll("table")).toHaveLength(tableaux.length + (attendu.comparaison ? 1 : 0));
  });

  it("montre les milliers avec une espace insécable assez large", () => {
    render(<Resultat sortie={{ ...vide, kpis: [{ libelle: "Droits", valeur: "120\u202f000\u00a0€", sens: 0 }] }} />);
    expect(screen.getByText("120\u00a0000\u00a0€", { normalizer: (t) => t })).toBeTruthy();
  });

  it("affiche le motif de refus au lieu du résultat", () => {
    const refus: Sortie = { calculateur: "essai", refus: "Il manque le taux ou la durée." };
    const { container } = render(<Resultat sortie={refus} />);
    expect(container.textContent).toBe("Il manque le taux ou la durée.");
  });

  it("aligne les nombres à droite et les textes à gauche", () => {
    const tableau = { titre: "Échéancier", colonnes: ["Année", "Capital", "Régime", "Écart", "Report"], lignes: [["2026", "1 000 €", "Réel", "50 €", "-"], ["2027", "-", "Micro", "couvert", "-"]] };
    render(<Resultat sortie={{ ...vide, tableau }} />);
    const [annee, capital, regime, ecart, report] = within(screen.getByRole("table", { name: "Échéancier" })).getAllByRole("columnheader");
    expect(annee.className).toContain("text-left");
    expect(capital.className).toContain("text-right");
    expect(regime.className).toContain("text-left");
    expect(ecart.className).toContain("text-right");
    expect(report.className).toContain("text-right");
  });

  it("dit quel scénario est le plus favorable, sans compter sur la seule couleur", () => {
    const comparaison = {
      titre: "", synthese: ["Le second coûte moins."], scenarios: [{ nom: "A", distinctions: ["Durée : 15 ans"] }, { nom: "B", distinctions: [] }],
      lignes: [{ indicateur: "Impôt", valeurs: ["200 €", "100 €"], ecart: "-100 €", meilleur: 1 }],
    };
    render(<Resultat sortie={{ ...vide, comparaison }} />);
    const table = screen.getByRole("table", { name: "Les scénarios côte à côte" });
    expect(within(table).getByRole("cell", { name: "100 € (le plus favorable)" })).toBeTruthy();
    expect(within(table).getByRole("columnheader", { name: "Écart" })).toBeTruthy();
    expect(screen.getByText("Durée : 15 ans")).toBeTruthy();
    expect(screen.getByText("Le second coûte moins.")).toBeTruthy();
  });

  it("rappelle que le résultat est indicatif", () => {
    render(<Resultat sortie={vide} />);
    expect(screen.getByText(/ne remplacent pas une étude personnalisée/)).toBeTruthy();
  });
});

it("les réponses à choix des références ont toutes un libellé", () => {
  const codes = references.flatMap((r) => Object.values(r.parametres)).filter((v): v is string => typeof v === "string");
  expect(codes.length).toBeGreaterThan(30);
  expect(codes.filter((code) => !aUnLibelle(code))).toEqual([]);
});
