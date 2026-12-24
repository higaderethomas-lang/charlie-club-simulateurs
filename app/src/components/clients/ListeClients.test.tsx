import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import * as api from "@/lib/api";
import { ListeClients } from "./ListeClients";

const pousser = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: pousser }) }));
vi.mock("@/lib/api", async (origine) => ({
  ...(await origine<typeof api>()), clients: vi.fn(), enregistrerClient: vi.fn(), supprimerClient: vi.fn(),
  exemples: vi.fn(), ajouterExemple: vi.fn(),
}));

const ABIME = `${"0".repeat(32)}.json`;
beforeEach(() => { vi.resetAllMocks(); });
afterEach(cleanup);

it("montre chaque client, ses valeurs confirmées et celles à valider", async () => {
  vi.mocked(api.clients).mockResolvedValue({ illisibles: [], clients: [{
    id: "abc", nom: "BUFFETT", prenom: "Warren", champs: {
      date_naissance: { valeur: "1960-08-30", statut: "saisie" }, tmi: { valeur: "30", statut: "validee" }, dettes: { valeur: 5, statut: "proposee" },
    },
  }] });
  render(<ListeClients />);
  const lien = await screen.findByRole("link", { name: /Warren BUFFETT/ });
  expect(lien.getAttribute("href")).toBe("/clients/abc");
  expect(lien.textContent).toMatch(/\d+ ans/);
  expect(lien.textContent).toContain("2 valeurs confirmées");
  expect(lien.textContent).toContain("1 à valider");
});

it("explique à quoi sert une fiche, puis en crée une", async () => {
  vi.mocked(api.clients).mockResolvedValue({ clients: [], illisibles: [] });
  vi.mocked(api.enregistrerClient).mockResolvedValue({ id: "neuf", nom: "GRAHAM", prenom: "Benjamin", champs: {} });
  render(<ListeClients />);
  await screen.findByText(/remplit les calculateurs sans ressaisie/);
  await userEvent.click(screen.getByRole("button", { name: "Ajouter un client" }));
  await userEvent.type(screen.getByLabelText("Nom"), "GRAHAM{Enter}");
  expect(screen.getByRole("alert").textContent).toBe("Entrez le nom et le prénom.");
  await userEvent.type(screen.getByLabelText("Prénom"), "Benjamin{Enter}");
  expect(api.enregistrerClient).toHaveBeenCalledWith({ nom: "GRAHAM", prenom: "Benjamin", champs: {} });
  await waitFor(() => expect(pousser).toHaveBeenCalledWith("/clients/neuf"));
});

const WARREN = { cle: "warren-buffett", nom: "BUFFETT", prenom: "Warren" };

it.each(["vide", "remplie"])("ajoute un exemple fictif depuis une liste %s, jamais tout seul", async (liste) => {
  vi.mocked(api.clients).mockResolvedValue({ illisibles: [], clients: liste === "vide" ? [] : [{ id: "abc", nom: "GRAHAM", prenom: "Benjamin", champs: {} }] });
  vi.mocked(api.exemples).mockResolvedValue([WARREN]);
  vi.mocked(api.ajouterExemple).mockResolvedValue({ id: "neuf", nom: "BUFFETT", prenom: "Warren", champs: {} });
  render(<ListeClients />);
  await userEvent.click(await screen.findByRole("button", { name: "Ajouter un exemple" }));
  expect(screen.getByText(/Personnes fictives/)).toBeTruthy();
  const choix = await screen.findByRole("button", { name: "Warren BUFFETT" });
  expect(api.ajouterExemple).not.toHaveBeenCalled();
  await userEvent.click(choix);
  expect(api.ajouterExemple).toHaveBeenCalledWith("warren-buffett");
  await waitFor(() => expect(pousser).toHaveBeenCalledWith("/clients/neuf"));
});

it("dit pourquoi un exemple ne s'ajoute pas, et se ferme", async () => {
  vi.mocked(api.clients).mockResolvedValue({ clients: [], illisibles: [] });
  vi.mocked(api.exemples).mockResolvedValue([WARREN]);
  vi.mocked(api.ajouterExemple).mockRejectedValue(new api.ErreurApi("Le disque est plein", 500));
  render(<ListeClients />);
  await userEvent.click(await screen.findByRole("button", { name: "Ajouter un exemple" }));
  await userEvent.click(await screen.findByRole("button", { name: "Warren BUFFETT" }));
  expect((await screen.findByRole("alert")).textContent).toContain("Le disque est plein");
  await userEvent.click(screen.getByRole("button", { name: "Annuler" }));
  expect(screen.queryByText(/Personnes fictives/)).toBeNull();
  expect(screen.getByRole("button", { name: "Ajouter un exemple" })).toBeTruthy();
});

it("prévient quand le dossier des exemples est vide", async () => {
  vi.mocked(api.clients).mockResolvedValue({ clients: [], illisibles: [] });
  vi.mocked(api.exemples).mockResolvedValue([]);
  render(<ListeClients />);
  await userEvent.click(await screen.findByRole("button", { name: "Ajouter un exemple" }));
  expect(await screen.findByText(/Aucun exemple/)).toBeTruthy();
});

it("supprime une fiche abîmée après confirmation", async () => {
  vi.mocked(api.clients).mockResolvedValueOnce({ clients: [], illisibles: [ABIME, "copie.json"] }).mockResolvedValue({ clients: [], illisibles: [] });
  vi.mocked(api.supprimerClient).mockResolvedValue();
  render(<ListeClients />);
  await userEvent.click(await screen.findByRole("button", { name: `Supprimer le fichier ${ABIME}` }));
  expect(api.supprimerClient).not.toHaveBeenCalled();
  await userEvent.click(screen.getByRole("button", { name: "Supprimer la fiche" }));
  expect(api.supprimerClient).toHaveBeenCalledWith("0".repeat(32));
  await waitFor(() => expect(screen.queryByText("Fiches abîmées")).toBeNull());
});
