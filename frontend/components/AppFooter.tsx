import Link from "next/link";

export function AppFooter() {
  return (
    <footer className="border-t border-outline-variant/30 bg-slate-950/70">
      <div className="mx-auto flex w-full max-w-[1180px] flex-col gap-4 px-5 py-8 text-sm md:flex-row md:items-center md:justify-between">
        <div>
          <Link href="/" className="text-lg font-bold text-indigo-200">Cred-ible</Link>
          <p className="mt-1 max-w-xl text-xs leading-relaxed text-slate-400">An explainable alternative-credit assessment portfolio project. Synthetic demos only; not a lender or credit bureau.</p>
        </div>
        <nav aria-label="Footer" className="flex flex-wrap gap-x-5 gap-y-2 text-slate-300">
          <Link href="/intake" className="hover:text-white">Assessment</Link>
          <Link href="/persona-selection" className="hover:text-white">Synthetic demos</Link>
          <Link href="/what-if" className="hover:text-white">What-if simulator</Link>
          <Link href="/methodology" className="hover:text-white">Methodology</Link>
          <a href="https://github.com/abhnvgrg/Cred-ible" className="hover:text-white">Source</a>
        </nav>
      </div>
    </footer>
  );
}
