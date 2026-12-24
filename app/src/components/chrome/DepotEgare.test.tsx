import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { DepotEgare } from "./DepotEgare";

afterEach(cleanup);

const fichiers = () => ({ dataTransfer: { types: ["Files"], files: [new File(["a"], "avis.pdf")], dropEffect: "copy" } });

it("un fichier lâché à côté de la zone de dépôt ne remplace pas la page", () => {
  render(<DepotEgare />);
  // `fireEvent` rend faux quand le geste du navigateur est annulé.
  expect(fireEvent.dragOver(document.body, fichiers())).toBe(false);
  expect(fireEvent.drop(document.body, fichiers())).toBe(false);
});

it("laisse glisser du texte dans un champ", () => {
  render(<><DepotEgare /><input aria-label="Nom" /></>);
  expect(fireEvent.drop(screen.getByLabelText("Nom"), { dataTransfer: { types: ["text/plain"] } })).toBe(true);
});

it("ne gêne pas la zone de dépôt, et cesse d'écouter en partant", () => {
  const recu = vi.fn();
  const { unmount } = render(<><DepotEgare /><div data-testid="zone" onDragOver={(e) => e.preventDefault()} onDrop={(e) => { e.preventDefault(); recu(e.dataTransfer.files.length); }} /></>);
  const survol = fichiers();
  fireEvent.dragOver(screen.getByTestId("zone"), survol);
  expect(survol.dataTransfer.dropEffect).toBe("copy");
  fireEvent.drop(screen.getByTestId("zone"), fichiers());
  expect(recu).toHaveBeenCalledWith(1);
  unmount();
  expect(fireEvent.drop(document.body, fichiers())).toBe(true);
});
