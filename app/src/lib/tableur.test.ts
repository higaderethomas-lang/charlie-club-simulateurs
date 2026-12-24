import { expect, it } from "vitest";
import { calculateur, champ } from "@/test/fabrique";
import { versTableur } from "./tableur";

it("écrit de vrais nombres, protège les textes et garde les tableaux entiers", () => {
  const credit = calculateur({ nom: "Crédit", champs: [champ({ cle: "capital", libelle: "Montant emprunté" })] });
  const texte = versTableur(credit, { capital: 300000 }, {
    calculateur: "credit", kpis: [{ libelle: "Mensualité", valeur: "1\u202f584,50\u00a0€", sens: 0 }, { libelle: "Taux", valeur: "3,4 %", sens: 0 }],
    lecture: [], comparaison: null, hypotheses: [], avertissements: [], internes: [],
    tableau: { titre: "Bilan", colonnes: ["Poste; détail", "Montant"], lignes: [["Intérêts", "-1 200 €"], ["Du 01/02/2030", "Oui"]] },
    tableaux: [], graphiques: [{ titre: "Courbe", nature: "", abscisses: ["1"], series: [{ libelle: "Reste dû", valeurs: [12.5] }], unite: "€", lecture: "", repere: null, repere_libelle: "" }],
  }, null);
  expect(texte).toBe([
    "\ufeffCrédit", "", "Données retenues", "Montant emprunté;300000", "", "Chiffres clés", "Mensualité;1584,50", "Taux;3,4 %", "",
    "Bilan", '"Poste; détail";Montant', "Intérêts;-1200", "Du 01/02/2030;Oui", "", "Courbe", ";Reste dû", "1;12,5", "",
  ].join("\r\n"));
});
