/** L'habillage commun des champs de saisie. Sur téléphone, 16 px évitent le zoom automatique. */
export const CHAMP =
  "w-full min-h-10 rounded-lg border bg-paper px-3 py-2 text-subhead sm:text-body-lg text-ink " +
  "transition-colors placeholder:text-muted";

export const contour = (enErreur: boolean) => (enErreur ? "border-danger" : "border-line-field");
