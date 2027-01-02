import { describe, expect, it } from "vitest";
import { ecrireMontant, ecrireNombre, espacesVisibles, lireNombre, sansAccents, sansCoupure } from "./format";

describe("lireNombre", () => {
  it.each([
    ["120 000", 120000],
    ["120\u202f000", 120000],
    ["120\u00a0000 €", 120000],
    ["-1 250 000", -1250000],
    [" 35 ", 35],
    ["120000", 120000],
    ["1 250,50", 1250.5],
    ["1250.50", 1250.5],
    ["3,4 %", 3.4],
    ["-2,5", -2.5],
    ["\u22122,5", -2.5],
    [",5", 0.5],
    ["0", 0],
  ])("lit %s", (texte, attendu) => {
    expect(lireNombre(texte)).toBe(attendu);
  });

  it("rend null pour un champ vide, jamais zéro", () => {
    expect(lireNombre("")).toBeNull();
    expect(lireNombre("  ")).toBeNull();
  });

  it.each(["abc", "12a", "1,2,3", "1.250,50", "1e5", "-", "%", "12-5", "Infinity"])("refuse %s", (texte) => {
    expect(lireNombre(texte)).toBeNaN();
  });

  it.each(["3 5", "1 2345", "12 00", "1 250, 5", "1234 567", "0,000 5"])("refuse %s, dont les espaces ne séparent pas des milliers", (texte) => {
    expect(lireNombre(texte)).toBeNaN();
  });

  it("laisse modifier un montant déjà mis en forme", () => {
    expect(lireNombre("120\u00a00000", { milliers: true })).toBe(1200000);
    expect(lireNombre("120\u00a000", { milliers: true })).toBe(12000);
    expect(lireNombre("120 0000", { milliers: true })).toBeNaN();
    expect(lireNombre("3\u00a05")).toBeNaN();
  });

  it("refuse 120.000 dans un montant : cent vingt, ou cent vingt mille ?", () => {
    expect(lireNombre("120.000", { milliers: true })).toBeNaN();
    expect(lireNombre("1250.50", { milliers: true })).toBe(1250.5);
    expect(lireNombre("3.125")).toBe(3.125);
  });
});

describe("ecrireNombre", () => {
  it("sépare les milliers d'une espace insécable", () => {
    expect(ecrireNombre(120000)).toBe("120\u00a0000");
    expect(ecrireNombre(1250.5)).toBe("1\u00a0250,5");
  });

  it("n'écrit pas une année avec une espace", () => {
    expect(ecrireNombre(2026, false)).toBe("2026");
  });

  it("garde toutes les décimales", () => {
    expect(ecrireNombre(4.0525, false)).toBe("4,0525");
  });
});

describe("ecrireMontant", () => {
  it.each([[96000.5, "96\u00a0000,50"], [96000, "96\u00a0000"], [-1250.25, "-1\u00a0250,25"], [0, "0"]])("écrit %s avec deux décimales ou aucune", (nombre, attendu) => {
    expect(ecrireMontant(nombre)).toBe(attendu);
  });

  it("ne perd rien de ce qui a été tapé", () => {
    expect(ecrireMontant(0.1255)).toBe("0,1255");
  });
});

it("espacesVisibles élargit les espaces fines d'un résultat entier", () => {
  expect(espacesVisibles({ kpis: [{ valeur: "120\u202f000\u00a0€" }], n: 1, vide: null }))
    .toEqual({ kpis: [{ valeur: "120\u00a0000\u00a0€" }], n: 1, vide: null });
});

it("sansAccents rapproche les écritures d'un même mot", () => {
  expect(sansAccents("Démembrement : L’Épargne")).toBe("demembrement : l'epargne");
});

it("un signe ne passe jamais seul à la ligne, et ce que relit un calculateur reste intact", () => {
  expect(sansCoupure({ constat: "Est-ce 30 % de « tout » ?", ajouts: { choix: "Plus de 5 %" } }))
    .toEqual({ constat: "Est-ce 30\u00a0% de «\u00a0tout\u00a0»\u00a0?", ajouts: { choix: "Plus de 5 %" } });
});
