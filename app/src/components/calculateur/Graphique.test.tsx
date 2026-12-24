import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import type { Graphique as Donnees } from "@/lib/api";
import { Graphique } from "./Graphique";

afterEach(cleanup);

const base: Donnees = {
  titre: "Capital au fil des années", nature: "aire", abscisses: ["2026", "2027", "2028"],
  series: [{ libelle: "Capital", valeurs: [1000, 2000, 3500] }, { libelle: "Versements", valeurs: [900, null, 2700] }],
  unite: "eur", lecture: "Avant fiscalité.", repere: null, repere_libelle: "",
};
const texte = (e: Element | null) => (e?.textContent ?? "").replace(/\s/g, " ");
const curseur = () => screen.getByRole("slider", { name: /Capital au fil des années/ });

describe("Graphique", () => {
  it("porte un titre, sa phrase de lecture et un résumé pour les lecteurs d'écran", () => {
    render(<Graphique {...base} />);
    const figure = screen.getByRole("figure", { name: "Capital au fil des années" });
    expect(screen.getByText("Avant fiscalité.")).toBeTruthy();
    const resume = document.getElementById(figure.getAttribute("aria-describedby")!);
    expect(texte(resume)).toContain("2026 : 1 000 €");
  });

  it("donne la valeur exacte au survol", () => {
    const { container } = render(<Graphique {...base} />);
    fireEvent.pointerEnter(container.querySelectorAll("[data-zone]")[1]);
    expect(texte(container.querySelector("[data-infobulle]"))).toBe("2027Capital2 000 €Versementspas de valeur");
    fireEvent.pointerLeave(curseur(), { pointerType: "mouse" });
    expect(container.querySelector("[data-infobulle]")).toBeNull();
  });

  it("nomme l'année au survol et signale un axe qui ne part pas de zéro", () => {
    const { container } = render(<Graphique {...base} nature="courbe" abscisses={["1", "2", "3"]} series={[{ libelle: "Capital", valeurs: [3000, 3200, 3500] }]} />);
    fireEvent.pointerEnter(container.querySelectorAll("[data-zone]")[1]);
    expect(texte(container.querySelector("[data-infobulle]"))).toContain("Année 2");
    expect(curseur().getAttribute("aria-valuetext")).toContain("Année 2.");
    expect(screen.getByText("L'axe des valeurs ne part pas de zéro.")).toBeTruthy();
  });

  it("se parcourt au clavier", () => {
    const { container } = render(<Graphique {...base} />);
    fireEvent.focus(curseur());
    expect(texte(container.querySelector("[data-infobulle]"))).toContain("2026");
    fireEvent.keyDown(curseur(), { key: "ArrowRight" });
    expect(curseur().getAttribute("aria-valuetext")!.replace(/\s/g, " ")).toBe("2027. Capital : 2 000 €, Versements : pas de valeur");
    fireEvent.keyDown(curseur(), { key: "End" });
    fireEvent.keyDown(curseur(), { key: "ArrowRight" });
    expect(curseur().getAttribute("aria-valuenow")).toBe("3");
    fireEvent.keyDown(curseur(), { key: "Escape" });
    expect(container.querySelector("[data-infobulle]")).toBeNull();
  });

  it("ne met une légende que s'il y a plusieurs séries ou un repère", () => {
    const { container, rerender } = render(<Graphique {...base} />);
    expect(container.querySelectorAll("[data-legende] li")).toHaveLength(2);
    rerender(<Graphique {...base} series={base.series.slice(0, 1)} />);
    expect(container.querySelector("[data-legende]")).toBeNull();
    rerender(<Graphique {...base} series={base.series.slice(0, 1)} repere={3600} repere_libelle="Revenu à maintenir" />);
    expect(texte(container.querySelector("[data-legende]"))).toBe("Revenu à maintenir : 3 600 €");
    rerender(<Graphique {...base} series={base.series.slice(0, 1)} repere={3600} repere_libelle={"Meilleur partage : 3\u202f600\u00a0€"} />);
    expect(texte(container.querySelector("[data-legende]"))).toBe("Meilleur partage : 3 600 €");
  });

  it.each(["aire", "courbe", "colonnes", "barres", "colonnes_empilees"])("dessine un seul point, même négatif, en %s", (nature) => {
    const { container } = render(<Graphique {...base} nature={nature} abscisses={["2026"]} series={[{ libelle: "Capital", valeurs: [-12] }]} />);
    expect(container.querySelectorAll("[data-marque]").length).toBeGreaterThan(0);
    expect(container.innerHTML).not.toMatch(/NaN|Infinity|undefined/);
  });

  it("ne dessine rien sans donnée", () => {
    const { container } = render(<Graphique {...base} abscisses={[]} series={[]} />);
    expect(container.innerHTML).toBe("");
  });
});
