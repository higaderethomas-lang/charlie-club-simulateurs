import { expect, it } from "vitest";
import { dansCombien, joursAvant } from "./pistes";

it("compte les jours d'après le calendrier, quelle que soit l'heure", () => {
  expect(joursAvant("2026-12-31", new Date(2026, 11, 31, 23, 50))).toBe(0);
  expect(joursAvant("2027-01-01", new Date(2026, 11, 31, 0, 5))).toBe(1);
  // Le passage à l'heure d'été ne fait pas perdre un jour.
  expect(joursAvant("2027-04-01", new Date(2027, 2, 1))).toBe(31);
});

it("dit le délai avec des mots", () => {
  expect([-3, 0, 1, 40, 59, 60, 354].map(dansCombien)).toEqual(
    ["Date passée", "Aujourd'hui", "Demain", "Dans 40 jours", "Dans 59 jours", "Dans 2 mois", "Dans 12 mois"]);
});
