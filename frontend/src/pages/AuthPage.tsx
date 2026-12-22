import React, { useState } from "react";
import { Navigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { Brand } from "../components/Brand";

export function AuthPage() {
  const { user, login, register } = useAuth();
  const { notify } = useToast();
  const [mode, setMode] = useState<"login" | "register">("login");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [orgName, setOrgName] = useState("");

  if (user) {
    return <Navigate to="/" replace />;
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSubmitting(true);
    try {
      if (mode === "login") {
        await login(email, password);
        notify("Signed in.", "success");
      } else {
        await register({
          organisation_name: orgName,
          full_name: fullName,
          email,
          password,
        });
        notify("Organisation registered.", "success");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="auth-page">
      <Brand />
      <div className="auth-card">
          <h1>{mode === "login" ? "Sign in" : "Register your organisation"}</h1>
          <p>
            {mode === "login"
              ? "Use the account your organisation gave you."
              : "You will be the administrator and can add sites and colleagues next."}
          </p>

          {error && <div className="alert alert-danger" role="alert">{error}</div>}

          <form onSubmit={handleSubmit}>
            {mode === "register" && (
              <>
                <div className="field">
                  <label>Organisation name</label>
                  <input
                    className="input"
                    required
                    minLength={2}
                    value={orgName}
                    onChange={(e) => setOrgName(e.target.value)}
                  />
                </div>
                <div className="field">
                  <label>Your full name</label>
                  <input
                    className="input"
                    required
                    minLength={2}
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                  />
                </div>
              </>
            )}

            <div className="field">
              <label>Email</label>
              <input
                className="input"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </div>

            <div className="field">
              <label>Password</label>
              <input
                className="input"
                type="password"
                required
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                minLength={mode === "register" ? 8 : 1}
                placeholder={mode === "register" ? "Minimum 8 characters" : ""}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>

            <button
              className="btn btn-primary"
              type="submit"
              disabled={submitting}
              style={{ marginTop: 6, padding: "10px 16px" }}
            >
              {submitting
                ? "Please wait..."
                : mode === "login"
                ? "Sign in"
                : "Register organisation"}
            </button>
          </form>
          <p className="auth-switch">
            {mode === "login" ? "New to Teamsource? " : "Already registered? "}
            <button type="button" className="link-btn" onClick={() => { setMode(mode === "login" ? "register" : "login"); setError(null); }}>
              {mode === "login" ? "Register an organisation" : "Sign in"}
            </button>
          </p>
      </div>
    </div>
  );
}
