"use client";

import { Eye, EyeOff } from "lucide-react";
import { useId, useState, type ReactNode } from "react";
import { MIN_PASSWORD_LENGTH, passwordLength, passwordStrength } from "@/lib/password";

interface PasswordFieldProps {
  label: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete: "current-password" | "new-password";
  className?: string;
  /** Help shown under the input and read out with it. */
  children?: ReactNode;
}

export function PasswordField({ label, value, onChange, autoComplete, className = "", children }: PasswordFieldProps) {
  const id = useId();
  const [visible, setVisible] = useState(false);
  const helpId = `${id}-help`;
  const ToggleIcon = visible ? EyeOff : Eye;

  return (
    <div className={`form-label ${className}`}>
      <label htmlFor={id}>{label}</label>
      <div className="relative">
        <input
          id={id}
          type={visible ? "text" : "password"}
          className="form-input pr-11"
          value={value}
          onChange={(event) => onChange(event.target.value)}
          autoComplete={autoComplete}
          aria-describedby={children ? helpId : undefined}
          required
        />
        <button
          type="button"
          onClick={() => setVisible((previous) => !previous)}
          className="absolute right-3 top-1/2 -translate-y-1/2 text-slate-400 transition-colors hover:text-white"
          aria-label={`${visible ? "Hide" : "Show"} ${label.toLowerCase()}`}
          aria-pressed={visible}
        >
          <ToggleIcon size={18} aria-hidden="true" />
        </button>
      </div>
      {children ? <div id={helpId} className="font-normal">{children}</div> : null}
    </div>
  );
}

const SEGMENT_COLORS = ["", "bg-red-500", "bg-amber-500", "bg-lime-500", "bg-emerald-500"];

interface NewPasswordFieldsProps {
  label: string;
  password: string;
  confirmation: string;
  onPasswordChange: (value: string) => void;
  onConfirmationChange: (value: string) => void;
  /** Name, email and similar details that make a password easy to guess. */
  personalDetails?: string[];
}

/** A new password with its rules and strength bar, and the field that confirms it. */
export function NewPasswordFields({
  label,
  password,
  confirmation,
  onPasswordChange,
  onConfirmationChange,
  personalDetails
}: NewPasswordFieldsProps) {
  const length = passwordLength(password);
  const longEnough = length >= MIN_PASSWORD_LENGTH;
  const { score, label: strengthLabel } = passwordStrength(password, personalDetails);
  const matches = password === confirmation;

  return (
    <>
      <PasswordField label={label} value={password} onChange={onPasswordChange} autoComplete="new-password">
        <div className="mb-2 mt-1 flex items-center gap-3">
          <div className="grid flex-1 grid-cols-4 gap-1" aria-hidden="true">
            {[1, 2, 3, 4].map((segment) => (
              <span
                key={segment}
                className={`h-1.5 rounded-full transition-colors ${segment <= score ? SEGMENT_COLORS[score] : "bg-surface-raise"}`}
              />
            ))}
          </div>
          <span className="min-w-16 text-right text-xs font-semibold text-slate-300" role="status">
            {strengthLabel ? <><span className="sr-only">Password strength: </span>{strengthLabel}</> : null}
          </span>
        </div>
        <ul className="space-y-1 text-xs text-slate-400">
          <li className={longEnough ? "text-emerald-700 dark:text-emerald-300" : undefined}>
            {longEnough ? "✓" : "•"} Use at least {MIN_PASSWORD_LENGTH} characters
            {length > 0 && !longEnough ? ` (${length} so far)` : null}
          </li>
          <li>• Make it stronger with a few unrelated words, or a mix of letters, numbers and symbols</li>
          <li>• Avoid your name, email, or runs like 1234</li>
        </ul>
      </PasswordField>
      <PasswordField
        label="Confirm password"
        value={confirmation}
        onChange={onConfirmationChange}
        autoComplete="new-password"
      >
        {confirmation ? (
          <p className={`text-xs ${matches ? "text-emerald-700 dark:text-emerald-300" : "text-slate-400"}`}>
            {matches ? "✓ Passwords match" : "Passwords do not match yet"}
          </p>
        ) : null}
      </PasswordField>
    </>
  );
}
