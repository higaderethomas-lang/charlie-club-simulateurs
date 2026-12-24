import type { Metadata } from "next";
import { Page } from "@/components/ui/Page";
import { EcranVerifications } from "@/components/verifications/EcranVerifications";

export const metadata: Metadata = { title: "Vérifications" };

export default function Verifications() {
  return <Page><EcranVerifications /></Page>;
}
