import { ActionLink, SurfaceCard } from "@/components/ui/primitives";
import { authLink } from "@/lib/auth";

export function SignInPrompt({
  title,
  description,
  nextPath
}: {
  title: string;
  description: string;
  nextPath: string;
}) {
  return (
    <SurfaceCard>
      <h2 className="headline text-2xl font-bold">{title}</h2>
      <p className="mt-2 max-w-2xl text-sm muted">{description}</p>
      <div className="mt-5 flex flex-wrap gap-3">
        <ActionLink href={authLink("/login", nextPath)} className="text-sm">
          Sign in
        </ActionLink>
        <ActionLink href={authLink("/register", nextPath)} variant="secondary" className="text-sm">
          Create account
        </ActionLink>
        <ActionLink href="/persona-selection" variant="ghost" className="text-sm">
          Try a synthetic demo
        </ActionLink>
      </div>
    </SurfaceCard>
  );
}
