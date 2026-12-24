import { afterEach, describe, expect, it, vi } from "vitest";
import { ErreurApi, calculer, catalogue, enregistrerClient, supprimerClient } from "./api";

const repondre = (corps: unknown, status = 200) =>
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify(corps), { status })));

afterEach(() => vi.unstubAllGlobals());

describe("api", () => {
  it("rend la réponse de l'API", async () => {
    repondre([{ cle: "credit" }]);
    expect(await catalogue()).toEqual([{ cle: "credit" }]);
  });

  it("reprend la raison donnée par l'API", async () => {
    repondre({ detail: "Calculateur inconnu." }, 404);
    await expect(calculer("x", {})).rejects.toMatchObject({ message: "Calculateur inconnu.", injoignable: false });
  });

  it("dit quand l'API ne répond pas", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("Failed to fetch"); }));
    const erreur = await catalogue().catch((e: unknown) => e);
    expect(erreur).toBeInstanceOf(ErreurApi);
    expect(erreur).toMatchObject({ injoignable: true });
  });

  it("laisse passer un abandon volontaire", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new DOMException("", "AbortError"); }));
    await expect(calculer("x", {}, AbortSignal.abort())).rejects.toMatchObject({ name: "AbortError" });
  });

  it("crée un client sans identifiant, modifie celui qui en a un", async () => {
    repondre({});
    const fiche = { nom: "BUFFETT", prenom: "Warren", champs: {} };
    await enregistrerClient(fiche);
    await enregistrerClient({ ...fiche, id: "abc" });
    const appels = vi.mocked(fetch).mock.calls.map(([adresse, options]) => [String(adresse).slice(21), options?.method]);
    expect(appels).toEqual([["/clients", "POST"], ["/clients/abc", "PUT"]]);
  });

  it("supprime un client : la réponse est vide", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response(null, { status: 204 })));
    expect(await supprimerClient("abc")).toBeUndefined();
    expect(vi.mocked(fetch).mock.calls[0][1]?.method).toBe("DELETE");
  });
});
