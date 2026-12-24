import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { aUnLibelle, libelleDuChoix } from "./libelles-choix";

const RACINE = join(process.cwd(), "..");
const PYTHON = join(RACINE, ".venv/bin/python");
const LIRE = `
import json
from calculateurs_charlie.boite_a_outils.catalogue import CALCULATEURS
print(json.dumps([[c.cle, ch.cle, list(ch.choix)] for c in CALCULATEURS for ch in c.champs if ch.choix]))`;

// Le catalogue vit dans le moteur, en Python : ce test se passe s'il n'est pas installé.
describe.skipIf(!existsSync(PYTHON))("le catalogue du moteur", () => {
  it("n'a aucune réponse sans libellé", () => {
    const sortie = execFileSync(PYTHON, ["-c", LIRE], { cwd: RACINE, env: { ...process.env, PYTHONPATH: "moteur" } });
    const champs = JSON.parse(String(sortie)) as [string, string, string[]][];
    expect(champs.length).toBeGreaterThan(50);
    const oublies = champs.flatMap(([calcul, cle, choix]) => choix.filter((c) => !aUnLibelle(c)).map((c) => `${calcul}.${cle} : ${c}`));
    expect(oublies).toEqual([]);
  }, 60_000);
});

describe("libelleDuChoix", () => {
  it("précise ce qu'un code court laisse deviner", () => {
    expect(libelleDuChoix("primes_apres_septembre_2017", "non")).toBe("Non, toutes avant");
    expect(libelleDuChoix("parent_isole", "non")).toBe("Non");
    expect(libelleDuChoix("pret_2_type_differe", "total")).toBe("Total, intérêts capitalisés");
    expect(libelleDuChoix("mode", "total")).toBe("Rachat total");
  });

  it("dit « du privé » là où un autre régime de retraite existe, pas face à un simple indépendant", () => {
    expect(libelleDuChoix("statut", "salarie", ["salarie", "tns"])).toBe("Salarié");
    expect(libelleDuChoix("statut", "salarie", ["salarie", "fonctionnaire"])).toBe("Salarié du privé");
    // Rachat de trimestres.
    expect(libelleDuChoix("statut", "salarie", ["salarie", "independant"])).toBe("Salarié du privé");
  });
});
