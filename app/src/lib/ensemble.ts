// Ce qu'une fiche client permet déjà de calculer, et ce qui manque pour le reste.

import type { Calculateur, Champ, Preremplissage, Scalaire } from "@/lib/api";
import { besoins, preparer } from "@/lib/formulaire";
import { reprendre, saisieVierge, valeursDeLaFiche } from "@/lib/reprise";

export interface Entree {
  id: string;
  calculateur: Calculateur;
  /** La personne ou le bien, quand la fiche en propose plusieurs. */
  objet: number | null;
  qui: string | null;
  parametres: Record<string, Scalaire>;
  /** Un champ par information manquante. Vide : le calcul peut partir. */
  manquants: Champ[];
}

/** Une entrée par calculateur que la fiche commence à remplir, et par personne ou bien concerné. */
export function entreesDuClient(calculateurs: Calculateur[], fiche: Record<string, Preremplissage>): Entree[] {
  return calculateurs.flatMap((calculateur) => {
    const contenu = fiche[calculateur.cle];
    if (!contenu) return [];
    const objets = contenu.objets ?? [];
    const rangs = objets.length > 0 ? objets.map((_, i) => i) : [null];
    return rangs.flatMap((objet) => {
      const saisie = reprendre(calculateur, saisieVierge(calculateur), valeursDeLaFiche(contenu, objet));
      if (Object.keys(saisie.reprises).length === 0) return [];
      const { parametres, erreurs } = preparer(calculateur, saisie.valeurs);
      const { obligatoires, auChoix } = besoins(calculateur, saisie.valeurs);
      const manque = (cle: string) => !(cle in parametres);
      const manquants = calculateur.champs.filter((c) => c.cle in erreurs || (obligatoires.includes(c.cle) && manque(c.cle)));
      for (const groupe of auChoix) if (groupe.every((c) => manque(c.cle))) manquants.push(groupe[0]);
      const qui = objet !== null && objets.length > 1 ? objets[objet].libelle : null;
      return [{ id: `${calculateur.cle}-${objet ?? ""}`, calculateur, objet, qui, parametres, manquants }];
    });
  });
}
