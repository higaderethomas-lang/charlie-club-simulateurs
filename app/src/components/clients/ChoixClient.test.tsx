import { act, cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { EcranCalculateur } from "@/components/calculateur/EcranCalculateur";
import { FournisseurCatalogue } from "@/components/catalogue/FournisseurCatalogue";
import * as api from "@/lib/api";
import { choisirClient } from "@/lib/client-choisi";
import { calculateur, champ, promesse } from "@/test/fabrique";

vi.mock("@/lib/api", async (origine) => ({
  ...(await origine<typeof api>()), catalogue: vi.fn(), calculer: vi.fn(), clients: vi.fn(), preremplissage: vi.fn(),
}));

const fiche = (id: string, prenom: string, nom: string): api.FicheV1 => ({ id, nom, prenom, champs: {} });
const v = (valeur: api.Scalaire, reste: Partial<api.ValeurPreremplie> = {}): api.ValeurPreremplie => ({
  valeur, detail: null, note: null, alerte: null, champs: [], origine: "avis.pdf, page 1", hypothese: null, ...reste,
});
const WARREN = "Warren BUFFETT";
const CHARLIE = "Charlie MUNGER";

async function ouvrir() {
  render(<FournisseurCatalogue><EcranCalculateur cle="impot" /></FournisseurCatalogue>);
  await screen.findByRole("option", { name: WARREN });
}
const choisir = (nom: string) => userEvent.selectOptions(screen.getByLabelText("Client"), nom);
/** Le bouton qui rouvre une réponse de la fiche. Absent quand la question est posée en grand. */
const modifier = (nom: string) => screen.queryByRole("button", { name: `Modifier : ${nom}` });
/** La réponse à l'écran, dans son champ ou dans le récapitulatif de la fiche. */
function lire(nom: string) {
  const ligne = modifier(nom)?.closest("li")?.querySelector("p span")?.textContent;
  return (ligne?.replace(/\s*€$/, "") ?? screen.getByLabelText<HTMLInputElement>(nom).value).replace(/\s/g, " ");
}

beforeEach(() => {
  vi.resetAllMocks();
  choisirClient(null);
  vi.mocked(api.catalogue).mockResolvedValue([calculateur({ cle: "impot", champs: [
    champ({ cle: "revenu", libelle: "Revenu" }), champ({ cle: "parts", libelle: "Parts", defaut: 1, groupement: false }),
  ] })]);
  vi.mocked(api.clients).mockResolvedValue({ clients: [fiche("w", "Warren", "BUFFETT"), fiche("c", "Charlie", "MUNGER")], illisibles: [] });
  vi.mocked(api.preremplissage).mockImplementation(async (id): Promise<api.Preremplissage> => id === "w"
    ? { valeurs: { revenu: v(120000, { hypothese: "revenus stables", alerte: "à corriger" }), parts: v(2.5) }, non_repris: { age: "date absente" } }
    : { valeurs: { revenu: v(80000) } });
});
afterEach(cleanup);

it("choisir un client préremplit les champs et montre leur source", async () => {
  await ouvrir();
  expect(api.preremplissage).not.toHaveBeenCalled();
  await choisir(WARREN);
  await waitFor(() => expect(lire("Revenu")).toBe("120 000"));
  expect(lire("Parts")).toBe("2,5");
  expect(screen.getAllByText("Source : avis.pdf, page 1")).toHaveLength(2);
  expect(screen.getByText("Hypothèse : revenus stables")).toBeTruthy();
  expect(screen.getByText("À corriger.")).toBeTruthy();
  expect(screen.getByText(/date absente/)).toBeTruthy();
  expect(sessionStorage.getItem("client-choisi")).toBe("w");
});

it("un champ prérempli reste modifiable", async () => {
  await ouvrir();
  await choisir(WARREN);
  await waitFor(() => expect(lire("Revenu")).toBe("120 000"));
  expect(screen.queryByLabelText("Revenu")).toBeNull();
  await userEvent.click(modifier("Revenu")!);
  expect(document.activeElement).toBe(screen.getByLabelText("Revenu"));
  // Passer dans le champ sans rien changer garde l'origine.
  await userEvent.tab();
  expect(screen.getAllByText("Source : avis.pdf, page 1")).toHaveLength(2);
  await userEvent.type(screen.getByLabelText("Revenu"), "0");
  expect(screen.getAllByText("Source : avis.pdf, page 1")).toHaveLength(1);
  await userEvent.tab();
  expect(lire("Revenu")).toBe("1 200 000");
});

it("changer de client garde une valeur tapée et prévient, la retirer rend le formulaire de départ", async () => {
  await ouvrir();
  await userEvent.type(screen.getByLabelText("Revenu"), "50000");
  await choisir(WARREN);
  await waitFor(() => expect(lire("Parts")).toBe("2,5"));
  expect(lire("Revenu")).toBe("50 000");
  expect(screen.getByRole("alert").textContent).toContain("La fiche donne une autre valeur pour : Revenu.");
  await userEvent.click(screen.getByRole("button", { name: "Remplacer par la fiche" }));
  expect(lire("Revenu")).toBe("120 000");
  await choisir(CHARLIE);
  await waitFor(() => expect(lire("Revenu")).toBe("80 000"));
  expect(lire("Parts")).toBe("1");
  await choisir("Aucun client");
  await waitFor(() => expect(lire("Revenu")).toBe(""));
});

it("ignore la fiche d'un client quitté avant sa réponse", async () => {
  await ouvrir();
  const lente = promesse<api.Preremplissage>();
  vi.mocked(api.preremplissage).mockReturnValueOnce(lente.attente);
  await choisir(WARREN);
  await choisir(CHARLIE);
  await waitFor(() => expect(lire("Revenu")).toBe("80 000"));
  await act(async () => lente.tenir({ valeurs: { revenu: v(120000) } }));
  expect(lire("Revenu")).toBe("80 000");
});

it("fait choisir la personne quand la fiche en propose plusieurs", async () => {
  vi.mocked(api.preremplissage).mockResolvedValue({ valeurs: {}, objet_libelle: "Personne assurée", objets: [
    { libelle: "Client", valeurs: { revenu: v(120000) } }, { libelle: "Conjoint", valeurs: { revenu: v(30000) } },
  ] });
  await ouvrir();
  await choisir(WARREN);
  const personne = await screen.findByLabelText("Personne assurée");
  expect(lire("Revenu")).toBe("");
  await userEvent.selectOptions(personne, "Conjoint");
  await waitFor(() => expect(lire("Revenu")).toBe("30 000"));
});

it("dit ce qui manque à la personne choisie, sans garder la question du choix", async () => {
  vi.mocked(api.preremplissage).mockResolvedValue({ objet_libelle: "Personne assurée",
    non_repris: { revenu: "deux personnes : choisissez" }, objets: [
      { libelle: "Client", valeurs: { revenu: v(120000) } },
      { libelle: "Conjoint", valeurs: { revenu: v(30000) }, non_repris: { parts: "chacun a son avis" } },
    ] });
  await ouvrir();
  await choisir(WARREN);
  const personne = await screen.findByLabelText("Personne assurée");
  expect(screen.getByText(/deux personnes/)).toBeTruthy();
  expect(screen.queryByText(/chacun a son avis/)).toBeNull();
  await userEvent.selectOptions(personne, "Conjoint");
  await waitFor(() => expect(screen.getByText(/chacun a son avis/)).toBeTruthy());
  // Une valeur retouchée ne fait pas revenir la question.
  await userEvent.click(modifier("Revenu")!);
  await userEvent.type(screen.getByLabelText("Revenu"), "0");
  expect(screen.queryByText(/deux personnes/)).toBeNull();
});

it("oublie un client qui n'existe plus", async () => {
  choisirClient("disparu");
  vi.mocked(api.preremplissage).mockRejectedValue(new api.ErreurApi("Client introuvable", 404));
  await ouvrir();
  await waitFor(() => expect(sessionStorage.getItem("client-choisi")).toBeNull());
  await waitFor(() => expect(screen.queryByRole("alert")).toBeNull());
});

const resultat: api.Resultat = {
  calculateur: "impot", kpis: [{ libelle: "Impôt", valeur: "1 500 €", sens: 0 }], lecture: [], tableau: null, tableaux: [],
  comparaison: null, graphiques: [], hypotheses: [], avertissements: [], internes: [],
};
const calculer = () => userEvent.click(screen.getByRole("button", { name: /^Calcul/ }));

it.each([CHARLIE, "Aucun client"])("retire le résultat du client quitté pour %s, même à paramètres identiques", async (suivant) => {
  vi.mocked(api.preremplissage).mockResolvedValue({});
  vi.mocked(api.calculer).mockResolvedValue(resultat);
  await ouvrir();
  await choisir(WARREN);
  await userEvent.type(screen.getByLabelText("Revenu"), "100");
  await calculer();
  expect((await screen.findAllByText("1 500 €")).length).toBeGreaterThan(0);
  await choisir(suivant);
  expect(lire("Revenu")).toBe("100");
  expect(screen.queryByText("1 500 €")).toBeNull();
});

it("abandonne le calcul en cours du client quitté", async () => {
  vi.mocked(api.preremplissage).mockResolvedValue({});
  const lent = promesse<api.Sortie>();
  vi.mocked(api.calculer).mockReturnValue(lent.attente);
  await ouvrir();
  await choisir(WARREN);
  await calculer();
  await choisir(CHARLIE);
  expect(vi.mocked(api.calculer).mock.calls[0][2]?.aborted).toBe(true);
  expect(screen.getByRole("button", { name: "Calculer" })).toBeTruthy();
  await act(async () => lent.tenir(resultat));
  expect(screen.queryByText("1 500 €")).toBeNull();
});

it("une valeur venue de la fiche part avec le client, même modifiée ensuite", async () => {
  await ouvrir();
  await choisir(WARREN);
  await waitFor(() => expect(lire("Revenu")).toBe("120 000"));
  await userEvent.click(modifier("Revenu")!);
  await userEvent.type(screen.getByLabelText("Revenu"), "0");
  await userEvent.tab();
  await choisir("Aucun client");
  await waitFor(() => expect(lire("Revenu")).toBe(""));
  expect(screen.queryByText(/Effacer ces valeurs/)).toBeNull();
});

it("nomme les valeurs tapées gardées au changement de client, et propose de les effacer", async () => {
  vi.mocked(api.preremplissage).mockResolvedValue({});
  await ouvrir();
  await userEvent.type(screen.getByLabelText("Revenu"), "50000");
  await choisir(WARREN);
  expect((await screen.findByRole("alert")).textContent).toContain("Revenu");
  expect(lire("Revenu")).toBe("50 000");
  await userEvent.click(screen.getByRole("button", { name: "Effacer ces valeurs" }));
  expect(lire("Revenu")).toBe("");
  expect(screen.queryByRole("alert")).toBeNull();
});

it("montre d'emblée la marche à suivre pour un veuf avec enfant à charge", async () => {
  vi.mocked(api.catalogue).mockResolvedValue([calculateur({ cle: "impot", champs: [
    champ({ cle: "situation", libelle: "Situation", genre: "choix", choix: ["celibataire", "couple"] }),
  ] })]);
  vi.mocked(api.preremplissage).mockResolvedValue({ non_repris: { situation: "veuvage : le quotient dépend des enfants à charge, la situation se choisit à la main" } });
  await ouvrir();
  await choisir(WARREN);
  expect((await screen.findByRole("alert")).textContent!.replace(/\s/g, " ")).toContain("Veuf avec enfant à charge : choisissez « Célibataire, séparé ou divorcé »");
  await choisir("Aucun client");
  expect(screen.queryByRole("alert")).toBeNull();
});

it.each(["reçu", "en cours"])("changer de personne retire le résultat %s et les valeurs de la précédente, même retouchées", async (etat) => {
  vi.mocked(api.preremplissage).mockResolvedValue({ valeurs: { parts: v(2) }, objet_libelle: "Personne assurée", objets: [
    { libelle: "Client", valeurs: { revenu: v(120000) } }, { libelle: "Conjoint", valeurs: {} },
  ] });
  const lent = promesse<api.Sortie>();
  vi.mocked(api.calculer).mockReturnValue(lent.attente);
  await ouvrir();
  await choisir(WARREN);
  await userEvent.selectOptions(await screen.findByLabelText("Personne assurée"), "Client");
  await userEvent.click(modifier("Revenu")!);
  await userEvent.type(screen.getByLabelText("Revenu"), "0");
  await calculer();
  if (etat === "reçu") {
    await act(async () => lent.tenir(resultat));
    expect((await screen.findAllByText("1 500 €")).length).toBeGreaterThan(0);
  }
  await userEvent.selectOptions(screen.getByLabelText("Personne assurée"), "Conjoint");
  await act(async () => lent.tenir(resultat));
  expect(vi.mocked(api.calculer).mock.calls[0][2]?.aborted).toBe(true);
  expect(screen.queryByText("1 500 €")).toBeNull();
  expect(lire("Revenu")).toBe("");
  // La valeur commune aux deux personnes reste reprise de la fiche.
  expect(lire("Parts")).toBe("2");
});

it("replie de nouveau les réponses de la fiche après une remise à zéro ou un changement de client", async () => {
  await ouvrir();
  await choisir(WARREN);
  await waitFor(() => expect(modifier("Revenu")).toBeTruthy());
  await userEvent.click(screen.getByRole("button", { name: "Tout modifier" }));
  expect([modifier("Revenu"), modifier("Parts")]).toEqual([null, null]);
  await userEvent.click(screen.getByRole("button", { name: "Réinitialiser" }));
  expect(modifier("Revenu")).toBeTruthy();
  await userEvent.click(modifier("Revenu")!);
  await choisir(CHARLIE);
  await waitFor(() => expect(modifier("Revenu")).toBeTruthy());
  // Une valeur proposée par l'outil n'est pas une réponse du client : la question reste posée.
  expect(modifier("Parts")).toBeNull();
  expect(screen.getByLabelText("Parts")).toBeTruthy();
});

it("envoie au calcul les réponses repliées", async () => {
  vi.mocked(api.calculer).mockResolvedValue(resultat);
  await ouvrir();
  await choisir(WARREN);
  await screen.findByText("La fiche répond à toutes les questions. Vous pouvez calculer.");
  await calculer();
  expect((await screen.findAllByText("1 500 €")).length).toBeGreaterThan(0);
  expect(vi.mocked(api.calculer).mock.calls[0][1]).toEqual({ revenu: 120000, parts: 2.5 });
});
