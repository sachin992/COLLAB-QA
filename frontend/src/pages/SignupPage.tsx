import { FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { apiFetch, type SignupResponse } from "../lib/api";

export default function SignupPage() {
  const navigate = useNavigate();
  const [email, setEmail] = useState("new@example.com");
  const [password, setPassword] = useState("password123");
  const [role, setRole] = useState<"user" | "admin">("user");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setLoading(true);
    setError("");
    try {
      await apiFetch<SignupResponse>("/auth/signup", {
        method: "POST",
        body: JSON.stringify({ email, password, role }),
      });
      navigate("/", { replace: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Signup failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <main className="screen">
      <section className="auth-panel">
        <h1>Create your workspace</h1>
        <p>Signup first, then login to access the chat workspace.</p>
        <form onSubmit={onSubmit} className="auth-form">
          <label>
            Email
            <input value={email} onChange={(e) => setEmail(e.target.value)} type="email" required />
          </label>
          <label>
            Password
            <input value={password} onChange={(e) => setPassword(e.target.value)} type="password" required />
          </label>
          <label>
            Role
            <select value={role} onChange={(e) => setRole(e.target.value as "user" | "admin")}>
              <option value="user">User</option>
              <option value="admin">Admin</option>
            </select>
          </label>
          {error && <p className="error-text">{error}</p>}
          <button disabled={loading} type="submit">
            {loading ? "Creating account..." : "Signup"}
          </button>
        </form>
        <p className="switch-link">
          Already have an account? <Link to="/login">Login</Link>
        </p>
      </section>
    </main>
  );
}
