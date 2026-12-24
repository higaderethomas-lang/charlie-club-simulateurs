import { EcranCalculateur } from "@/components/calculateur/EcranCalculateur";
import { Page } from "@/components/ui/Page";

export default async function PageDuCalculateur({ params }: { params: Promise<{ cle: string }> }) {
  const { cle } = await params;
  return (
    <Page large>
      <EcranCalculateur cle={cle} />
    </Page>
  );
}
