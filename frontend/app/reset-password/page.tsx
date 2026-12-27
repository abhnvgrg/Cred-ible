"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { type FormEvent, Suspense, useState } from "react";
import { NewPasswordFields } from "@/components/PasswordField";
import { SurfaceCard } from "@/components/ui/primitives";
import { apiFetch } from "@/lib/api";
import { passwordProblem } from "@/lib/password";

function ResetPasswordForm() {
  const token = useSearchParams().get("token") ?? "";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    setMessage(null);
    const problem = token ? passwordProblem(password) : null;
    if (problem) {
      setError(problem);
      return;
    }
    if (token && password !== confirmPassword) {
      setError("The passwords do not match.");
      return;
    }
    setSubmitting(true);
    try {
      if (token) {
        await apiFetch("/auth/password-reset/confirm", { method: "POST", body: JSON.stringify({ token, new_password: password }) });
        setMessage("Your password has been updated. You can now sign in.");
      } else {
        const response = await apiFetch<{ message: string }>("/auth/password-reset/request", { method: "POST", body: JSON.stringify({ work_email: email.trim() }) });
        setMessage(response.message);
      }
    } catch (requestError) {
      setError(requestError instanceof Error ? requestError.message : "We could not complete that request.");
    } finally {
      setSubmitting(false);
    }
  };

  const completingReset = Boolean(token);
  return (
    <SurfaceCard className="mx-auto max-w-md">
      <h1 className="headline text-3xl font-extrabold">{completingReset ? "Choose a new password" : "Reset your password"}</h1>
      <p className="mt-2 text-sm muted">{completingReset ? "Pick a password you do not use anywhere else." : "Enter your workspace email. If it is registered, we’ll send a one-time reset link."}</p>
      <form className="mt-6 space-y-4" onSubmit={submit}>
        {!completingReset ? <label className="form-label">Email address<input className="form-input" type="email" placeholder="e.g. name@company.com" value={email} onChange={(event) => setEmail(event.target.value)} required /></label> : null}
        {completingReset ? (
          <NewPasswordFields
            label="New password"
            password={password}
            confirmation={confirmPassword}
            onPasswordChange={(value) => {
              setError(null);
              setPassword(value);
            }}
            onConfirmationChange={setConfirmPassword}
          />
        ) : null}
        <button className="btn-primary w-full" disabled={submitting}>{submitting ? "Please wait..." : completingReset ? "Update password" : "Send reset link"}</button>
      </form>
      {message ? <p className="mt-4 text-sm text-emerald-700 dark:text-emerald-200">{message}</p> : null}
      {error ? <p className="mt-4 text-sm text-red-700 dark:text-red-200">{error}</p> : null}
      <Link href="/login" className="mt-6 inline-block text-sm text-indigo-200 hover:text-white">Back to sign in</Link>
    </SurfaceCard>
  );
}

export default function ResetPasswordPage() {
  return (
    <Suspense fallback={<SurfaceCard className="mx-auto max-w-md">Loading...</SurfaceCard>}>
      <ResetPasswordForm />
    </Suspense>
  );
}
