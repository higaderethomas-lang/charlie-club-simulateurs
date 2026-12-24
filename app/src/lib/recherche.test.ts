import { expect, it } from "vitest";
import { calculateur } from "@/test/fabrique";
import { chercher, parFamille } from "./recherche";

const liste = [
  calculateur({ cle: "a", nom: "Démembrement", description: "Usufruit et nue-propriété.", exemple: "Un bien de 400 000 €", famille: "Transmission" }),
  calculateur({ cle: "b", nom: "Crédit", description: "La mensualité d'un prêt.", exemple: "Emprunt sur 25 ans", famille: "Immobilier et crédit" }),
  calculateur({ cle: "c", nom: "Donation", description: "Les droits.", exemple: "À ma fille", famille: "Transmission" }),
];
const cles = (texte: string) => chercher(liste, texte).map((c) => c.cle);

it("cherche sans tenir compte des accents ni des majuscules", () => {
  expect(cles("demembrement")).toEqual(["a"]);
  expect(cles("CREDIT")).toEqual(["b"]);
});

it("cherche dans le nom, la description et l'exemple, tous les mots", () => {
  expect(cles("usufruit")).toEqual(["a"]);
  expect(cles("emprunt mensualite")).toEqual(["b"]);
  expect(cles("emprunt usufruit")).toEqual([]);
});

it("montre tout quand la recherche est vide", () => {
  expect(cles("  ")).toEqual(["a", "b", "c"]);
});

it("range par famille, dans l'ordre du catalogue", () => {
  expect(parFamille(liste).map(([f, cs]) => [f, cs.map((c) => c.cle)])).toEqual([
    ["Transmission", ["a", "c"]],
    ["Immobilier et crédit", ["b"]],
  ]);
});
