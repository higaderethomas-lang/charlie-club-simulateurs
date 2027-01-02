import { cleanup, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import * as api from "@/lib/api";
import { champClient, document as lu, promesse } from "@/test/fabrique";
import { EcranClient } from "./Fiche";

const pousser = vi.hoisted(() => vi.fn());
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: pousser }), usePathname: () => "/clients/a" }));
vi.mock("@/lib/api", async (origine) => ({
  ...(await origine<typeof api>()),
  client: vi.fn(), champsClient: vi.fn(), enregistrerClient: vi.fn(), supprimerClient: vi.fn(), deposerDocument: vi.fn(), choixDuDetail: vi.fn(), lireLeDetail: vi.fn(), reglages: vi.fn(),
}));

const CHAMPS = [
  champClient({ cle: "date_naissance", libelle: "Date de naissance", genre: "date", groupe: "Identité" }),
  champClient({ cle: "revenu_salaires", libelle: "Salaires" }),
  champClient({ cle: "revenu_pensions", libelle: "Pensions" }),
  champClient({ cle: "dettes", libelle: "Dettes", alimente: false, groupe: "Patrimoine" }),
];
const DETAIL: api.ChoixDuDetail = {
  objectifs: { impots: "Payer moins d'impôt", transmettre: "Transmettre" },
  genres: [{
    cle: "credit", nom: "Crédit", pluriel: "Crédits", ajouter: "Ajouter un crédit", titre: "objet", essentiel: "capital",
    champs: [
      champClient({ cle: "objet", libelle: "Objet", genre: "choix", choix: [{ valeur: "Autre", libelle: "Autre" }], groupe: "" }),
      champClient({ cle: "capital", libelle: "Capital restant dû", groupe: "" }),
      champClient({ cle: "fin", libelle: "Dernière échéance", genre: "date", groupe: "" }),
    ],
  }],
};
const REGLAGES: api.Reglages = { fournisseur: "mistral", cle_posee: true, cles_posees: { mistral: true, anthropic: false }, cabinet: "" };
const proposee = (valeur: number, source = "avis.pdf, page 1"): api.ValeurFiche => ({ valeur, statut: "proposee", source });
const saisie = (valeur: number): api.ValeurFiche => ({ valeur, statut: "saisie" });

// Un serveur de poche : comme l'API, il remplace toute la fiche à chaque enregistrement.
let serveur: api.FicheV1;
const perimee = () => new api.ErreurApi("La fiche a été modifiée entre-temps", 409);
/** Un changement venu d'ailleurs : un autre onglet, ou la fin d'une lecture. */
const ailleurs = (champs: api.FicheV1["champs"]) => {
  serveur = { ...serveur, champs: { ...serveur.champs, ...champs }, revision: serveur.revision! + 1 };
};
const lecture = (valeurs: Record<string, api.ValeurFiche>, reste: Partial<api.DocumentLu["lecture"]> = {}) => async () => {
  const conflits: api.DocumentLu["conflits"] = [];
  for (const [cle, v] of Object.entries(valeurs)) {
    const actuelle = serveur.champs[cle];
    if (actuelle && actuelle.valeur !== v.valeur) conflits.push({ cle, libelle: cle, actuelle, proposee: v });
    if (!actuelle || actuelle.statut === "proposee") ailleurs({ [cle]: { ...v, extrait: reste.extraits?.[cle] } });
  }
  return { lecture: lu({ valeurs, ...reste }), fiche: serveur, conflits };
};

async function ouvrir(champs: api.FicheV1["champs"] = {}) {
  serveur = { id: "abc", nom: "BUFFETT", prenom: "Warren", champs, revision: 1 };
  render(<EcranClient id="abc" />);
  await screen.findByRole("heading", { name: "Warren BUFFETT" });
  await waitFor(() => expect(screen.queryByText("Chargement du dépôt")).toBeNull());
}
const deposer = (...noms: string[]) =>
  userEvent.upload(screen.getByLabelText("Documents à déposer"), noms.map((n) => new File(["texte"], n)), { applyAccept: false });
const cliquer = (nom: string | RegExp) => userEvent.click(screen.getByRole("button", { name: nom }));
const champ = (nom: string) => screen.getByLabelText<HTMLInputElement>(nom, { selector: "input" });
const enregistrements = () => vi.mocked(api.enregistrerClient).mock.calls.length;

beforeEach(() => {
  vi.resetAllMocks();
  vi.mocked(api.client).mockImplementation(async () => serveur);
  vi.mocked(api.champsClient).mockResolvedValue(CHAMPS);
  vi.mocked(api.reglages).mockResolvedValue(REGLAGES);
  vi.mocked(api.enregistrerClient).mockImplementation(async (f) => {
    if (f.revision !== serveur.revision) throw perimee();
    return (serveur = { ...(f as api.FicheV1), revision: serveur.revision! + 1 });
  });
  vi.mocked(api.choixDuDetail).mockResolvedValue(DETAIL);
  vi.mocked(api.supprimerClient).mockResolvedValue();
  sessionStorage.clear();
});
afterEach(cleanup);

describe("objectifs et patrimoine en détail", () => {
  it("les objectifs se choisissent, se classent et se retirent", async () => {
    await ouvrir();
    await userEvent.click(await screen.findByRole("button", { name: "Payer moins d'impôt" }));
    await waitFor(() => expect(serveur.objectifs).toEqual(["impots"]));
    await cliquer("Transmettre");
    await waitFor(() => expect(serveur.objectifs).toEqual(["impots", "transmettre"]));
    await cliquer("Monter : Transmettre");
    await waitFor(() => expect(serveur.objectifs).toEqual(["transmettre", "impots"]));
    await cliquer("Retirer : Transmettre");
    await waitFor(() => expect(serveur.objectifs).toEqual(["impots"]));
  });

  it("un crédit s'ajoute, se corrige et se supprime, sans toucher au reste", async () => {
    await ouvrir({ dettes: saisie(50) });
    await userEvent.click(await screen.findByRole("button", { name: "Ajouter un crédit" }));
    await cliquer("Enregistrer");
    expect(screen.getByText("Cette réponse est nécessaire.")).toBeTruthy();
    expect(enregistrements()).toBe(0);
    await userEvent.type(champ("Capital restant dû"), "120 000");
    await cliquer("Enregistrer");
    await waitFor(() => expect(serveur.elements).toEqual([{ genre: "credit", valeurs: { capital: 120000 } }]));
    serveur = { ...serveur, elements: [{ ...serveur.elements![0], id: "1" }] };
    cleanup();
    render(<EcranClient id="abc" />);
    await userEvent.click(await screen.findByRole("button", { name: /120\s000/ }));
    await userEvent.clear(champ("Capital restant dû"));
    await userEvent.type(champ("Capital restant dû"), "90000{Enter}");
    await waitFor(() => expect(serveur.elements).toEqual([{ id: "1", genre: "credit", valeurs: { capital: 90000 } }]));
    await userEvent.click(await screen.findByRole("button", { name: /90\s000/ }));
    await cliquer("Supprimer");
    await waitFor(() => expect(serveur.elements).toEqual([]));
    expect(serveur.champs.dettes).toEqual(saisie(50));
  });

  it("un relevé lu n'entre dans la fiche qu'après accord", async () => {
    vi.mocked(api.lireLeDetail).mockResolvedValue({ avertissements: [], elements: [
      { element: { id: "x", genre: "credit", valeurs: { capital: 5000 } }, page: 2, retires: ["Dernière échéance"] },
      { element: { id: "y", genre: "credit", valeurs: { capital: 7000 } }, page: null, retires: [] },
    ] });
    await ouvrir();
    await userEvent.upload(await screen.findByLabelText("Relevé à lire"), new File(["t"], "pret.pdf"));
    await screen.findByText(/retiré : dernière échéance/);
    expect(serveur.elements).toBeUndefined();
    await userEvent.click(screen.getAllByRole("button", { name: "Ajouter à la fiche" })[0]);
    await waitFor(() => expect(serveur.elements).toHaveLength(1));
    await cliquer("Ignorer");
    expect(serveur.elements).toHaveLength(1);
  });

  it("les notes collées se lisent comme un document", async () => {
    vi.mocked(api.deposerDocument).mockImplementation(lecture({ revenu_salaires: proposee(120000) }));
    await ouvrir();
    await userEvent.type(screen.getByLabelText(/Vos notes, telles quelles/), "Salaire de 120 000 euros par an");
    await cliquer("Lire ces notes");
    await screen.findByText("1 valeur trouvée");
    expect((vi.mocked(api.deposerDocument).mock.lastCall![1] as File).name).toBe("notes-de-rendez-vous.txt");
  });
});

describe("validation", () => {
  it("une valeur proposée se valide, se corrige ou se rejette", async () => {
    await ouvrir({ revenu_salaires: proposee(120000), revenu_pensions: proposee(9000), dettes: proposee(50) });
    await cliquer("Valider : Salaires");
    await waitFor(() => expect(serveur.champs.revenu_salaires).toEqual({ ...proposee(120000), statut: "validee" }));
    await cliquer("Corriger : Pensions");
    await userEvent.clear(champ("Valeur corrigée"));
    await userEvent.type(champ("Valeur corrigée"), "9 500{Enter}");
    await waitFor(() => expect(serveur.champs.revenu_pensions).toEqual(saisie(9500)));
    await cliquer("Rejeter : Dettes");
    await waitFor(() => expect(serveur.champs).not.toHaveProperty("dettes"));
    expect(screen.queryByText("Valeurs à valider")).toBeNull();
    expect(screen.getByText("Validée")).toBeTruthy();
    expect(screen.getByText("Saisie à la main")).toBeTruthy();
  });

  it("n'applique rien sans un clic, même après un dépôt", async () => {
    await ouvrir();
    vi.mocked(api.deposerDocument).mockImplementation(lecture(
      { revenu_salaires: proposee(120000) }, { extraits: { revenu_salaires: "Salaires 120 000" } }));
    await deposer("avis.pdf");
    expect(await screen.findByText("« Salaires 120 000 »")).toBeTruthy();
    expect(serveur.champs.revenu_salaires.statut).toBe("proposee");
    await userEvent.click(champ("Salaires"));
    await userEvent.tab();
    expect(enregistrements()).toBe(0);
  });

  it("« Tout valider » suit la liste, avec le compte, et valide ce qu'elle montre", async () => {
    await ouvrir({ revenu_salaires: proposee(120000), revenu_pensions: proposee(9000), dettes: saisie(50) });
    const bouton = screen.getByRole("button", { name: "Tout valider (2 valeurs)" });
    const ligne = screen.getByRole("listitem", { name: "Pensions" });
    expect(ligne.compareDocumentPosition(bouton) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
    expect(screen.getByText(/Il ne vérifie pas de qui elle parle/)).toBeTruthy();
    await userEvent.click(bouton);
    await waitFor(() => expect(Object.values(serveur.champs).map((v) => v.statut).sort()).toEqual(["saisie", "validee", "validee"]));
    expect(enregistrements()).toBe(1);
  });

  it("montre la fiche et le document en cas de désaccord, et laisse choisir", async () => {
    await ouvrir({ revenu_salaires: saisie(100000), revenu_pensions: saisie(8000) });
    vi.mocked(api.deposerDocument).mockImplementation(lecture({ revenu_salaires: proposee(120000), revenu_pensions: proposee(9000) }));
    await deposer("avis.pdf");
    const salaires = within(await screen.findByRole("listitem", { name: "Salaires" }));
    expect(salaires.getByText("Dans la fiche")).toBeTruthy();
    expect(salaires.getByText("Dans le document")).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Tout valider/ })).toBeNull();
    expect(serveur.champs.revenu_salaires).toEqual(saisie(100000));
    await userEvent.click(salaires.getByRole("button", { name: /^Retenir/ }));
    await waitFor(() => expect(serveur.champs.revenu_salaires).toEqual({ ...proposee(120000), statut: "validee" }));
    await userEvent.click(within(screen.getByRole("listitem", { name: "Pensions" })).getByRole("button", { name: /^Garder/ }));
    await waitFor(() => expect(screen.queryByText("Valeurs à valider")).toBeNull());
    expect(serveur.champs.revenu_pensions).toEqual(saisie(8000));
    expect(enregistrements()).toBe(1);
  });

  it("fait choisir entre deux documents qui se contredisent", async () => {
    await ouvrir();
    vi.mocked(api.deposerDocument)
      .mockImplementationOnce(lecture({ revenu_salaires: proposee(120000) }))
      .mockImplementationOnce(lecture({ revenu_salaires: proposee(110000, "bilan.pdf, page 2") }));
    await deposer("avis.pdf", "bilan.pdf");
    await screen.findByText("Les documents ne disent pas la même chose.");
    await cliquer(/^Retenir 120/);
    await waitFor(() => expect(serveur.champs.revenu_salaires).toEqual({ ...proposee(120000), statut: "validee" }));
  });
});

describe("lignes en correction", () => {
  it("« Tout valider » laisse de côté la ligne que l'on corrige, et le dit", async () => {
    await ouvrir({ revenu_salaires: proposee(120000), revenu_pensions: proposee(9000) });
    await cliquer("Corriger : Salaires");
    await userEvent.type(champ("Valeur corrigée"), "0");
    expect(screen.getByText(/1 valeur en cours de correction/)).toBeTruthy();
    await cliquer("Tout valider (1 valeur)");
    await waitFor(() => expect(serveur.champs.revenu_pensions.statut).toBe("validee"));
    expect(serveur.champs.revenu_salaires).toEqual(proposee(120000));
    expect(champ("Valeur corrigée").value.replace(/\s/g, "")).toBe("1200000");
  });

  it("vaut aussi pour une saisie refusée dans la fiche", async () => {
    await ouvrir({ revenu_salaires: proposee(120000), revenu_pensions: proposee(9000) });
    await userEvent.type(champ("Salaires"), "x");
    await userEvent.tab();
    await cliquer("Tout valider (1 valeur)");
    await waitFor(() => expect(serveur.champs.revenu_pensions.statut).toBe("validee"));
    expect(serveur.champs.revenu_salaires).toEqual(proposee(120000));
  });
});

describe("enregistrement", () => {
  it("relit une fiche changée ailleurs, refait le changement et n'efface rien", async () => {
    await ouvrir();
    ailleurs({ revenu_salaires: proposee(120000) });
    await userEvent.type(champ("Pensions"), "9000");
    await userEvent.tab();
    await screen.findByRole("button", { name: "Valider : Salaires" });
    expect(serveur.champs).toEqual({ revenu_pensions: saisie(9000), revenu_salaires: proposee(120000) });
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("ne remplace pas une valeur changée ailleurs par un choix fait sans l'avoir vue", async () => {
    await ouvrir({ revenu_salaires: saisie(100000) });
    vi.mocked(api.deposerDocument).mockImplementation(lecture({ revenu_salaires: proposee(120000) }));
    await deposer("avis.pdf");
    await screen.findByText("Dans la fiche");
    ailleurs({ revenu_salaires: saisie(105000), revenu_pensions: saisie(1) });
    // Un autre enregistrement fait relire la fiche avant la fin du choix.
    vi.mocked(api.enregistrerClient).mockRejectedValueOnce(perimee());
    await cliquer(/^Retenir 120/);
    await screen.findByRole("button", { name: /^Garder 105/ });
    expect(serveur.champs.revenu_salaires).toEqual(saisie(105000));
    expect(screen.getByRole("button", { name: /^Retenir 120/ })).toBeTruthy();
  });

  it("revenir vite à l'ancienne valeur l'enregistre bien", async () => {
    await ouvrir({ revenu_salaires: saisie(100) });
    const lent = promesse<void>();
    vi.mocked(api.enregistrerClient).mockImplementationOnce(async (f) => {
      await lent.attente;
      return (serveur = { ...(f as api.FicheV1), revision: serveur.revision! + 1 });
    });
    for (const texte of ["200", "100"]) {
      await userEvent.clear(champ("Salaires"));
      await userEvent.type(champ("Salaires"), `${texte}{Enter}`);
    }
    lent.tenir();
    await waitFor(() => expect(enregistrements()).toBe(2));
    await waitFor(() => expect(serveur.champs.revenu_salaires).toEqual(saisie(100)));
  });

  it("deux clics rapides ne se perdent pas : un envoi à la fois, depuis la dernière fiche rendue", async () => {
    await ouvrir({ revenu_salaires: proposee(120000), revenu_pensions: proposee(9000) });
    const premier = promesse<void>();
    vi.mocked(api.enregistrerClient).mockImplementationOnce(async (f) => {
      await premier.attente;
      return (serveur = { ...(f as api.FicheV1), revision: serveur.revision! + 1 });
    });
    await cliquer("Valider : Salaires");
    await cliquer("Valider : Pensions");
    expect(enregistrements()).toBe(1);
    premier.tenir();
    await waitFor(() => expect(enregistrements()).toBe(2));
    await waitFor(() => expect(Object.values(serveur.champs).map((v) => v.statut)).toEqual(["validee", "validee"]));
  });

  it("dit un échec et garde ce qui a été tapé", async () => {
    await ouvrir();
    vi.mocked(api.enregistrerClient).mockRejectedValueOnce(new api.ErreurApi("Le moteur de calcul ne répond pas.", null));
    await userEvent.type(champ("Salaires"), "120000");
    await userEvent.tab();
    expect((await screen.findByRole("alert")).textContent).toContain("Non enregistré : Le moteur de calcul ne répond pas.");
    expect(champ("Salaires").value).toBe("120000");
    await cliquer("Réessayer");
    await waitFor(() => expect(serveur.champs.revenu_salaires).toEqual(saisie(120000)));
    expect(champ("Salaires").value.replace(/\s/g, " ")).toBe("120 000");
  });

  it("un enregistrement parti pendant une lecture n'efface pas ses propositions", async () => {
    await ouvrir();
    const reponse = promesse<void>();
    vi.mocked(api.deposerDocument).mockImplementation(async () => {
      const rendue = await lecture({ revenu_salaires: proposee(120000) })();
      await reponse.attente;
      return rendue;
    });
    await deposer("avis.pdf");
    // La page ne connaît pas encore la proposition : l'API refuse cet envoi, la page relit et recommence.
    await userEvent.type(champ("Pensions"), "9000");
    await userEvent.tab();
    await waitFor(() => expect(serveur.champs).toEqual({ revenu_pensions: saisie(9000), revenu_salaires: proposee(120000) }));
    reponse.tenir();
    await screen.findByRole("button", { name: "Valider : Salaires" });
    expect(serveur.champs).toEqual({ revenu_pensions: saisie(9000), revenu_salaires: proposee(120000) });
  });

  it("lit une date française, refuse une date impossible, vide un champ", async () => {
    await ouvrir();
    await userEvent.type(champ("Date de naissance"), "31/02/1960{Enter}");
    expect((await screen.findByRole("alert")).textContent).toContain("date existante");
    expect(enregistrements()).toBe(0);
    await userEvent.clear(champ("Date de naissance"));
    await userEvent.type(champ("Date de naissance"), "30/08/1960{Enter}");
    await waitFor(() => expect(serveur.champs.date_naissance).toEqual({ valeur: "1960-08-30", statut: "saisie" }));
    await userEvent.clear(champ("Date de naissance"));
    await userEvent.tab();
    await waitFor(() => expect(serveur.champs).toEqual({}));
  });
});

describe("dépôt", () => {
  it("de retour pendant une lecture, montre les propositions dès qu'elle se termine", async () => {
    await ouvrir();
    const reponse = promesse<void>();
    vi.mocked(api.deposerDocument).mockImplementation(async () => {
      await reponse.attente;
      return lecture({ revenu_salaires: proposee(120000) })();
    });
    await deposer("avis.pdf");
    cleanup();
    render(<EcranClient id="abc" />);
    await screen.findByLabelText("Salaires");
    const lues = vi.mocked(api.client).mock.calls.length;
    reponse.tenir();
    expect(await screen.findByRole("button", { name: "Valider : Salaires" })).toBeTruthy();
    expect(vi.mocked(api.client).mock.calls.length).toBe(lues + 1);
  });

  it("ne lit pas les documents en attente si l'on quitte la page", async () => {
    await ouvrir();
    const premier = promesse<api.DocumentLu>();
    vi.mocked(api.deposerDocument).mockReturnValue(premier.attente);
    await deposer("avis.pdf", "bilan.pdf");
    cleanup();
    premier.tenir({ lecture: lu({}), fiche: serveur, conflits: [] });
    await new Promise((ok) => setTimeout(ok, 20));
    expect(api.deposerDocument).toHaveBeenCalledTimes(1);
  });

  it("envoie le nom de l'IA annoncée avec le document", async () => {
    await ouvrir();
    vi.mocked(api.deposerDocument).mockImplementation(lecture({}));
    await deposer("avis.pdf");
    expect(vi.mocked(api.deposerDocument).mock.calls[0][2]).toBe("mistral");
  });

  it("retrouve l'extrait après un rechargement", async () => {
    await ouvrir({ revenu_salaires: { ...proposee(120000), extrait: "Salaires 120 000" } });
    expect(screen.getByText("« Salaires 120 000 »")).toBeTruthy();
    expect(screen.getByText(/seulement de courts extraits, jusqu'à votre décision/)).toBeTruthy();
    await cliquer("Valider : Salaires");
    await waitFor(() => expect(serveur.champs.revenu_salaires.statut).toBe("validee"));
    expect(serveur.champs.revenu_salaires.extrait).toBeUndefined();
  });

  it("le dépôt sans clé renvoie vers Réglages", async () => {
    vi.mocked(api.reglages).mockResolvedValue({ ...REGLAGES, cle_posee: false, cles_posees: { mistral: false, anthropic: false } });
    await ouvrir();
    expect(screen.getByRole("link", { name: "Ajouter la clé dans Réglages" }).getAttribute("href")).toBe("/reglages");
    expect(screen.queryByRole("button", { name: "Déposer un document" })).toBeNull();
  });

  it("dit avant le dépôt où part le texte du document", async () => {
    await ouvrir();
    expect(screen.getByText(/envoyé à Mistral, avec votre propre clé/).textContent).toContain("ne garde pas le document");
    expect(screen.queryByRole("alert")).toBeNull();
  });

  it("lit les documents un par un et donne la raison d'un échec", async () => {
    await ouvrir();
    const premier = promesse<api.DocumentLu>();
    vi.mocked(api.deposerDocument).mockReturnValueOnce(premier.attente).mockRejectedValueOnce(new api.ErreurApi("Document sans texte lisible", 422));
    const zone = screen.getByTestId("zone-de-depot");
    fireEvent.drop(zone, { dataTransfer: { files: [new File(["a"], "avis.pdf"), new File(["b"], "scan.pdf"), new File(["c"], "photo.png")] } });
    expect(await screen.findByText("Lecture en cours")).toBeTruthy();
    expect(screen.getByText("En attente")).toBeTruthy();
    expect(screen.getByText(/Format non pris en charge/)).toBeTruthy();
    expect(screen.getByText(/une à deux minutes/)).toBeTruthy();
    expect(api.deposerDocument).toHaveBeenCalledTimes(1);
    premier.tenir({ lecture: lu({
      ecartees: [{ cle: "revenu_salaires", libelle: "Salaires", valeur: "12", motif: "introuvable dans le document" }],
      avertissements: ["Page 2 non lue"],
    }), fiche: serveur, conflits: [] });
    await screen.findByText("Document sans texte lisible.");
    expect(screen.getByText("Afficher les valeurs écartées (1)")).toBeTruthy();
    expect(screen.getByText("Salaires : 12")).toBeTruthy();
    expect(screen.getByText("Page 2 non lue.").closest("details")).toBeNull();
    expect(screen.getByText("Aucune valeur trouvée")).toBeTruthy();
    expect(api.deposerDocument).toHaveBeenCalledTimes(2);
  });

  it("s'arrête à une clé refusée et mène aux réglages", async () => {
    await ouvrir();
    vi.mocked(api.deposerDocument).mockRejectedValue(new api.ErreurApi("Clé refusée par Mistral", 409));
    await deposer("avis.pdf", "bilan.pdf");
    await waitFor(() => expect(screen.getAllByText(/Clé refusée par Mistral/)).toHaveLength(2));
    expect(screen.getAllByRole("link", { name: "Ouvrir Réglages" })).toHaveLength(2);
    expect(api.deposerDocument).toHaveBeenCalledTimes(1);
  });
});

it("dit qu'un champ ne remplit aucun calculateur", async () => {
  await ouvrir();
  expect(screen.getAllByText("Pour information, ne remplit aucun calculateur.")).toHaveLength(1);
});

it("supprime le client après confirmation dans la page", async () => {
  await ouvrir();
  await cliquer("Supprimer le client");
  expect(screen.getByText(/Cette action est définitive/)).toBeTruthy();
  expect(document.activeElement?.textContent).toBe("Annuler");
  await cliquer("Annuler");
  expect(api.supprimerClient).not.toHaveBeenCalled();
  await cliquer("Supprimer le client");
  await cliquer("Supprimer la fiche");
  expect(api.supprimerClient).toHaveBeenCalledWith("abc");
  await waitFor(() => expect(pousser).toHaveBeenCalledWith("/clients"));
});

it("dit quand le client n'existe pas, et permet de réessayer après une panne", async () => {
  vi.mocked(api.client).mockRejectedValueOnce(new api.ErreurApi("Client introuvable", 404));
  render(<EcranClient id="abc" />);
  await screen.findByText("Ce client n'existe pas.");
  cleanup();
  serveur = { id: "abc", nom: "BUFFETT", prenom: "Warren", champs: {} };
  vi.mocked(api.client).mockRejectedValueOnce(new api.ErreurApi("Le moteur de calcul ne répond pas.", null));
  render(<EcranClient id="abc" />);
  await screen.findByText(/Relancez l'outil/);
  await cliquer("Réessayer");
  await screen.findByRole("heading", { name: "Warren BUFFETT" });
});
