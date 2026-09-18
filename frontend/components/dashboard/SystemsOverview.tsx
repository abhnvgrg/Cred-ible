import { ActionLink, SurfaceTile } from "@/components/ui/primitives";

export function SystemsOverview() {
  return (
    <div className="mx-auto max-w-3xl py-8 text-slate-200">
      <SurfaceTile className="p-7 sm:p-10">
        <span className="eyebrow">No assessment selected</span>
        <h1 className="headline mt-5 text-3xl font-extrabold sm:text-4xl">Start with a borrower&apos;s real financial rhythm.</h1>
        <p className="mt-3 max-w-2xl text-sm leading-relaxed muted sm:text-base">
          Upload a bank statement or open a clearly labelled synthetic demo. We&apos;ll show the score, the signals used,
          and the factors a lender should review before making a decision.
        </p>
        <div className="mt-7 flex flex-wrap gap-3">
          <ActionLink href="/intake" className="text-sm">Upload a statement</ActionLink>
          <ActionLink href="/persona-selection" variant="secondary" className="text-sm">Try synthetic examples</ActionLink>
          <ActionLink href="/methodology" variant="ghost" className="text-sm">See scoring methodology</ActionLink>
        </div>
      </SurfaceTile>
    </div>
  );
}
