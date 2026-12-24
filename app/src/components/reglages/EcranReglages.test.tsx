import { cleanup, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import * as api from "@/lib/api";
import { EcranReglages } from "./EcranReglages";

vi.mock("@/lib/api", async (origine) => ({
  ...(await origine<typeof api>()), reglages: vi.fn(), enregistrerReglages: vi.fn(), supprimerCle: vi.fn(), nommerCabinet: vi.fn(),
}));

const etat = (fournisseur: api.Fournisseur, mistral: boolean, anthropic = false): api.Reglages => ({
  fournisseur, cle_posee: fournisseur === "mistral" ? mistral : anthropic, cles_posees: { mistral, anthropic }, cabinet: "",
});
const CLE = "cle-de-test-fictive";

beforeEach(() => { vi.resetAllMocks(); });
afterEach(cleanup);

it("enregistre une clé sans jamais l'afficher, puis la supprime", async () => {
  vi.mocked(api.reglages).mockResolvedValue(etat("mistral", false));
  vi.mocked(api.enregistrerReglages).mockResolvedValue(etat("mistral", true));
  vi.mocked(api.supprimerCle).mockResolvedValue(etat("mistral", false));
  const { container } = render(<EcranReglages />);
  const champ = await screen.findByLabelText<HTMLInputElement>("Votre clé");
  expect(champ.type).toBe("password");
  expect(screen.getByText(/écrite en clair/)).toBeTruthy();
  expect(screen.getByRole("link", { name: "console.mistral.ai" }).getAttribute("href")).toBe("https://console.mistral.ai");
  await userEvent.type(champ, `${CLE}{Enter}`);
  expect(api.enregistrerReglages).toHaveBeenCalledWith({ fournisseur: "mistral", cle: CLE });
  await screen.findByText("Clé enregistrée.");
  expect(champ.value).toBe("");
  expect(container.innerHTML).not.toContain(CLE);
  await userEvent.click(screen.getByRole("button", { name: "Supprimer la clé" }));
  await userEvent.click(screen.getByRole("button", { name: "Supprimer" }));
  expect(api.supprimerCle).toHaveBeenCalledWith("mistral");
  await waitFor(() => expect(screen.queryByRole("button", { name: "Supprimer la clé" })).toBeNull());
});

it("change d'IA sans envoyer de clé, et vide une clé en cours de frappe", async () => {
  vi.mocked(api.reglages).mockResolvedValue(etat("mistral", true));
  vi.mocked(api.enregistrerReglages).mockResolvedValue(etat("anthropic", true));
  render(<EcranReglages />);
  await userEvent.type(await screen.findByLabelText("Remplacer la clé"), CLE);
  await userEvent.click(screen.getByRole("radio", { name: /Anthropic/ }));
  expect(api.enregistrerReglages).toHaveBeenCalledWith({ fournisseur: "anthropic" });
  await screen.findByRole("heading", { name: "Clé Anthropic" });
  expect(screen.getByLabelText<HTMLInputElement>("Votre clé").value).toBe("");
});

it("garde la clé tapée et dit pourquoi elle est refusée", async () => {
  vi.mocked(api.reglages).mockResolvedValue(etat("mistral", false));
  vi.mocked(api.enregistrerReglages).mockRejectedValue(new api.ErreurApi("Clé mal copiée pour Mistral", 422));
  render(<EcranReglages />);
  const champ = await screen.findByLabelText<HTMLInputElement>("Votre clé");
  await userEvent.type(champ, `${CLE}{Enter}`);
  expect((await screen.findByRole("alert")).textContent).toBe("Clé mal copiée pour Mistral.");
  expect(champ.value).toBe(CLE);
});

it("enregistre le nom du cabinet", async () => {
  vi.mocked(api.reglages).mockResolvedValue(etat("mistral", false));
  vi.mocked(api.nommerCabinet).mockResolvedValue({ ...etat("mistral", false), cabinet: "Cabinet Exemple" });
  render(<EcranReglages />);
  await userEvent.type(await screen.findByLabelText("Nom du cabinet"), "Cabinet Exemple {Enter}");
  expect(api.nommerCabinet).toHaveBeenCalledWith("Cabinet Exemple ");
  await screen.findByText("Nom enregistré.");
  expect(screen.getByLabelText<HTMLInputElement>("Nom du cabinet").value).toBe("Cabinet Exemple");
});
