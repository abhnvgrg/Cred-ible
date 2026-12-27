/** The limits the backend enforces when a password is set. */
export const MIN_PASSWORD_LENGTH = 12;
const MAX_PASSWORD_LENGTH = 128;

const PREDICTABLE_WORDS = [
  "password", "passw0rd", "p@ssword", "p@ssw0rd", "qwertyuiop", "qwerty", "asdfgh", "zxcvbn", "letmein", "welcome",
  "iloveyou", "admin", "login", "secret", "monkey", "dragon", "football", "cricket", "sunshine", "princess", "india",
  "credible", "cred-ible"
];

const LEVELS = [
  { score: 1, label: "Weak", minBits: 0 },
  { score: 2, label: "Fair", minBits: 40 },
  { score: 3, label: "Good", minBits: 60 },
  { score: 4, label: "Strong", minBits: 80 }
] as const;

export interface PasswordStrength {
  /** Filled segments of the strength bar, from 0 (empty) to 4. */
  score: 0 | 1 | 2 | 3 | 4;
  label: string;
}

// The backend counts characters, while String.length counts an emoji as two.
export function passwordLength(password: string): number {
  return Array.from(password).length;
}

/** Explains why the backend would refuse this password, or returns null when it would accept it. */
export function passwordProblem(password: string): string | null {
  const length = passwordLength(password);
  if (length < MIN_PASSWORD_LENGTH) {
    const missing = MIN_PASSWORD_LENGTH - length;
    return `Your password needs at least ${MIN_PASSWORD_LENGTH} characters. Add ${missing} more.`;
  }
  if (length > MAX_PASSWORD_LENGTH) {
    return `Your password can have at most ${MAX_PASSWORD_LENGTH} characters.`;
  }
  return null;
}

function characterPool(password: string): number {
  let pool = 0;
  if (/[a-z]/.test(password)) pool += 26;
  if (/[A-Z]/.test(password)) pool += 26;
  if (/[0-9]/.test(password)) pool += 10;
  if (/[^a-zA-Z0-9]/.test(password)) pool += 33;
  return pool;
}

/** Counts characters that are hard to guess: repeats, runs such as "1234", and known words add little. */
function unpredictableLength(password: string, personalDetails: string[]): number {
  const personalWords = personalDetails
    .flatMap((detail) => detail.toLowerCase().split(/[^\p{L}\p{N}]+/u))
    .filter((word) => word.length >= 3);

  let remaining = password.toLowerCase();
  for (const word of [...PREDICTABLE_WORDS, ...personalWords].sort((a, b) => b.length - a.length)) {
    remaining = remaining.replaceAll(word, word[0]);
  }

  const codes = Array.from(remaining, (character) => character.codePointAt(0) ?? 0);
  const outsideRuns = codes.filter((code, index) => {
    if (index < 2) return true;
    const step = code - codes[index - 1];
    return Math.abs(step) > 1 || step !== codes[index - 1] - codes[index - 2];
  });
  return Math.min(outsideRuns.length, new Set(outsideRuns).size * 1.5);
}

/** A rough guide for the person choosing a password. Only `passwordProblem` decides what is accepted. */
export function passwordStrength(password: string, personalDetails: string[] = []): PasswordStrength {
  if (!password) return { score: 0, label: "" };
  if (passwordLength(password) < MIN_PASSWORD_LENGTH) return { score: 1, label: "Too short" };

  const bits = unpredictableLength(password, personalDetails) * Math.log2(characterPool(password));
  const { score, label } = LEVELS.filter((level) => bits >= level.minBits).at(-1) ?? LEVELS[0];
  return { score, label };
}
