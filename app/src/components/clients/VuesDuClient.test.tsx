import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { FournisseurCatalogue } from "@/components/catalogue/FournisseurCatalogue";
import * as api from "@/lib/api";
import { departPour } from "@/lib/depart";
import { pistesAMontrer } from "@/lib/etudes";
import { calculateur, champ, champClient } from "@/test/fabrique";
import { EcranAFaire } from "./AFaire";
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
  pistes: vi.fn(), examen: vi.fn(), suivrePiste: vi.fn(), plans: vi.fn(), expliquerPiste: vi.fn(), aFaire: vi.fn(), frise: vi.fn(), preparation: vi.fn(), champsClient: vi.fn(),
}));

const PISTE: api.Piste = {
  famille: "per", cle: "per", theme: "Impôts", titre: "Utiliser le plafond", chiffre: "2 100 €", legende: "d'impôt en moins", constat: "Le plafond est libre.",
  suppose: ["Aucun versement."], questions: ["Avez-vous versé ?"], echeance: "2027-02-09", calculateur: "per", kpi: "", objet: null,
  ajouts: { versement: 7000 }, parametres: { revenu: 1000, versement: 7000 }, lancable: true, enjeu: 2100, mesure: "par_an", objectifs: ["impots"],
  regle: "Un plafond libre se déduit.", source: { texte: "article 163 quatervicies du CGI", annee: 2026, url: "https://www.legifrance.gouv.fr/" },
  solutions: [
    { nom: "Verser la moitié", gain: 1050, mobilise: 3500, bloque: "Jusqu'à la retraite", risque: "Faible", reversible: false, delai: "Un mois", attention: "", niveau: 1 },
    { nom: "Verser tout", gain: 2100, mobilise: 7000, bloque: "Jusqu'à la retraite", risque: "Moyen", reversible: false, delai: "Un mois", attention: "", niveau: 2 },
  ],
  note: { total: 70, gain: 30, urgence: 20, facilite: 10, objectifs: 10 }, etape: "annee", etat: "a_etudier", raison: "", decidee_le: null, epinglee: false,
};
const EXAMEN: api.Examen = {
  regles: 77, pistes: [PISTE],
  questions: [{ champ: "contrat", libelle: "Contrats", question: "Quels contrats avez-vous ?", debloque: ["Le PEA", "L'assurance-vie"] }],
  sans_objet: [{ cle: "lep", theme: "Épargne et revenus", titre: "Ouvrir un LEP", raison: "Le revenu dépasse le plafond.", regle: "Règle.", source: PISTE.source }],
};
const plan = (niveau: 1 | 2 | 3, nom: string): api.Plan => ({
  niveau, nom, esprit: "L'esprit.", retenues: [{ cle: "per", titre: PISTE.titre, solution: PISTE.solutions[0] }],
  de_cote: [{ titre: "Donner", raison: "L'épargne ne suffit pas." }], impot_avant: 9000, impot_apres: 9000 - 1000 * niveau,
  gain_an: 1000 * niveau, gain_unique: 0, droits_avant: 0, droits_apres: 0, mobilise: 3500, en_immobilier: 0, disponible: 50000,
});
const PLANS: api.Plans = {
  plans: [plan(1, "Plan prudent"), plan(2, "Plan équilibré"), plan(3, "Plan ambitieux")],
  attente: { gain_perdu: 2000, echeances: [{ cle: "per", titre: "Le plafond se perd", le: "2027-02-09", chiffre: "900 €", legende: "de plafond" }] },
  suppose: ["Des revenus stables."],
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
  vi.mocked(api.examen).mockImplementation(async () => EXAMEN);
  vi.mocked(api.suivrePiste).mockReset().mockImplementation(async () => api.client("a"));
  vi.mocked(api.plans).mockReset().mockResolvedValue(PLANS);
  vi.mocked(api.expliquerPiste).mockReset();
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

it("une piste se compare, se retient et s'écarte avec une raison", async () => {
  ouvrir(<EcranPistes id="a" />);
  const bloc = (await screen.findByText("Comparer les 2 solutions")).closest("li")!;
  expect(bloc.textContent).toContain("2\u00a0100\u00a0€ par an");
  await userEvent.click(screen.getByRole("button", { name: "Comparer les 2 solutions : Utiliser le plafond" }));
  expect(screen.getByRole("link", { name: /Article 163 quatervicies/ }).getAttribute("href")).toBe("https://www.legifrance.gouv.fr/");
  // Sans clé d'IA, rien ne propose d'envoyer la piste.
  expect(screen.queryByRole("button", { name: "Préparer les mots pour le client" })).toBeNull();
  await userEvent.click(screen.getByRole("button", { name: "Écarter : Utiliser le plafond" }));
  await userEvent.click(screen.getByRole("button", { name: "Déjà fait ailleurs" }));
  expect(vi.mocked(api.suivrePiste).mock.lastCall).toEqual(["a", "per", expect.objectContaining({ etat: "ecartee", raison: "Déjà fait ailleurs" })]);
  vi.mocked(api.examen).mockResolvedValue({ ...EXAMEN, pistes: [{ ...PISTE, etat: "retenue" }] });
  await userEvent.click(screen.getByRole("button", { name: "Retenir : Utiliser le plafond" }));
  await screen.findByRole("button", { name: "Marquer comme faite : Utiliser le plafond" });
});

it("une décision se dit, et s'annule", async () => {
  ouvrir(<EcranPistes id="a" />);
  await userEvent.click(await screen.findByRole("button", { name: "Écarter : Utiliser le plafond" }));
  await userEvent.click(screen.getByRole("button", { name: "Déjà fait ailleurs" }));
  await screen.findByText("Piste écartée.");
  await userEvent.click(screen.getByRole("button", { name: "Annuler" }));
  expect(vi.mocked(api.suivrePiste).mock.lastCall![2]).toMatchObject({ etat: "a_etudier", raison: "" });
  expect(screen.queryByText("Piste écartée.")).toBeNull();
});

it("un changement de suivi garde ce qui était déjà décidé", async () => {
  vi.mocked(api.client).mockResolvedValue({ id: "a", nom: "B", prenom: "W", champs: {}, suivi: { per: { etat: "retenue", quand: "plus_tard", le: "2026-09-01" } } });
  ouvrir(<EcranPistes id="a" />);
  await userEvent.click(await screen.findByRole("button", { name: "Garder en tête de liste : Utiliser le plafond" }));
  expect(vi.mocked(api.suivrePiste).mock.lastCall![2]).toMatchObject({ etat: "retenue", quand: "plus_tard", epinglee: true });
});

it("une décision refusée se dit", async () => {
  vi.mocked(api.suivrePiste).mockRejectedValue(new Error("Disque plein"));
  ouvrir(<EcranPistes id="a" />);
  await userEvent.click(await screen.findByRole("button", { name: "Retenir : Utiliser le plafond" }));
  expect((await screen.findByRole("alert")).textContent).toBe("La décision n'a pas été enregistrée. Disque plein.");
});

it("la question utile mène à la bonne partie de la fiche, et une piste absente dit pourquoi", async () => {
  ouvrir(<EcranPistes id="a" />);
  expect((await screen.findByRole("link", { name: "Répondre : Contrats" })).getAttribute("href")).toBe("/clients/a#fiche-contrat");
  await userEvent.click(screen.getByRole("button", { name: "Écartées et sans objet" }));
  await screen.findByText("Le revenu dépasse le plafond.");
});

it("les trois plans se comparent et s'ouvrent sur la frise", async () => {
  ouvrir(<EcranPistes id="a" />);
  await userEvent.click(await screen.findByRole("button", { name: "Les trois plans" }));
  await screen.findByRole("heading", { name: "Plan ambitieux" });
  expect(screen.getAllByRole("link", { name: "Voir ce plan sur la frise" })[1].getAttribute("href")).toBe("/clients/a/frise?plan=2");
  expect(screen.getByText("9 février 2027")).toBeTruthy();
});

it("la feuille de route range les pistes retenues et les déplace", async () => {
  vi.mocked(api.examen).mockResolvedValue({ ...EXAMEN, pistes: [{ ...PISTE, etat: "retenue" }] });
  ouvrir(<EcranPistes id="a" />);
  await userEvent.click(await screen.findByRole("button", { name: "Feuille de route 1" }));
  await userEvent.selectOptions(screen.getByRole("combobox", { name: "Quand : Utiliser le plafond" }), "plus_tard");
  expect(vi.mocked(api.suivrePiste).mock.lastCall![2]).toMatchObject({ quand: "plus_tard" });
});

it("avec une clé, l'IA explique la piste à la demande", async () => {
  vi.mocked(api.reglages).mockResolvedValue({ fournisseur: "mistral", cle_posee: true, cles_posees: { mistral: true, anthropic: false }, cabinet: "" });
  vi.mocked(api.expliquerPiste).mockResolvedValue({ simple: "Un tiroir pour plus tard.", image: "", objections: [{ objection: "C'est bloqué", reponse: "Oui, sauf exceptions." }] });
  ouvrir(<EcranPistes id="a" />);
  await userEvent.click(await screen.findByRole("button", { name: "Comparer les 2 solutions : Utiliser le plafond" }));
  const bouton = await screen.findByRole("button", { name: "Préparer les mots pour le client" });
  expect(api.expliquerPiste).not.toHaveBeenCalled();
  await userEvent.click(bouton);
  await screen.findByText("Un tiroir pour plus tard.");
});

it("la frise compare avec un plan, et le garde quand on remet les curseurs", async () => {
  vi.mocked(api.frise).mockImplementation(async (_, h) => ({
    ...friseA(300), plan: h.plan ? { net: [1, 2, 3], donne: 0, famille: [100, 250, 900], epargne: [1, 2, 3], lecture: ["Le plan ajoute 600 €."], hypotheses: ["Suivi chaque année."] } : null,
  }));
  ouvrir(<EcranFrise id="a" plan={2} />);
  await screen.findByText("Le plan ajoute 600 €.");
  expect(screen.getByRole("button", { name: "Plan équilibré" }).getAttribute("aria-pressed")).toBe("true");
  fireEvent.keyDown(screen.getByRole("slider", { name: "Départ" }), { key: "ArrowRight" });
  await userEvent.click(await screen.findByRole("button", { name: "Tout remettre" }));
  await waitFor(() => expect(vi.mocked(api.frise).mock.lastCall![1]).toEqual({ plan: 2 }));
  await userEvent.click(screen.getByRole("button", { name: "Sans rien faire" }));
  await waitFor(() => expect(screen.queryByText("Le plan ajoute 600 €.")).toBeNull());
});

it("l'écran « À faire » réunit les clients et la veille", async () => {
  vi.mocked(api.aFaire).mockResolvedValue({
    actions: [
      { client: "a", nom: "Warren BUFFETT", cle: "per", titre: "Utiliser le plafond", chiffre: "2 100 €", legende: "d'impôt", echeance: "2027-02-09", etape: "maintenant", etat: "a_etudier", note: 70 },
      { client: "b", nom: "Charlie MUNGER", cle: "don", titre: "Donner", chiffre: "1 €", legende: "", echeance: null, etape: "plus_tard", etat: "retenue", note: 40 },
    ],
    nouveautes: [{ cle: "n", titre: "Une règle change", detail: "Détail.", source: "article 787 B", effet: "2026-02-21", clients: [{ client: "b", nom: "Charlie MUNGER", pistes: ["Dutreil"] }] }],
    ignores: ["Un CLIENT"],
  });
  ouvrir(<EcranAFaire />);
  expect((await screen.findByRole("link", { name: /Warren BUFFETT/ })).getAttribute("href")).toBe("/clients/a/pistes");
  expect(screen.getByRole("alert").textContent).toContain("Un CLIENT");
  await userEvent.click(screen.getByRole("button", { name: "Pistes retenues (1)" }));
  expect(screen.queryByRole("link", { name: /Warren BUFFETT/ })).toBeNull();
});

it("le rendez-vous et le dossier suivent les pistes retenues", () => {
  const [a, b, c] = [{ ...PISTE, cle: "a" }, { ...PISTE, cle: "b", etat: "retenue" as const }, { ...PISTE, cle: "c", etat: "ecartee" as const }];
  expect(pistesAMontrer([a, b, c]).map((p) => p.cle)).toEqual(["b"]);
  expect(pistesAMontrer([a, c]).map((p) => p.cle)).toEqual(["a"]);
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
