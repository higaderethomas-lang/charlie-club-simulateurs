import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, expect, it, vi } from "vitest";
import { FournisseurCatalogue } from "@/components/catalogue/FournisseurCatalogue";
import * as api from "@/lib/api";
import { departPour } from "@/lib/depart";
import { calculateur } from "@/test/fabrique";
import { EcranVerifications } from "./EcranVerifications";

const push = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));
vi.mock("@/lib/api", async (origine) => ({ ...(await origine<typeof api>()), catalogue: vi.fn(), verifications: vi.fn() }));
afterEach(cleanup);

it("compte les accords, explique les écarts et rouvre un exemple sans le client en cours", async () => {
  const exemple = (titre: string, obtenu: string, accord: boolean, note = ""): api.ExempleVerifie => ({
    calculateur: "ifi", titre, enonce: "Énoncé.", parametres: { patrimoine: 1 }, source: "Service-Public", url: "https://exemple.fr", annee: 2026, note,
    chiffres: [{ libelle: "IFI", publie: "100 €", obtenu, accord }],
  });
  vi.mocked(api.catalogue).mockResolvedValue([calculateur({ cle: "ifi", nom: "IFI" })]);
  vi.mocked(api.verifications).mockResolvedValue([exemple("Premier", "100 €", true), exemple("Second", "90 €", false, "La page arrondit.")]);
  sessionStorage.setItem("client-choisi", "a");
  render(<FournisseurCatalogue><EcranVerifications /></FournisseurCatalogue>);
  await screen.findByText(/1 exemples? sur 2/);
  expect(screen.getByText("La page arrondit.")).toBeTruthy();
  await userEvent.click(screen.getByRole("button", { name: "Ouvrir ce calcul : Premier" }));
  expect(push).toHaveBeenCalledWith("/calculateurs/ifi");
  expect(departPour("ifi")).toMatchObject({ parametres: { patrimoine: 1 }, lancer: true });
  expect(sessionStorage.getItem("client-choisi")).toBeNull();
});
