import { CorpsTropLourd, lireCorps, requeteLocale } from "@/lib/acces-local";
import { evaluerEnParallele } from "@/lib/moteur-social/grappe";
import { CORPS_MAX, DemandeRefusee, VERSIONS, type Demande } from "@/lib/moteur-social/moteur";

// La porte du moteur social : une grille de situations entre, les cotisations de chacune sortent.
// Le calcul se fait sur ce poste, aucune requête ne part vers l'URSSAF.
export const dynamic = "force-dynamic";

function refuser(status: number, detail: string): Response {
  return Response.json({ detail }, { status });
}

export async function POST(req: Request): Promise<Response> {
  if (!requeteLocale(req)) return refuser(403, "Requête refusée : ce moteur ne répond qu'à ce poste.");
  let corps: { demandes?: Demande[] } | null;
  try {
    corps = JSON.parse(await lireCorps(req, CORPS_MAX));
  } catch (e) {
    if (e instanceof CorpsTropLourd) return refuser(413, "Demande trop lourde.");
    return refuser(422, "Corps illisible.");
  }
  try {
    return Response.json({ reponses: await evaluerEnParallele(corps?.demandes ?? []), versions: VERSIONS });
  } catch (e) {
    if (e instanceof DemandeRefusee) return refuser(422, e.message);
    console.error("moteur social : évaluation en échec", e instanceof Error ? e.name : "erreur inconnue");
    return refuser(500, "Le moteur social n'a pas pu évaluer cette demande.");
  }
}
