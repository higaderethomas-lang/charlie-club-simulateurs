import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import * as api from "@/lib/api";
import { calculateur, champ } from "@/test/fabrique";
import { BoutonSynthese } from "./Synthese";

vi.mock("@/lib/api", async (origine) => ({ ...(await origine<typeof api>()), reglages: vi.fn(), client: vi.fn() }));

const pret = calculateur({
  nom: "Prêt : essai",
  champs: [
    champ({ cle: "capital", libelle: "Montant emprunté", groupe: "Le prêt" }),
    champ({ cle: "taux_pct", libelle: "Taux", groupe: "Le prêt", groupement: false }),
    champ({ cle: "annee", libelle: "Année", genre: "entier", groupement: false }),
    champ({ cle: "ancien", libelle: "Logement ancien", genre: "booleen" }),
    champ({ cle: "assure", libelle: "Assuré", genre: "booleen", defaut: true }),
    champ({ cle: "vide", libelle: "Champ laissé vide" }),
  ],
});
const parametres = { capital: 300000, taux_pct: 3.5, annee: 2026, ancien: false, assure: false };
const resultat: api.Resultat = {
  calculateur: "essai", kpis: [{ libelle: "Mensualité", valeur: "1 500 €", sens: 0 }], lecture: [], tableau: null,
  tableaux: [{ titre: "Échéancier", colonnes: ["Année"], lignes: [["2026"]] }], comparaison: null, graphiques: [],
  hypotheses: ["Taux fixe."], avertissements: ["Pour le client.", "Pour le conseiller."], internes: ["Pour le conseiller."],
};
const feuille = () => document.querySelector("[data-synthese]");

beforeEach(() => {
  vi.stubGlobal("print", vi.fn());
  document.title = "Écran";
  vi.mocked(api.reglages).mockReset().mockResolvedValue({ fournisseur: "mistral", cle_posee: false, cles_posees: { mistral: false, anthropic: false }, cabinet: "Cabinet Exemple" });
  vi.mocked(api.client).mockReset().mockResolvedValue({ id: "a", nom: "BUFFETT", prenom: "Warren", champs: {} });
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

it("imprime le résultat, les données et le nom du client, sans les remarques du conseiller", async () => {
  render(<BoutonSynthese calculateur={pret} parametres={parametres} resultat={resultat} comparatif={null} client="a" />);
  expect(screen.getByText(/1 remarque de la partie « À vérifier » s'adresse à vous seul/)).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Synthèse PDF" }));
  await waitFor(() => expect(window.print).toHaveBeenCalledTimes(1));
  const texte = feuille()!.textContent!;
  for (const attendu of [
    "Cabinet Exemple", "Préparé pour Warren BUFFETT", "Mensualité1 500 €", "Montant emprunté300\u00a0000\u00a0€",
    "Taux3,5\u00a0%", "Année2026", "AssuréNon", "Taux fixe.", "Pour le client.",
  ]) expect(texte).toContain(attendu);
  for (const absent of ["Pour le conseiller", "Logement ancien", "Champ laissé vide", "Échéancier"]) expect(texte).not.toContain(absent);
  expect(document.title).toBe("Synthèse - Prêt essai - Warren BUFFETT");
  act(() => { window.dispatchEvent(new Event("afterprint")); });
  expect(feuille()).toBeNull();
  expect(document.title).toBe("Écran");
});

it("ajoute les tableaux détaillés à la demande, et se passe de client", async () => {
  render(<BoutonSynthese calculateur={pret} parametres={parametres} resultat={resultat} comparatif={null} client={null} />);
  await userEvent.click(screen.getByLabelText("Ajouter les tableaux détaillés"));
  await userEvent.click(screen.getByRole("button", { name: "Synthèse PDF" }));
  await waitFor(() => expect(feuille()?.textContent).toContain("Échéancier"));
  expect(feuille()!.textContent).not.toContain("Préparé pour");
  expect(api.client).not.toHaveBeenCalled();
});

it("n'imprime rien si la fiche ne se lit pas", async () => {
  vi.mocked(api.client).mockRejectedValue(new api.ErreurApi("Client introuvable", 404));
  render(<BoutonSynthese calculateur={pret} parametres={parametres} resultat={resultat} comparatif={null} client="a" />);
  await userEvent.click(screen.getByRole("button", { name: "Synthèse PDF" }));
  expect((await screen.findByRole("alert")).textContent).toContain("Client introuvable.");
  expect(window.print).not.toHaveBeenCalled();
});
