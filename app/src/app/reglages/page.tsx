import type { Metadata } from "next";
import { EcranReglages } from "@/components/reglages/EcranReglages";
import { Page } from "@/components/ui/Page";

export const metadata: Metadata = { title: "Réglages" };

export default function Reglages() {
  return (
    <Page>
      <h1 className="mb-6 text-display text-ink">Réglages</h1>
      <EcranReglages />
    </Page>
  );
}
