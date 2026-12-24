import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import * as api from "@/lib/api";
import { calculateur, champ } from "@/test/fabrique";
import { departPour } from "@/lib/depart";
import { FournisseurCatalogue } from "./FournisseurCatalogue";
import { ListeCalculateurs } from "./ListeCalculateurs";

vi.mock("@/lib/api", async (origine) => ({ ...(await origine<typeof api>()), catalogue: vi.fn(), comprendre: vi.fn() }));
const push = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }) }));

const rien: api.Compris = { calculateur: null, parametres: {}, lancable: false, manquants: [], remarque: null, candidats: [] };
const ouvrir = () => render(<FournisseurCatalogue><ListeCalculateurs /></FournisseurCatalogue>);

beforeEach(() => {
  push.mockReset();
  vi.mocked(api.comprendre).mockReset().mockResolvedValue(rien);
  vi.mocked(api.catalogue).mockReset().mockResolvedValue([
    calculateur({ cle: "ifi", nom: "Diagnostic IFI", famille: "Impôts", champs: [champ({ cle: "patrimoine", libelle: "Patrimoine net" }), champ({ cle: "dettes", libelle: "Dettes" })] }),
    calculateur({ cle: "demembrement", nom: "Démembrement", famille: "Transmission" }),
  ]);
});
afterEach(cleanup);

it("range les calculateurs par famille et mène à chacun", async () => {
  ouvrir();
  const lien = await screen.findByRole("link", { name: /Diagnostic IFI/ });
  expect(lien.getAttribute("href")).toBe("/calculateurs/ifi");
  expect(screen.getAllByRole("heading", { level: 2 }).map((h) => h.textContent)).toEqual(["Impôts", "Transmission"]);
});

it("filtre pendant la frappe, et propose de vider une recherche sans résultat", async () => {
  ouvrir();
  const recherche = await screen.findByRole("searchbox", { name: /Rechercher un calculateur/ });
  await userEvent.type(recherche, "demem");
  expect(screen.getAllByRole("link")).toHaveLength(1);
  await userEvent.type(recherche, "zzz");
  expect(screen.queryAllByRole("link")).toHaveLength(0);
  await userEvent.click(screen.getByRole("button", { name: "Effacer la recherche" }));
  expect(screen.getAllByRole("link")).toHaveLength(2);
});

it("explique comment relancer l'outil quand l'API est arrêtée", async () => {
  vi.mocked(api.catalogue).mockRejectedValueOnce(new api.ErreurApi("Le moteur de calcul ne répond pas.", null));
  ouvrir();
  await screen.findByText(/Relancez l'outil/);
  await userEvent.click(screen.getByRole("button", { name: "Réessayer" }));
  await screen.findByRole("link", { name: /Diagnostic IFI/ });
});

it("comprend une phrase, montre ce qu'elle a lu et ouvre le calculateur rempli", async () => {
  vi.mocked(api.comprendre).mockResolvedValue({ ...rien, calculateur: "ifi", parametres: { patrimoine: 2500000 }, manquants: ["dettes"] });
  ouvrir();
  await userEvent.type(await screen.findByRole("searchbox"), "ifi sur 2,5 millions");
  await screen.findByText(/Patrimoine net : 2.500.000.€/);
  expect(screen.getByText("À compléter : Dettes")).toBeTruthy();
  // Une phrase ne contient pas les mots d'une carte : ce n'est pas une recherche ratée.
  expect(screen.queryByText(/Aucun calculateur/)).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Compléter" }));
  expect(push).toHaveBeenCalledWith("/calculateurs/ifi");
  expect(departPour("ifi")).toMatchObject({ parametres: { patrimoine: 2500000 }, lancer: false });
});

it("propose un choix quand la phrase hésite, et n'interroge pas pour un seul mot", async () => {
  vi.mocked(api.comprendre).mockResolvedValue({ ...rien, candidats: [{ ...rien, calculateur: "ifi" }, { ...rien, calculateur: "demembrement" }] });
  ouvrir();
  const recherche = await screen.findByRole("searchbox");
  await userEvent.type(recherche, "patrimoine");
  await new Promise((ok) => setTimeout(ok, 350));
  expect(api.comprendre).not.toHaveBeenCalled();
  await userEvent.type(recherche, " immobilier");
  await screen.findByText("Plusieurs calculateurs peuvent répondre :");
  expect(screen.getAllByRole("button", { name: "Compléter" })).toHaveLength(2);
});
