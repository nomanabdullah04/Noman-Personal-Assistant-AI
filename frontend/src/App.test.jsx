import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App, { NAV_ITEMS } from "./App";

describe("Noman's Personal AI Assistant Owner Dashboard", () => {
  beforeEach(() => {
    window.sessionStorage.clear();
    vi.restoreAllMocks();
  });

  it("renders owner login gate when unauthenticated", () => {
    render(<App />);
    expect(screen.getByText(/Private Owner Dashboard/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Owner Username/i)).toBeInTheDocument();
    expect(screen.getByLabelText(/Owner Password/i)).toBeInTheDocument();
  });

  it("authenticates owner, renders all 11 dashboard sections, and displays overview + pending approvals", async () => {
    const fetchMock = vi.fn(async (url, opts) => {
      if (url.endsWith("/api/admin/auth/login")) {
        return new Response(JSON.stringify({ access_token: "mock.jwt.token", token_type: "bearer" }), {
          status: 200,
        });
      }
      if (url.endsWith("/api/admin/auth/me")) {
        expect(opts.headers.Authorization).toBe("Bearer mock.jwt.token");
        return new Response(JSON.stringify({ owner_id: "vaiya_noman", authenticated: true }), {
          status: 200,
        });
      }
      if (url.endsWith("/api/admin/overview")) {
        return new Response(
          JSON.stringify({
            total_contacts: 12,
            total_messages: 48,
            pending_approvals_count: 2,
            awaiting_agreement_count: 1,
            approved_schedules_count: 3,
            active_collecting_count: 1,
            ai_primary_provider: "groq",
            ai_fallback_provider: "ollama",
            whatsapp_configured: false,
          }),
          { status: 200 }
        );
      }
      if (url.includes("/api/admin/tuition-requests")) {
        return new Response(
          JSON.stringify([
            {
              id: 7,
              contact_id: 2,
              student_name: "Ayaan",
              class_level: "HSC",
              institution: "Dhaka College",
              subjects: "Physics",
              preferred_days: "Sat, Mon",
              preferred_time: "5:00 PM",
              proposed_days: null,
              proposed_time: null,
              location: "Dhanmondi",
              teaching_mode: "offline",
              notes: null,
              status: "pending_approval",
              missing_fields: [],
              approvals: [],
              created_at: "2026-12-08T00:00:00Z",
              updated_at: "2026-12-08T00:00:00Z",
            },
          ]),
          { status: 200 }
        );
      }
      return new Response(JSON.stringify([]), { status: 200 });
    });

    vi.stubGlobal("fetch", fetchMock);

    render(<App />);
    fireEvent.change(screen.getByLabelText(/Owner Username/i), { target: { value: "vaiya_noman" } });
    fireEvent.change(screen.getByLabelText(/Owner Password/i), { target: { value: "secret" } });
    fireEvent.click(screen.getByRole("button", { name: /Sign In/i }));

    await waitFor(() => {
      expect(screen.getByText("Owner Authenticated")).toBeInTheDocument();
    });

    expect(NAV_ITEMS).toHaveLength(11);
    for (const item of NAV_ITEMS) {
      expect(screen.getByRole("button", { name: item.label })).toBeInTheDocument();
    }

    expect(await screen.findByText("12")).toBeInTheDocument();
    expect(screen.getByText("48")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Pending Approvals" }));
    expect(await screen.findByText(/Request #7 — Ayaan/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve" })).toBeEnabled();
  });
});
