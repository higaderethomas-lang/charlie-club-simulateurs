// Les routes de calcul ne servent que ce poste : l'application elle-même et le moteur Python.
// Le contrôle de l'hôte arrête un domaine étranger qui résoudrait vers 127.0.0.1.

const HOTES = new Set(["127.0.0.1:3765", "localhost:3765"]);
const ORIGINES = new Set([...HOTES].map((hote) => `http://${hote}`));

function origineDe(adresse: string): string | null {
  try {
    return new URL(adresse).origin;
  } catch {
    return null;
  }
}

/** Vrai si l'hôte est ce poste et si l'origine et le référent, quand ils sont donnés, le sont aussi. */
export function requeteLocale(req: Request): boolean {
  if (!HOTES.has(req.headers.get("host") ?? "")) return false;
  const origine = req.headers.get("origin");
  if (origine !== null && !ORIGINES.has(origine)) return false;
  const referent = req.headers.get("referer");
  return referent === null || ORIGINES.has(origineDe(referent) ?? "");
}

export class CorpsTropLourd extends Error {}

/** Le corps en texte. La taille est comptée à la lecture : l'en-tête qui l'annonce peut manquer. */
export async function lireCorps(req: Request, octetsMax: number): Promise<string> {
  if (Number(req.headers.get("content-length") ?? 0) > octetsMax) throw new CorpsTropLourd();
  if (!req.body) return "";
  const lecteur = req.body.getReader();
  const decodeur = new TextDecoder();
  let texte = "";
  let octets = 0;
  for (;;) {
    const { done, value } = await lecteur.read();
    if (done) return texte + decodeur.decode();
    octets += value.byteLength;
    if (octets > octetsMax) {
      await lecteur.cancel();
      throw new CorpsTropLourd();
    }
    texte += decodeur.decode(value, { stream: true });
  }
}
