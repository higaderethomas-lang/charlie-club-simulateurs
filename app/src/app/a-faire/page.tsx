import type { Metadata } from "next";
import { EcranAFaire } from "@/components/clients/AFaire";
import { Page } from "@/components/ui/Page";

export const metadata: Metadata = { title: "À faire" };

export default function PageAFaire() {
  return (
    <Page large>
      <h1 className="mb-2 text-display text-ink">À faire chez mes clients</h1>
      <EcranAFaire />
    </Page>
  );
}
