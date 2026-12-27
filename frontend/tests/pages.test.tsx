import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { AppHeader } from "@/components/AppHeader";
import { SystemsOverview } from "@/components/dashboard/SystemsOverview";
import IntakePage from "@/app/intake/page";
import CreditDashboardPage from "@/app/credit-dashboard/page";
import LoginPage from "@/app/login/page";
import ProcessingPage from "@/app/processing/page";
import RegisterPage from "@/app/register/page";
import ResetPasswordPage from "@/app/reset-password/page";
import WhatIfPage from "@/app/what-if/page";
import { loadSessionToken } from "@/lib/auth";
import { loadOfflinePersonaPayload, scoreBorrowerOffline } from "@/lib/offline-score";
import { loadScoreResult, saveIntakePayload, saveScoreResult } from "@/lib/scoring";
import { jsonResponse, mockBackend, requestsTo, signIn } from "./helpers";

const navigation = vi.hoisted(() => ({
  search: "",
  router: { push: vi.fn(), replace: vi.fn(), refresh: vi.fn() }
}));

vi.mock("next/navigation", () => ({
  useRouter: () => navigation.router,
  usePathname: () => "/intake",
  useSearchParams: () => new URLSearchParams(navigation.search)
}));

beforeEach(() => {
  navigation.search = "";
  Object.values(navigation.router).forEach((method) => method.mockReset());
});

describe("signed-out visitors", () => {
  it("are asked to sign in before uploading a statement", () => {
    render(<IntakePage />);
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login?next=%2Fintake");
    expect(screen.queryByRole("button", { name: "See assessment" })).not.toBeInTheDocument();
  });

  it("are asked to sign in before simulating, without a failing request", async () => {
    const backend = mockBackend(() => jsonResponse({}, 401));
    render(<WhatIfPage />);
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login?next=%2Fwhat-if");
    await new Promise((resolve) => setTimeout(resolve, 350));
    expect(backend).not.toHaveBeenCalled();
  });

  it("see a sign-in link in the header", () => {
    render(<AppHeader />);
    expect(screen.getByRole("link", { name: "Partner login" })).toBeInTheDocument();
  });
});

describe("signing in and out", () => {
  it("returns to the page that asked for it", async () => {
    navigation.search = "next=%2Fwhat-if";
    mockBackend((path) =>
      path === "/health"
        ? jsonResponse({ status: "ok" })
        : jsonResponse({ session_token: "fresh", message: "Signed in successfully." })
    );
    render(<LoginPage />);
    await userEvent.type(screen.getByLabelText("Email address"), "test@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "a-long-password");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => expect(navigation.router.push).toHaveBeenCalledWith("/what-if"));
    expect(loadSessionToken()).toBe("fresh");
  });

  it("signs out even when the backend rejects the session", async () => {
    signIn();
    mockBackend((path) => jsonResponse({}, path === "/health" ? 200 : 401));
    render(<AppHeader />);
    await userEvent.click(screen.getByRole("button", { name: "Sign out" }));

    expect(await screen.findByRole("link", { name: "Partner login" })).toBeInTheDocument();
    expect(loadSessionToken()).toBeNull();
  });
});

describe("statement upload", () => {
  it("rejects files that are not PDF or CSV", async () => {
    signIn();
    const backend = mockBackend(() => jsonResponse({}));
    const { container } = render(<IntakePage />);
    await userEvent.type(screen.getByLabelText("Full name"), "Raju");
    await userEvent.upload(
      container.querySelector<HTMLInputElement>('input[type="file"]')!,
      new File(["x"], "statement.docx"),
      { applyAccept: false }
    );
    await userEvent.click(screen.getByRole("button", { name: "See assessment" }));

    expect(screen.getByText("Please choose a PDF or CSV bank statement.")).toBeInTheDocument();
    expect(requestsTo(backend, "/parse/statement")).toBe(0);
  });
});

describe("scoring", () => {
  it("falls back to a labelled offline estimate when the backend fails", async () => {
    navigation.search = "persona=raju";
    mockBackend((path) => (path === "/health" ? jsonResponse({}) : jsonResponse({}, 503)));
    render(<ProcessingPage />);

    await waitFor(() => expect(navigation.router.replace).toHaveBeenCalledWith("/credit-dashboard"));
    expect(loadScoreResult()).toMatchObject({ fallbackUsed: true, borrowerName: "Raju" });
  });

  it("asks for sign-in and keeps the statement when the session has expired", async () => {
    signIn();
    navigation.search = "source=intake";
    saveIntakePayload(loadOfflinePersonaPayload("priya")!);
    mockBackend((path) => (path === "/health" ? jsonResponse({}) : jsonResponse({}, 401)));
    render(<ProcessingPage />);

    expect(await screen.findByRole("link", { name: "Sign in" })).toHaveAttribute(
      "href",
      "/login?next=%2Fai-processing%3Fsource%3Dintake"
    );
    expect(loadScoreResult()).toBeNull();
    expect(window.sessionStorage.getItem("cred-ible:intake-payload:v1")).not.toBeNull();
  });
});

it("does not send a new password that was mistyped", async () => {
  navigation.search = "token=a-reset-token";
  const backend = mockBackend(() => jsonResponse({}));
  render(<ResetPasswordPage />);
  await userEvent.type(screen.getByLabelText("New password"), "a-long-password-1");
  await userEvent.type(screen.getByLabelText("Confirm password"), "a-long-password-2");
  await userEvent.click(screen.getByRole("button", { name: "Update password" }));

  expect(screen.getByText("The passwords do not match.")).toBeInTheDocument();
  expect(backend).not.toHaveBeenCalled();
});

describe("creating an account", () => {
  const fillForm = async (password: string) => {
    await userEvent.type(screen.getByLabelText("Full name"), "Test User");
    await userEvent.type(screen.getByLabelText("Work email"), "test@example.com");
    await userEvent.type(screen.getByLabelText("Organization"), "Acme");
    await userEvent.type(screen.getByLabelText("Password"), password);
    await userEvent.type(screen.getByLabelText("Confirm password"), password);
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
  };

  it("explains a short password without asking the backend", async () => {
    const backend = mockBackend(() => jsonResponse({}));
    render(<RegisterPage />);
    await fillForm("short-pw");

    expect(screen.getByText("Your password needs at least 12 characters. Add 4 more.")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Too short");
    expect(backend).not.toHaveBeenCalled();
  });

  it("shows the backend's own explanation as it was written", async () => {
    mockBackend((path) =>
      path === "/health" ? jsonResponse({}) : jsonResponse({ detail: "An account with that email already exists." }, 400)
    );
    render(<RegisterPage />);
    await fillForm("a-long-password");

    expect(await screen.findByText("An account with that email already exists.")).toBeInTheDocument();
  });
});

it("treats a password too short for any account as a wrong password", async () => {
  mockBackend((path) =>
    path === "/health"
      ? jsonResponse({})
      : jsonResponse({ detail: [{ msg: "String should have at least 12 characters" }] }, 422)
  );
  render(<LoginPage />);
  await userEvent.type(screen.getByLabelText("Email address"), "test@example.com");
  await userEvent.type(screen.getByLabelText("Password"), "short");
  await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

  expect(await screen.findByText("Incorrect email or password.")).toBeInTheDocument();
});

it("leads from a score to the what-if simulator", () => {
  saveScoreResult({
    response: scoreBorrowerOffline(loadOfflinePersonaPayload("raju")!),
    source: "persona",
    persona: "raju",
    borrowerName: "Raju",
    generatedAt: "2026-01-01T00:00:00.000Z"
  });
  render(<CreditDashboardPage />);
  expect(screen.getByRole("link", { name: "Open what-if simulator" })).toHaveAttribute("href", "/what-if");
});

it("shows no invented figures before the first assessment", () => {
  const { container } = render(<SystemsOverview />);
  expect(container).not.toHaveTextContent(/\d/);
});
