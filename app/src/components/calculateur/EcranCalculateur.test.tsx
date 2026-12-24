import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { FournisseurCatalogue } from "@/components/catalogue/FournisseurCatalogue";
import * as api from "@/lib/api";
import { preparerDepart } from "@/lib/depart";
import { calculateur, champ } from "@/test/fabrique";
import { EcranCalculateur } from "./EcranCalculateur";

vi.mock("@/lib/api", async (origine) => ({
  ...(await origine<typeof api>()),
  catalogue: vi.fn(), calculer: vi.fn(), clients: vi.fn(async () => ({ clients: [], illisibles: [] })),
}));

const credit = calculateur({
  cle: "credit",
  nom: "Crédit",
  exemple: "Emprunt de 300 000 € sur 25 ans",
  champs: [
    champ({ cle: "capital", libelle: "Montant emprunté" }),
    champ({ cle: "duree", libelle: "Durée", genre: "entier", defaut: 25, groupement: false }),
  ],
});

const resultat = (valeur: string): api.Resultat => ({
  calculateur: "credit", kpis: [{ libelle: "Mensualité", valeur, sens: 0 }], lecture: [], tableau: null, tableaux: [],
  comparaison: null, graphiques: [], hypotheses: [], avertissements: [], internes: [],
});

/** Une réponse qu'on libère quand on veut. */
function promesse<T>() {
  let tenir!: (v: T) => void;
  const attente = new Promise<T>((ok) => { tenir = ok; });
  return { attente, tenir };
}

async function ouvrir() {
  render(<FournisseurCatalogue><EcranCalculateur cle="credit" /></FournisseurCatalogue>);
  return screen.findByLabelText<HTMLInputElement>("Montant emprunté");
}

/** Le montant se lit deux fois : dans le résultat et dans la barre du bas. */
const montant = (valeur: string) => waitFor(() => expect(screen.getAllByText(valeur).length).toBeGreaterThan(0));

beforeEach(() => {
  vi.mocked(api.catalogue).mockReset().mockResolvedValue([credit]);
  vi.mocked(api.calculer).mockReset().mockResolvedValue(resultat("1 500 €"));
});
afterEach(cleanup);

describe("EcranCalculateur", () => {
  it("calcule avec la touche Entrée et annonce le résultat", async () => {
    const capital = await ouvrir();
    expect(screen.getByText(/Emprunt de 300 000 € sur 25 ans/)).toBeTruthy();
    await userEvent.type(capital, "300 000{Enter}");
    await montant("1 500 €");
    expect(vi.mocked(api.calculer).mock.calls[0].slice(0, 2)).toEqual(["credit", { capital: 300000, duree: 25 }]);
    expect(screen.getByRole("status").textContent).toBe("Résultat : Mensualité, 1 500 €");
  });

  it("montre l'attente", async () => {
    const { attente, tenir } = promesse<api.Sortie>();
    vi.mocked(api.calculer).mockReturnValue(attente);
    await ouvrir();
    await userEvent.click(screen.getByRole("button", { name: "Calculer" }));
    expect(screen.getByRole("button", { name: "Calcul en cours" })).toBeTruthy();
    expect(screen.getByRole("status").textContent).toBe("Calcul en cours");
    tenir(resultat("1 500 €"));
    await screen.findByRole("button", { name: "Calculer" });
  });

  it("n'envoie rien tant qu'un champ est illisible", async () => {
    const capital = await ouvrir();
    await userEvent.type(capital, "beaucoup{Enter}");
    expect(api.calculer).not.toHaveBeenCalled();
    expect(document.activeElement).toBe(capital);
    expect(screen.getByText(/Entrez un nombre/)).toBeTruthy();
  });

  it("met le résultat à jour pendant la frappe, sans relancer à la main", async () => {
    vi.mocked(api.calculer).mockResolvedValueOnce(resultat("1 500 €")).mockResolvedValueOnce(resultat("15 000 €"));
    const capital = await ouvrir();
    await userEvent.type(capital, "10");
    await new Promise((ok) => setTimeout(ok, 600));
    // Rien ne part avant le premier « Calculer ».
    expect(api.calculer).not.toHaveBeenCalled();
    await userEvent.type(capital, "0{Enter}");
    await montant("1 500 €");
    await userEvent.type(capital, "00");
    expect(screen.queryByRole("button", { name: "Synthèse PDF" })).toBeNull();
    await montant("15 000 €");
    // Deux frappes, un seul calcul.
    expect(vi.mocked(api.calculer).mock.calls.map((c) => c[1].capital)).toEqual([100, 10000]);
    expect(screen.queryByText(/ne correspond plus/)).toBeNull();
    expect(screen.getByRole("button", { name: "Synthèse PDF" })).toBeTruthy();
  });

  it("garde le dernier résultat quand les nouvelles réponses sont refusées, et dit pourquoi", async () => {
    vi.mocked(api.calculer).mockResolvedValueOnce(resultat("1 500 €")).mockResolvedValueOnce({ calculateur: "credit", refus: "Le montant est trop faible." });
    const capital = await ouvrir();
    await userEvent.type(capital, "100{Enter}");
    await montant("1 500 €");
    await userEvent.type(capital, "{Backspace}");
    await screen.findByText(/ne correspond plus.*Le montant est trop faible/);
    expect(screen.getAllByText("1 500 €").length).toBeGreaterThan(0);
    await userEvent.type(capital, "0");
    expect(screen.queryByText(/ne correspond plus/)).toBeNull();
  });

  it("compare un scénario gardé avec celui à l'écran", async () => {
    vi.mocked(api.calculer).mockResolvedValueOnce(resultat("1 500 €")).mockResolvedValueOnce(resultat("1 200 €"));
    const capital = await ouvrir();
    await userEvent.type(capital, "100{Enter}");
    await montant("1 500 €");
    await userEvent.click(screen.getByRole("button", { name: "Garder pour comparer" }));
    expect(screen.getByText(/Changez une réponse/)).toBeTruthy();
    await userEvent.type(capital, "0");
    const tableau = await screen.findByRole("table", { name: "Vos scénarios" });
    expect(tableau.textContent).toContain("-300\u00a0€");
    expect(screen.getByText("Montant emprunté : 100 €")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Retirer le scénario 1" }));
    expect(screen.queryByRole("table", { name: "Vos scénarios" })).toBeNull();
  });

  it("calcule avec le défaut remis à l'écran quand on valide un champ vidé", async () => {
    const capital = await ouvrir();
    await userEvent.type(capital, "100");
    const duree = screen.getByLabelText<HTMLInputElement>("Durée");
    await userEvent.clear(duree);
    await userEvent.type(duree, "{Enter}");
    await montant("1 500 €");
    expect(vi.mocked(api.calculer).mock.calls[0][1]).toEqual({ capital: 100, duree: 25 });
    expect(duree.value).toBe("25");
  });

  it("ne remplace jamais un résultat par une réponse plus ancienne", async () => {
    const lente = promesse<api.Sortie>();
    vi.mocked(api.calculer).mockReturnValueOnce(lente.attente).mockResolvedValueOnce(resultat("2 000 €"));
    const capital = await ouvrir();
    await userEvent.type(capital, "100{Enter}");
    await userEvent.type(capital, "0{Enter}");
    await montant("2 000 €");
    lente.tenir(resultat("1 500 €"));
    await lente.attente;
    await new Promise((ok) => setTimeout(ok));
    expect(screen.queryByText("1 500 €")).toBeNull();
    expect(screen.getAllByText("2 000 €")).toHaveLength(2);
  });

  it("réinitialise les champs et retire le résultat", async () => {
    const capital = await ouvrir();
    const duree = screen.getByLabelText<HTMLInputElement>("Durée");
    await userEvent.clear(duree);
    await userEvent.type(capital, "100{Enter}");
    await montant("1 500 €");
    await userEvent.click(screen.getByRole("button", { name: "Réinitialiser" }));
    const lire = (nom: string) => screen.getByLabelText<HTMLInputElement>(nom).value;
    expect([lire("Montant emprunté"), lire("Durée")]).toEqual(["", "25"]);
    expect(screen.queryByText("1 500 €")).toBeNull();
  });

  it("s'ouvre rempli et calculé quand on vient d'une phrase, une seule fois", async () => {
    preparerDepart({ cle: "credit", parametres: { capital: 200000, inconnu: 1 }, lancer: true });
    const capital = await ouvrir();
    await montant("1 500 €");
    expect(capital.value).toBe("200\u00a0000");
    expect(vi.mocked(api.calculer).mock.calls.map((c) => c[1])).toEqual([{ capital: 200000, duree: 25 }]);
    // Rien ne laisse croire que ces réponses datent d'un autre client.
    expect(screen.queryByText(/tapées avant ce changement/)).toBeNull();
    cleanup();
    expect((await ouvrir()).value).toBe("");
  });

  it("explique comment relancer l'outil, puis réessaie", async () => {
    vi.mocked(api.calculer).mockRejectedValueOnce(new api.ErreurApi("Le moteur de calcul ne répond pas.", null));
    const capital = await ouvrir();
    await userEvent.type(capital, "100{Enter}");
    await screen.findByText(/Relancez l'outil/);
    await userEvent.click(screen.getByRole("button", { name: "Réessayer" }));
    await montant("1 500 €");
  });

  it("dit quand le calculateur n'existe pas", async () => {
    vi.mocked(api.catalogue).mockResolvedValue([]);
    render(<FournisseurCatalogue><EcranCalculateur cle="credit" /></FournisseurCatalogue>);
    await waitFor(() => expect(screen.getByText("Ce calculateur n'existe pas.")).toBeTruthy());
  });
});
