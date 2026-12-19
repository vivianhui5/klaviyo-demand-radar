import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type ReactNode, type SyntheticEvent, useState } from "react";
import { api, ApiError } from "../../api/client";
import { Button } from "../ui/Button";
import "./AccessGate.css";

/**
 * Asks for the shared access code when the server has one (the hosted demo).
 * The server answers with a cookie, so the code is typed once per browser.
 * Locally no code is set and the app renders straight away.
 */
export function AccessGate({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const access = useQuery({ queryKey: ["access"], queryFn: api.access, staleTime: Infinity });
  const [code, setCode] = useState("");
  const unlock = useMutation({
    mutationFn: api.unlock,
    onSuccess: () => queryClient.setQueryData(["access"], { required: true, granted: true }),
  });

  // An older server without the gate (or a network blip) shouldn't lock anyone out:
  // the pages show their own errors.
  if (access.isPending) return null;
  if (!access.data?.required || access.data.granted) return <>{children}</>;

  const submit = (event: SyntheticEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (code.trim()) unlock.mutate(code);
  };
  const error =
    unlock.error instanceof ApiError && unlock.error.status === 401
      ? "That code isn't right. Check it and try again."
      : unlock.error
        ? "Couldn't reach the server. Try again."
        : null;

  return (
    <main className="gate">
      <form className="gate-card" onSubmit={submit}>
        <div className="gate-brand">k:inventory</div>
        <h1>Enter the access code</h1>
        <p>This demo is connected to a live Klaviyo account, so it's behind a code.</p>
        <label htmlFor="gate-code">Access code</label>
        <input
          id="gate-code"
          type="password"
          autoComplete="current-password"
          autoFocus
          value={code}
          onChange={(e) => {
            setCode(e.target.value);
          }}
          aria-invalid={!!error}
          aria-describedby={error ? "gate-error" : undefined}
        />
        {error && (
          <p id="gate-error" className="gate-error" role="alert">
            {error}
          </p>
        )}
        <Button type="submit" variant="primary" disabled={!code.trim() || unlock.isPending}>
          {unlock.isPending ? "Checking…" : "Continue"}
        </Button>
      </form>
    </main>
  );
}
