import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { FournisseurCatalogue } from "@/components/catalogue/FournisseurCatalogue";
import * as api from "@/lib/api";
import { departPour } from "@/lib/depart";
import { calculateur, champ, champClient } from "@/test/fabrique";
import { EcranDossier } from "./Dossier";
import { EcranFrise } from "./Frise";
import { EcranPistes } from "./Pistes";
import { EcranPreparation } from "./Preparation";
import { EcranRendezVous } from "./RendezVous";

const push = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }), usePathname: () => "/clients/a/pistes" }));
vi.mock("@/lib/api", async (origine) => ({
  ...(await origine<typeof api>()),
  catalogue: vi.fn(), calculer: vi.fn(), client: vi.fn(), toutPreremplir: vi.fn(), reglages: vi.fn(),
  pistes: vi.fn(), frise: vi.fn(), preparation: vi.fn(), champsClient: vi.fn(),
}));

const PISTE: api.Piste = {
  cle: "per", theme: "Impôts", titre: "Utiliser le plafond", chiffre: "2 100 €", legende: "d'impôt en moins", constat: "Le plafond est libre.",
  suppose: ["Aucun versement."], questions: ["Avez-vous versé ?"], echeance: "2027-02-09", calculateur: "per", kpi: "", objet: null,
  ajouts: { versement: 7000 }, parametres: { revenu: 1000, versement: 7000 }, lancable: true, enjeu: 2100,
};
const friseA = (net: number): api.Frise => ({
  leviers: [
    { cle: "depart_client", libelle: "Départ", valeur: 67, minimum: 60, maximum: 72, pas: 1, unite: "ans", propose: true, aide: "" },
    { cle: "fin_etudes", libelle: "Fin des études", valeur: 23, minimum: 18, maximum: 28, pas: 1, unite: "ans", propose: true, aide: "" },
  ],
  evenements: [
    { date: "2027-05-01", titre: "Un seuil fiscal", detail: "Détail.", genre: "transmission", age: 61 },
    { date: "2028-05-01", titre: "La retraite", detail: "Détail.", genre: "retraite", age: 62 },
  ],
  annees: [2026, 2027, 2028], ages: [60, 61, 62], net: [100, 200, net], immobilier: [0, 0, 0], epargne: [100, 200, net], dettes: [0, 0, 0],
  revenus: [0, 0, 0], depenses: [0, 0, 0], lecture: ["La lecture."], hypotheses: ["Une hypothèse."], alertes: [],
});

beforeEach(() => {
  vi.stubGlobal("print", vi.fn());
  push.mockReset();
  vi.mocked(api.reglages).mockResolvedValue({ fournisseur: "mistral", cle_posee: false, cles_posees: { mistral: false, anthropic: false }, cabinet: "Cabinet Exemple" });
  vi.mocked(api.catalogue).mockResolvedValue([
    calculateur({ cle: "per", nom: "PER", requis: [["revenu"]], champs: [champ({ cle: "revenu" }), champ({ cle: "versement", libelle: "Versement" })] }),
    calculateur({ cle: "impot", nom: "Impôt", requis: [["revenu"]], champs: [champ({ cle: "revenu" })] }),
  ]);
  vi.mocked(api.client).mockResolvedValue({ id: "a", nom: "BUFFETT", prenom: "Warren", champs: {
    patrimoine_financier: { valeur: 50_000, statut: "saisie" }, patrimoine_immobilier: { valeur: 900_000, statut: "proposee" },
  } });
  vi.mocked(api.champsClient).mockResolvedValue([champClient({ cle: "patrimoine_financier", libelle: "Épargne" }), champClient({ cle: "patrimoine_immobilier", libelle: "Immeubles" })]);
  const revenu = { valeur: 1000, detail: null, note: null, alerte: null, champs: [], origine: "saisie", hypothese: null } as api.ValeurPreremplie;
  vi.mocked(api.toutPreremplir).mockResolvedValue({ per: { valeurs: { revenu } }, impot: { valeurs: { revenu } } });
  vi.mocked(api.pistes).mockResolvedValue([PISTE]);
  vi.mocked(api.frise).mockReset().mockImplementation(async (_, h) => friseA(h.depart_client ? 500 : 300));
  vi.mocked(api.preparation).mockResolvedValue({
    connus: 3, attendus: 5, a_valider: ["Immeubles"], pistes: [PISTE],
    questions: [{ theme: "Impôts", questions: ["Avez-vous versé ?"] }], documents: [{ nom: "Avis d'impôt", pourquoi: "Les parts" }],
  });
  vi.mocked(api.calculer).mockReset().mockImplementation(async (cle, p) => ({
    calculateur: cle, kpis: [{ libelle: "Total", valeur: `${p.versement ?? p.revenu} €`, sens: 0 }], lecture: [`Lecture de ${cle}.`], tableau: null, tableaux: [],
    comparaison: null, graphiques: [], hypotheses: [], avertissements: ["Pour le client.", "Pour le conseiller."], internes: ["Pour le conseiller."],
  }));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const ouvrir = (ecran: React.ReactNode) => render(<FournisseurCatalogue>{ecran}</FournisseurCatalogue>);
const feuille = () => document.querySelector("[data-synthese]")!.textContent!;

it("une piste ouvre son calcul, avec seulement ce qu'elle ajoute à la fiche", async () => {
  ouvrir(<EcranPistes id="a" />);
  await screen.findByText("Avant le 9 février 2027");
  await userEvent.click(screen.getByRole("button", { name: "Ouvrir le calcul : Utiliser le plafond" }));
  expect(departPour("per")).toMatchObject({ parametres: { versement: 7000 }, lancer: true });
  expect(push).toHaveBeenCalledWith("/calculateurs/per");
});

it("la frise recalcule au curseur et dit l'écart, puis revient au départ", async () => {
  ouvrir(<EcranFrise id="a" />);
  const curseur = await screen.findByRole("slider", { name: "Départ" });
  expect(screen.getByText("La lecture.")).toBeTruthy();
  // Un seuil fiscal reste dans la liste, sans numéro sur la courbe.
  expect(document.querySelectorAll("[data-repere]")).toHaveLength(1);
  fireEvent.keyDown(curseur, { key: "ArrowRight" });
  await screen.findByText(/200\s€ de plus qu'au départ\./);
  expect(vi.mocked(api.frise).mock.lastCall![1]).toEqual({ depart_client: 68 });
  await userEvent.click(screen.getByRole("button", { name: "Tout remettre" }));
  await screen.findByText("La lecture.");
});

it("une frise impossible dit ce qui manque", async () => {
  vi.mocked(api.frise).mockResolvedValue({ refus: "Il manque la date de naissance du client." });
  ouvrir(<EcranFrise id="a" />);
  await screen.findByText("Il manque la date de naissance du client.");
});

it("le mode rendez-vous montre les écrans cochés, sans les remarques du conseiller", async () => {
  ouvrir(<EcranRendezVous id="a" />);
  await userEvent.click(await screen.findByRole("checkbox", { name: "Votre patrimoine dans le temps" }));
  await userEvent.click(screen.getByRole("button", { name: "Montrer 2 écrans" }));
  const dialogue = screen.getByRole("dialog", { name: "Mode rendez-vous" });
  // Une valeur proposée par l'IA et pas encore validée ne se montre pas au client.
  expect(dialogue.textContent).toContain("50\u00a0000\u00a0€");
  expect(dialogue.textContent).not.toContain("900");
  fireEvent.keyDown(dialogue, { key: "ArrowRight" });
  await screen.findByText("7000 €");
  expect(dialogue.textContent).toContain("Pour le client.");
  expect(dialogue.textContent).not.toContain("Pour le conseiller.");
  fireEvent.keyDown(screen.getByRole("slider", { name: "Versement" }), { key: "ArrowRight" });
  await screen.findByText("Au départ : 7000 €");
  expect(vi.mocked(api.calculer).mock.lastCall![1]).toEqual({ revenu: 1000, versement: 7100 });
  act(() => { fireEvent.keyDown(dialogue, { key: "Escape" }); });
  expect(screen.queryByRole("dialog")).toBeNull();
  expect(document.querySelector("[inert]")).toBeNull();
});

it("le dossier réunit ce qui est coché, avec un sommaire", async () => {
  ouvrir(<EcranDossier id="a" />);
  await userEvent.click(await screen.findByRole("checkbox", { name: "Impôt" }));
  await userEvent.click(screen.getByRole("button", { name: "Créer le dossier" }));
  await waitFor(() => expect(window.print).toHaveBeenCalledTimes(1));
  expect([...document.querySelectorAll("[data-synthese] nav a")].map((a) => a.textContent)).toEqual([
    "1Votre situation", "2Votre frise de vie", "3Les points à étudier", "4PER", "5Impôt"]);
  expect(feuille()).toContain("Cabinet Exemple");
  expect(feuille()).toContain("Lecture de impot.");
  for (const absent of ["Pour le conseiller.", "Immeubles", "Avez-vous versé ?"]) expect(feuille()).not.toContain(absent);
});

it("le dossier dit quel calcul il n'a pas pu faire", async () => {
  vi.mocked(api.calculer).mockResolvedValue({ calculateur: "per", refus: "Non." });
  ouvrir(<EcranDossier id="a" />);
  await userEvent.click(await screen.findByRole("button", { name: "Créer le dossier" }));
  await screen.findByText("Absent du dossier, car le calcul n'a pas abouti : PER.");
});

it("la préparation s'imprime avec les questions, les documents et les pistes", async () => {
  ouvrir(<EcranPreparation id="a" />);
  await screen.findByText("La fiche contient 3 des 5 informations utiles pour ce client.");
  await userEvent.click(screen.getByRole("button", { name: "Imprimer ou enregistrer en PDF" }));
  await waitFor(() => expect(window.print).toHaveBeenCalled());
  for (const texte of ["Avez-vous versé ?", "Avis d'impôt", "Utiliser le plafond", "Feuille de travail du conseiller."]) expect(feuille()).toContain(texte);
});
