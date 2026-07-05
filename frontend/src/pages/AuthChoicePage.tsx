import { Link } from "react-router-dom";

export default function AuthChoicePage() {
  return (
    <main className="screen">
      <div className="hero">
        <p className="eyebrow">COLLAB-QA PLATFORM</p>
        <h1>Enterprise Document Intelligence, With Agent Transparency</h1>
        <p className="subtitle">
          Launch a multi-agent analysis workspace with live orchestration logs, reliable tool calls, and
          GitHub MCP-powered repository intelligence.
        </p>

        <div className="card-grid">
          <Link to="/signup" className="auth-card">
            <h2>Create Account</h2>
            <p>Start a new workspace and onboard your team in under two minutes.</p>
            <span>Go to Signup</span>
          </Link>
          <Link to="/login" className="auth-card auth-card-alt">
            <h2>Login</h2>
            <p>Return to your dashboard, continue chat analysis, and monitor agents live.</p>
            <span>Go to Login</span>
          </Link>
        </div>
      </div>
    </main>
  );
}
