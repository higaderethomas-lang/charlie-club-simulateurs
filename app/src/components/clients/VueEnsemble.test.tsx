import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { FournisseurCatalogue } from "@/components/catalogue/FournisseurCatalogue";
import * as api from "@/lib/api";
import { departPour } from "@/lib/depart";
import { calculateur, champ } from "@/test/fabrique";
import { VueEnsemble } from "./VueEnsemble";

const push = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ push }), usePathname: () => "/clients/a/ensemble" }));
vi.mock("@/lib/api", async (origine) => ({
  ...(await origine<typeof api>()),
  catalogue: vi.fn(), calculer: vi.fn(), client: vi.fn(), toutPreremplir: vi.fn(), reglages: vi.fn(),
}));

const v = (valeur: number): api.ValeurPreremplie => ({ valeur, detail: null, note: null, alerte: null, champs: [], origine: "saisie", hypothese: null });
const rendu = (cle: string, valeur: string): api.Resultat => ({
  calculateur: cle, kpis: [{ libelle: "Total", valeur, sens: 0 }], lecture: [`Le total de ${cle}.`], tableau: null, tableaux: [],
  comparaison: null, graphiques: [], hypotheses: [], avertissements: [`Attention à ${cle}.`, "À revoir par le conseiller."], internes: ["À revoir par le conseiller."],
});

beforeEach(() => {
  vi.stubGlobal("print", vi.fn());
  vi.mocked(api.reglages).mockResolvedValue({ fournisseur: "mistral", cle_posee: false, cles_posees: { mistral: false, anthropic: false }, cabinet: "Cabinet Exemple" });
  vi.mocked(api.catalogue).mockResolvedValue([
    calculateur({ cle: "impot", nom: "Impôt", requis: [["revenu"]], champs: [champ({ cle: "revenu", libelle: "Revenu" })] }),
    calculateur({ cle: "deces", nom: "Prévoyance", requis: [["age"]], champs: [champ({ cle: "age", libelle: "Âge" })] }),
    calculateur({ cle: "credit", nom: "Crédit", requis: [["revenu"], ["capital"]], champs: [champ({ cle: "revenu" }), champ({ cle: "capital", libelle: "Montant emprunté" })] }),
    calculateur({ cle: "ifi", nom: "IFI", requis: [["revenu"]], champs: [champ({ cle: "revenu" })] }),
  ]);
  vi.mocked(api.client).mockResolvedValue({ id: "a", nom: "BUFFETT", prenom: "Warren", champs: {} });
  vi.mocked(api.toutPreremplir).mockResolvedValue({
    impot: { valeurs: { revenu: v(1000) } },
    deces: { valeurs: {}, objets: [{ libelle: "Client", valeurs: { age: v(60) } }, { libelle: "Conjoint", valeurs: { age: v(50) } }] },
    credit: { valeurs: { revenu: v(1000) } },
    ifi: { valeurs: { revenu: v(1000) } },
  });
  vi.mocked(api.calculer).mockReset().mockImplementation(async (cle, p) =>
    cle === "ifi" ? { calculateur: cle, refus: "Le patrimoine manque." } : rendu(cle, `${p.revenu ?? p.age} €`));
});
afterEach(() => { cleanup(); vi.unstubAllGlobals(); });

const ouvrir = () => render(<FournisseurCatalogue><VueEnsemble id="a" /></FournisseurCatalogue>);

it("lance tout ce qui est possible, par personne, et dit ce qui manque au reste", async () => {
  ouvrir();
  await screen.findByText("3 calculs faits avec sa fiche, sans rien ressaisir.");
  expect([screen.getByText("1000 €"), screen.getByText("60 €"), screen.getByText("50 €")]).toHaveLength(3);
  expect(screen.getByText("Il manque : Montant emprunté")).toBeTruthy();
  expect(screen.getByText("Le patrimoine manque.")).toBeTruthy();
});

it("ouvre le calculateur pour la bonne personne, et garde le client", async () => {
  ouvrir();
  await userEvent.click(await screen.findByRole("button", { name: "Ouvrir : Prévoyance, Conjoint" }));
  expect(push).toHaveBeenCalledWith("/calculateurs/deces");
  expect(departPour("deces")).toMatchObject({ objet: 1, lancer: true });
  expect(sessionStorage.getItem("client-choisi")).toBe("a");
});

it("mène à la liste des calculateurs avec ce client", async () => {
  ouvrir();
  await userEvent.click(await screen.findByRole("button", { name: "Ouvrir un autre calculateur" }));
  expect(push).toHaveBeenCalledWith("/");
  expect(sessionStorage.getItem("client-choisi")).toBe("a");
});
