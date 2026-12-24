import { describe, expect, it } from "vitest";

import { CORPS_MAX } from "@/lib/moteur-social/moteur";

import { POST } from "./route";

const URL_LOCALE = "http://127.0.0.1:3765/api/moteur-social";
const SORTIE = "assimilé salarié . rémunération . brute";
const CORPS = JSON.stringify({
  demandes: [
    {
      modele: "assimile_salarie",
      situation: { "assimilé salarié . rémunération . totale": "100000 €/an", date: "01/01/2026" },
      sorties: [SORTIE],
    },
  ],
});

function appeler(entetes: Record<string, string> = {}, body: BodyInit = CORPS) {
  return POST(
    new Request(URL_LOCALE, { method: "POST", headers: { host: "127.0.0.1:3765", ...entetes }, body }),
  );
}

describe("la route du moteur social", () => {
  it("répond sans origine, comme l'appelle le client Python", async () => {
    const res = await appeler();
    expect(res.status).toBe(200);
    const { reponses, versions } = await res.json();
    expect(reponses[0].valeurs[SORTIE]).toBeCloseTo(71329.85, 0);
    expect(reponses[0].manquantes).toContain("entreprise . date de création");
    expect(versions.publicodes).toBe("1.10.3");
  });

  it.each<Record<string, string>>([
    { origin: "http://127.0.0.1:3765" },
    { origin: "http://localhost:3765", host: "localhost:3765" },
    { referer: "http://localhost:3765/calculateurs?x=1" },
  ])("accepte l'application elle-même : %o", async (entetes) => {
    expect((await appeler(entetes)).status).toBe(200);
  });

  it.each<Record<string, string>>([
    { origin: "https://exemple.fr" },
    { origin: "null" },
    { origin: "" },
    { origin: "http://127.0.0.1:3000" },
    { origin: "https://127.0.0.1:3765" },
    { origin: "http://127.0.0.1:3765.exemple.fr" },
    { referer: "https://exemple.fr/page" },
    { referer: "http://127.0.0.1:3765@exemple.fr/" },
    { referer: "illisible" },
    { origin: "http://127.0.0.1:3765", referer: "https://exemple.fr/" },
    { host: "exemple.fr:3765" },
    { host: "127.0.0.1" },
    { host: "" },
  ])("refuse une autre origine ou un autre hôte : %o", async (entetes) => {
    expect((await appeler(entetes)).status).toBe(403);
  });

  it("refuse un corps trop lourd, annoncé ou non", async () => {
    const lourd = "x".repeat(CORPS_MAX + 1);
    expect((await appeler({}, lourd)).status).toBe(413);
    expect((await appeler({ "content-length": String(CORPS_MAX + 1) })).status).toBe(413);
  });

  it.each(["pas du json", "null", "[]", "{}", '{"demandes":[]}', '{"demandes":"x"}', '{"demandes":[null]}'])(
    "refuse un corps inexploitable : %s",
    async (corps) => {
      const res = await appeler({}, corps);
      expect(res.status).toBe(422);
      expect((await res.json()).detail).toBeTruthy();
    },
  );
});
