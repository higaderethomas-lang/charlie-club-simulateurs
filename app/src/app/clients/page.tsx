import type { Metadata } from "next";
import { ListeClients } from "@/components/clients/ListeClients";
import { Page } from "@/components/ui/Page";

export const metadata: Metadata = { title: "Clients" };

export default function Clients() {
  return <Page><ListeClients /></Page>;
}
