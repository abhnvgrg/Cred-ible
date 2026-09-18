import { ActionLink, RbiNotice, SurfaceCard, SurfaceTile } from "@/components/ui/primitives";

const signals = [
  ["Income stability · 40%", "Regularity of deposits, months of work history, and the direction of UPI cash flow."],
  ["On-time payments · 40%", "Observed rent, utility, GST, and existing-EMI payment behaviour where those records are available."],
  ["Digital consistency · 20%", "Consistency of recharges and transaction patterns. This is a small supporting signal, never a proxy for identity or social status."],
];

export default function MethodologyPage() {
  return (
    <div className="space-y-6">
      <SurfaceCard>
        <span className="eyebrow">Model card · demo version</span>
        <h1 className="headline mt-4 text-4xl font-extrabold">A score you can inspect.</h1>
        <p className="mt-3 max-w-3xl text-sm leading-relaxed muted sm:text-base">
          Cred-ible is designed for people with thin or no bureau history. It converts consenting financial records into a decision-support score; it does not approve, reject, or price a loan on its own.
        </p>
      </SurfaceCard>

      <section className="grid gap-4 md:grid-cols-3">
        {signals.map(([title, description]) => (
          <SurfaceTile key={title}>
            <h2 className="headline text-xl font-bold">{title}</h2>
            <p className="mt-3 text-sm leading-relaxed muted">{description}</p>
          </SurfaceTile>
        ))}
      </section>

      <SurfaceTile>
        <h2 className="headline text-2xl font-bold">How the assessment is calculated</h2>
        <ol className="mt-4 list-decimal space-y-3 pl-5 text-sm leading-relaxed text-slate-300">
          <li>We derive limited, relevant signals from an uploaded statement or a synthetic demo profile.</li>
          <li>Each group receives a 0–100 signal score. The weighted score is averaged equally with a model trained on synthetic borrowers, then adjusted for data-quality and compliance flags.</li>
          <li>The resulting 0–100 internal value is mapped to a 300–900 display range. The results page shows every group&apos;s weight, contribution, positive factors, and review flags.</li>
        </ol>
      </SurfaceTile>

      <section className="grid gap-4 md:grid-cols-2">
        <SurfaceTile>
          <h2 className="headline text-xl font-bold">What we deliberately do not use</h2>
          <p className="mt-3 text-sm leading-relaxed muted">Religion, caste, gender, precise location, contacts, social-media activity, device contents, and protected characteristics are not scoring inputs. A lender should independently check that any deployment meets applicable consent, privacy, and fair-lending requirements.</p>
        </SurfaceTile>
        <SurfaceTile>
          <h2 className="headline text-xl font-bold">Limits and safeguards</h2>
          <p className="mt-3 text-sm leading-relaxed muted">Statements can be incomplete, cash-heavy work can be underrepresented, and transaction patterns may reflect seasonality rather than ability to repay. Low confidence or compliance flags should trigger human review—not an automatic adverse decision. This repository uses synthetic personas and generated statements; it contains no real borrower records.</p>
        </SurfaceTile>
      </section>

      <div className="flex flex-wrap gap-3">
        <ActionLink href="/intake" className="text-sm">Start an assessment</ActionLink>
        <ActionLink href="/persona-selection" variant="secondary" className="text-sm">Explore synthetic examples</ActionLink>
      </div>

      <RbiNotice disclaimer="Cred-ible is a portfolio project and decision-support prototype, not a credit bureau, lender, or automated lending decision-maker." retention="Uploaded data should be handled under explicit consent and a defined retention policy; the included demos use generated data only." />
    </div>
  );
}
