import { describe, expect, it } from "vitest";
import type { Scalaire, ValeurPreremplie } from "@/lib/api";
import { calculateur, champ } from "@/test/fabrique";
import { effacerGardees, preferer, quitterClient, quitterObjet, reprendre, saisieVierge, taper } from "./reprise";

const calc = calculateur({ champs: [
  champ({ cle: "revenu" }),
  champ({ cle: "parts", defaut: 1, groupement: false }),
  champ({ cle: "situation", genre: "choix", choix: ["seul", "couple"] }),
] });
const v = (valeur: Scalaire | null): ValeurPreremplie => ({
  valeur, detail: null, note: null, alerte: null, champs: [], origine: "avis.pdf, page 1", hypothese: null,
});

describe("reprise d'une fiche", () => {
  it("remplit, puis rend les valeurs par défaut quand le client est retiré", () => {
    const remplie = reprendre(calc, saisieVierge(calc), { revenu: v(120000), parts: v(2.5), situation: v("couple") });
    expect(remplie.valeurs).toEqual({ revenu: 120000, parts: 2.5, situation: "couple" });
    const vide = reprendre(calc, remplie, {});
    expect(vide.valeurs).toEqual({ revenu: undefined, parts: 1, situation: undefined });
    expect(vide.reprises).toEqual({});
  });

  it("ne garde rien du client précédent", () => {
    const premier = reprendre(calc, saisieVierge(calc), { revenu: v(120000), parts: v(2.5) });
    expect(reprendre(calc, premier, { revenu: v(80000) }).valeurs).toMatchObject({ revenu: 80000, parts: 1 });
  });

  it("garde une valeur tapée, le dit, et la remplace seulement sur demande", () => {
    const tapee = taper(calc, saisieVierge(calc), "revenu", "50 000");
    const suite = reprendre(calc, tapee, { revenu: v(120000), parts: v(2) });
    expect(suite.valeurs).toMatchObject({ revenu: "50 000", parts: 2 });
    expect(Object.keys(suite.ecartees)).toEqual(["revenu"]);
    const remplacee = preferer(calc, suite);
    expect(remplacee.valeurs).toMatchObject({ revenu: 120000, parts: 2 });
    expect([remplacee.ecartees, remplacee.tapes]).toEqual([{}, []]);
  });

  it("perd l'origine à la modification, pas à la simple mise en forme", () => {
    const remplie = reprendre(calc, saisieVierge(calc), { revenu: v(120000) });
    expect(taper(calc, remplie, "revenu", "120 000").reprises).toHaveProperty("revenu");
    expect(taper(calc, remplie, "revenu", "120 001").reprises).toEqual({});
    expect(taper(calc, remplie, "revenu", "").reprises).toEqual({});
  });

  it("au départ du client, retire ses valeurs même modifiées et nomme celles tapées de zéro", () => {
    let s = reprendre(calc, saisieVierge(calc), { revenu: v(120000), parts: v(2.5) });
    s = taper(calc, s, "revenu", "130 000");
    s = taper(calc, s, "situation", "couple");
    const parti = quitterClient(calc, s);
    expect(parti.valeurs).toEqual({ revenu: undefined, parts: 1, situation: "couple" });
    expect(parti.gardees).toEqual(["situation"]);
    // Un deuxième changement ne perd pas cette mémoire, et une nouvelle frappe vaut confirmation.
    expect(quitterClient(calc, parti).gardees).toEqual(["situation"]);
    expect(taper(calc, parti, "situation", "seul").gardees).toEqual([]);
    expect(effacerGardees(calc, parti)).toMatchObject({ valeurs: { situation: undefined }, gardees: [], tapes: [] });
  });

  it("au changement de personne, garde ce qui vient du client et retire ce qui vient de la personne", () => {
    let s = reprendre(calc, saisieVierge(calc), { revenu: v(120000), parts: v(2.5) });
    s = taper(calc, taper(calc, s, "revenu", "130 000"), "parts", "3");
    s = taper(calc, s, "situation", "couple");
    const parti = quitterObjet(calc, s, ["revenu"]);
    expect(parti.valeurs).toEqual({ revenu: undefined, parts: "3", situation: "couple" });
    expect(parti.gardees).toEqual(["situation"]);
    expect(reprendre(calc, parti, { revenu: v(90000) }).valeurs.revenu).toBe(90000);
    // La valeur commune, retouchée, part quand même avec le client.
    expect(quitterClient(calc, parti).valeurs.parts).toBe(1);
  });

  it("ignore un champ inconnu, un choix inconnu et une valeur vide", () => {
    const s = saisieVierge(calc);
    expect(reprendre(calc, s, { autre: v(1), situation: v("trio"), revenu: v(null) }).valeurs).toEqual(s.valeurs);
  });
});
