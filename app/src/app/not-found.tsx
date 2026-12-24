import Link from "next/link";
import { Card } from "@/components/ui/Card";
import { EmptyState } from "@/components/ui/EmptyState";
import { Page } from "@/components/ui/Page";

export default function Introuvable() {
  return (
    <Page>
      <Card>
        <EmptyState
          titre="Cette page n'existe pas."
          action={<Link href="/" className="text-body font-medium text-accent hover:text-accent-ink">Revenir aux calculateurs</Link>}
        />
      </Card>
    </Page>
  );
}
