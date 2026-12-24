// Les réponses qui ont servi au calcul, écrites pour être lues par le client.

import type { Calculateur, Champ, Scalaire } from "@/lib/api";
import { ecrireMontant, ecrireNombre } from "@/lib/format";
import { unite } from "@/lib/formulaire";
import { libelleDuChoix } from "@/lib/libelles-choix";

export interface GroupeDeDonnees {
  nom: string;
  lignes: { cle: string; libelle: string; valeur: string }[];
}

/** Les données envoyées au calcul, dans l'ordre et les groupes du formulaire. */
export function donneesRetenues(calculateur: Calculateur, parametres: Record<string, Scalaire>): GroupeDeDonnees[] {
  const groupes = new Map<string, GroupeDeDonnees>();
  for (const champ of calculateur.champs) {
    const valeur = parametres[champ.cle];
    // Une case non cochée n'apprend rien, sauf si elle l'est d'habitude.
    if (valeur === undefined || (valeur === false && champ.defaut !== true && !champ.defaut_au_dela)) continue;
    const groupe = groupes.get(champ.groupe) ?? { nom: champ.groupe, lignes: [] };
    groupe.lignes.push({ cle: champ.cle, libelle: champ.libelle, valeur: ecrireReponse(champ, valeur) });
    groupes.set(champ.groupe, groupe);
  }
  return [...groupes.values()];
}

/** Une réponse telle qu'on la lit : « 45 000 € », « Oui », « Marié ou pacsé ». */
export function ecrireReponse(champ: Champ, valeur: Scalaire): string {
  if (typeof valeur === "boolean") return valeur ? "Oui" : "Non";
  if (typeof valeur === "string") return libelleDuChoix(champ.cle, valeur, champ.choix);
  const signe = unite(champ);
  if (signe === "€") return `${ecrireMontant(valeur)}\u00a0€`;
  return ecrireNombre(valeur, champ.groupement) + (signe ? `\u00a0${signe}` : "");
}
