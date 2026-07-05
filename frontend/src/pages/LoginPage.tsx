import { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { saveAuth } from "../lib/auth";
import { apiFetch, type AuthResponse } from "../lib/api";

export default function LoginPage() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("demo@example.com");
  const [password, setPassword] = useState("password123");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      const token = await apiFetch<AuthResponse>("/auth/token", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      saveAuth(token.user_id, token.access_token, token.role);
      navigate("/chat");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="screen">
      <section className="auth-panel">
        <h1>Welcome back</h1>
        <p>Login to access your chat workspace.</p>
        <form onSubmit={onSubmit} className="auth-form">
          <label>
            Email
            <input value={email} onChange={(e) => setEmail(e.target.value)} type="email" required />
          </label>
          <label>
            Password
            <input value={password} onChange={(e) => setPassword(e.target.value)} type="password" required />
          </label>
          {error && <p className="error-text">{error}</p>}
          <button disabled={loading} type="submit">
            {loading ? "Signing in..." : "Login"}
          </button>
        </form>
        <p className="switch-link">
          Need an account? <Link to="/signup">Signup</Link>
        </p>
      </section>
    </main>
  );
}
