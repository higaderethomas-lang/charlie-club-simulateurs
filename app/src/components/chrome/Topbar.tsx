import Link from "next/link";

export function Topbar() {
  return (
    <header className="fixed inset-x-0 top-0 z-30 flex h-14 items-center border-b border-line bg-paper px-4 sm:px-8 md:left-[88px]">
      <Link href="/" className="tap-32 rounded-sm text-title font-medium text-ink">
        Calculateurs du Club
      </Link>
    </header>
  );
}
