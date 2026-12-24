import { cleanup, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useState } from "react";
import { afterEach, describe, expect, it } from "vitest";
import type { Calculateur } from "@/lib/api";
import { type Valeurs, valeursParDefaut } from "@/lib/formulaire";
import { calculateur, champ } from "@/test/fabrique";
import { Formulaire } from "./Formulaire";

afterEach(cleanup);

function Page({ c, depart, ...props }: { c: Calculateur; depart?: Valeurs } & Partial<React.ComponentProps<typeof Formulaire>>) {
  const [valeurs, setValeurs] = useState(depart ?? valeursParDefaut(c));
  return (
    <Formulaire
      calculateur={c}
      valeurs={valeurs}
      onChange={(cle, valeur) => setValeurs((v) => ({ ...v, [cle]: valeur }))}
      {...props}
    />
  );
}

const valeurDe = (libelle: string | RegExp) => screen.getByLabelText<HTMLInputElement>(libelle).value;

describe("Formulaire", () => {
  it("guide un veuf quand la liste ne le prévoit pas, avec les mots de la liste", () => {
    const situation = (choix: string[]) => calculateur({ champs: [champ({ cle: "situation", libelle: "Situation", genre: "choix", choix })] });
    render(<Page c={situation(["celibataire", "couple"])} />);
    const mot = screen.getByRole("option", { name: "Célibataire, séparé ou divorcé" }).textContent;
    expect(screen.getByText(`Veuf sans enfant à charge : choisissez « ${mot} ».`)).toBeTruthy();
    expect(screen.getByText(`Veuf avec enfant à charge : choisissez « ${mot} » et saisissez le nombre de parts (2,5 avec un enfant, 3 avec deux). L'impôt affiché est alors souvent surestimé. Pour l'impôt exact, utilisez le diagnostic complet.`)).toBeTruthy();
    cleanup();
    render(<Page c={situation(["celibataire", "couple", "veuf"])} />);
    expect(screen.queryByText(/enfant à charge/)).toBeNull();
  });

  it("cache un champ dont la condition si n'est pas remplie", async () => {
    const c = calculateur({
      champs: [
        champ({ cle: "statut", libelle: "Statut", genre: "choix", choix: ["salarie", "fonctionnaire"], defaut: "salarie" }),
        champ({ cle: "traitement", libelle: "Traitement", si: { champ: "statut", valeur: "fonctionnaire" } }),
      ],
    });
    render(<Page c={c} />);
    expect(screen.queryByLabelText("Traitement")).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("Statut"), "Fonctionnaire titulaire");
    expect(screen.getByLabelText("Traitement")).toBeTruthy();
  });

  it("montre le défaut du moteur et sa source", async () => {
    const c = calculateur({
      champs: [champ({ cle: "taux_pct", libelle: "Taux", defaut: 4.05, note_defaut: "taux moyen du marché", groupement: false })],
    });
    render(<Page c={c} />);
    expect(valeurDe("Taux")).toBe("4,05");
    expect(screen.getByText("Valeur proposée : taux moyen du marché.")).toBeTruthy();
    await userEvent.type(screen.getByLabelText("Taux"), "1");
    expect(screen.queryByText(/Valeur proposée/)).toBeNull();
  });

  it("formate les montants en français, et pas les années", async () => {
    const c = calculateur({
      champs: [
        champ({ cle: "prix", libelle: "Prix" }),
        champ({ cle: "annee", libelle: "Année", genre: "entier", groupement: false }),
        champ({ cle: "code_insee", libelle: "Code INSEE", genre: "entier", groupement: false }),
      ],
    });
    render(<Page c={c} />);
    await userEvent.type(screen.getByLabelText("Prix"), "120000,5");
    expect(valeurDe("Prix")).toBe("120000,5");
    await userEvent.type(screen.getByLabelText("Année"), "2026");
    await userEvent.type(screen.getByLabelText("Code INSEE"), "01004");
    await userEvent.tab();
    expect(valeurDe("Prix")).toBe("120\u00a0000,50");
    expect(valeurDe("Année")).toBe("2026");
    expect(valeurDe("Code INSEE")).toBe("01004");
  });

  it("réécrit un taux quitté tel qu'il part au calcul, et laisse un taux ambigu en erreur", async () => {
    render(<Page c={calculateur({ champs: [champ({ cle: "taux_pct", libelle: "Taux", groupement: false })] })} />);
    const taux = screen.getByLabelText("Taux");
    await userEvent.type(taux, "3.50 %");
    await userEvent.tab();
    expect(valeurDe("Taux")).toBe("3,5");
    await userEvent.clear(taux);
    await userEvent.type(taux, "3 5");
    await userEvent.tab();
    expect(valeurDe("Taux")).toBe("3 5");
    expect(screen.getByText(/Entrez un nombre/)).toBeTruthy();
  });

  it("remet le défaut et sa note dans un champ vidé, une fois quitté", async () => {
    const c = calculateur({
      champs: [champ({ cle: "taux_pct", libelle: "Taux", defaut: 4.87, note_defaut: "taux moyen du marché", groupement: false })],
    });
    render(<Page c={c} />);
    await userEvent.clear(screen.getByLabelText("Taux"));
    expect(valeurDe("Taux")).toBe("");
    expect(screen.queryByText(/Valeur proposée/)).toBeNull();
    await userEvent.tab();
    expect(valeurDe("Taux")).toBe("4,87");
    expect(screen.getByText("Valeur proposée : taux moyen du marché.")).toBeTruthy();
  });

  it("ne propose « Non précisé » que si le champ n'a pas de défaut, et l'aide emploie ce mot", () => {
    const c = calculateur({
      champs: [
        champ({ cle: "cause", libelle: "Cause", genre: "choix", choix: ["maladie", "autre"], defaut: "maladie" }),
        champ({ cle: "assiette", libelle: "Assiette", genre: "choix", choix: ["TA", "TA+TB"], aide: "Tranches du salaire. Vide : tranches A et B." }),
      ],
    });
    render(<Page c={c} />);
    const options = (libelle: string) => [...screen.getByLabelText<HTMLSelectElement>(libelle).options].map((o) => o.text);
    expect(options("Cause")).toEqual(["Maladie ordinaire", "Autre"]);
    expect(options("Assiette")[0]).toBe("Non précisé");
    expect(screen.getByText("Tranches du salaire. Non précisé : tranches A et B.")).toBeTruthy();
  });

  it("marque les champs obligatoires avant tout calcul, et ceux dont un seul suffit", () => {
    const c = calculateur({
      requis: [["prix"], ["loyer", "revenu"]],
      champs: [champ({ cle: "prix", libelle: "Prix" }), champ({ cle: "loyer", libelle: "Loyer" }), champ({ cle: "revenu", libelle: "Revenu" })],
    });
    render(<Page c={c} />);
    expect(screen.getByLabelText(/^Prix/).getAttribute("aria-required")).toBe("true");
    expect(screen.getAllByText("Obligatoire")).toHaveLength(1);
    expect(screen.getByLabelText("Loyer").getAttribute("aria-required")).toBeNull();
    expect(screen.getByText("Remplissez aussi au moins un de ces champs : Loyer ou Revenu.")).toBeTruthy();
  });

  it("explique sous le champ un texte illisible, une fois le champ quitté", async () => {
    render(<Page c={calculateur({ champs: [champ({ cle: "prix", libelle: "Prix" })] })} />);
    const prix = screen.getByLabelText("Prix");
    await userEvent.type(prix, "beaucoup");
    expect(screen.queryByText(/Entrez un nombre/)).toBeNull();
    await userEvent.tab();
    const erreur = screen.getByText(/Entrez un nombre/);
    expect(prix.getAttribute("aria-invalid")).toBe("true");
    expect(prix.getAttribute("aria-describedby")).toContain(erreur.id);
    expect(valeurDe("Prix")).toBe("beaucoup");
  });

  it("montre d'abord l'essentiel, le reste à la demande", async () => {
    const c = calculateur({
      essentiels: ["prix"],
      champs: [champ({ cle: "prix", libelle: "Prix" }), champ({ cle: "frais", libelle: "Frais" })],
    });
    render(<Page c={c} />);
    expect(screen.queryByLabelText("Frais")).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: "Afficher plus de paramètres" }));
    expect(screen.getByLabelText("Frais")).toBeTruthy();
    await userEvent.click(screen.getByRole("button", { name: "Masquer les autres paramètres" }));
    expect(screen.queryByLabelText("Frais")).toBeNull();
  });

  it("ouvre les autres paramètres et y place le curseur si l'un d'eux bloque le calcul", () => {
    const c = calculateur({
      essentiels: ["prix"],
      champs: [champ({ cle: "prix", libelle: "Prix" }), champ({ cle: "frais", libelle: "Frais" })],
    });
    const { rerender } = render(<Page c={c} depart={{ frais: "abc" }} />);
    expect(screen.queryByLabelText("Frais")).toBeNull();
    rerender(<Page c={c} envoisRefuses={1} />);
    expect(document.activeElement).toBe(screen.getByLabelText("Frais"));
  });

  it("dit d'où vient une valeur préremplie, même rangée dans les autres paramètres", async () => {
    const c = calculateur({
      essentiels: ["prix"],
      champs: [champ({ cle: "prix", libelle: "Prix" }), champ({ cle: "revenu", libelle: "Revenu" })],
    });
    const provenance = { revenu: { origine: "avis.pdf, page 1", hypothese: "Revenus stables." } };
    render(<Page c={c} depart={{ revenu: 95000 }} provenance={provenance} />);
    const sourcee = () => {
      expect(screen.getByText("Source : avis.pdf, page 1")).toBeTruthy();
      expect(screen.getByText("Hypothèse : Revenus stables.")).toBeTruthy();
    };
    expect(screen.getByText("95 000 €")).toBeTruthy();
    sourcee();
    await userEvent.click(screen.getByRole("button", { name: "Modifier : Revenu" }));
    expect(valeurDe("Revenu")).toBe("95\u00a0000");
    expect(document.activeElement).toBe(screen.getByLabelText("Revenu"));
    sourcee();
    // Retouchée, la valeur perd sa source, mais le champ ne disparaît pas sous le curseur.
    await userEvent.type(screen.getByLabelText("Revenu"), "0");
    expect(screen.getByLabelText("Revenu")).toBeTruthy();
  });

  it("ne réclame plus un champ au choix quand la fiche en remplit un", () => {
    const c = calculateur({ requis: [["prix", "revenu"]], champs: [champ({ cle: "prix", libelle: "Prix" }), champ({ cle: "revenu", libelle: "Revenu" })] });
    render(<Page c={c} />);
    expect(screen.getByText(/au moins un de ces champs/)).toBeTruthy();
    cleanup();
    render(<Page c={c} depart={{ revenu: 95000 }} provenance={{ revenu: { origine: "avis.pdf", hypothese: null } }} />);
    expect(screen.queryByText(/au moins un de ces champs/)).toBeNull();
  });

  it("laisse à corriger une valeur de la fiche que le calcul refuserait", () => {
    const c = calculateur({ champs: [champ({ cle: "enfants", libelle: "Enfants", genre: "entier" })] });
    render(<Page c={c} depart={{ enfants: 1.5 }} provenance={{ enfants: { origine: "avis.pdf", hypothese: null } }} />);
    expect(screen.getByLabelText("Enfants")).toBeTruthy();
  });
});
