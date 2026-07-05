import { FormEvent, useEffect, useMemo, useState } from "react";
import { Navigate } from "react-router-dom";

import {
  apiFetch,
  API_BASE,
  bulkDeleteDocuments,
  deleteDocument,
  fetchDocuments,
  fetchAdminKbDocuments,
  fetchAdminUsers,
  fetchGithubProfileSummaryViaBackend,
  fetchMcpTools,
  offboardUser,
  fetchUserProfile,
  uploadDocument,
  uploadDocumentsBulk,
  type ApiDocument,
  type AdminUser,
} from "../lib/api";
import { clearAuth, getAuth } from "../lib/auth";

type Doc = ApiDocument;

type ChatMessage = {
  role: "user" | "assistant";
  text: string;
  timestamp: string;
};

type ActivityEvent = Record<string, unknown>;
type AdminView = "chat" | "github_mcp" | "knowledge_base" | "user_management";

export default function ChatPage() {
  const auth = useMemo(() => getAuth(), []);
  const [authRole, setAuthRole] = useState<"user" | "admin">(auth.role);
  const isAdmin = authRole === "admin";
  const [activeView, setActiveView] = useState<AdminView>("chat");

  const [documents, setDocuments] = useState<Doc[]>([]);
  const [kbDocuments, setKbDocuments] = useState<Doc[]>([]);
  const [selectedKbDocIds, setSelectedKbDocIds] = useState<string[]>([]);
  const [adminUsers, setAdminUsers] = useState<AdminUser[]>([]);

  const [activity, setActivity] = useState<ActivityEvent[]>([]);
  const [chatQuery, setChatQuery] = useState("Compare trends in uploaded reports");
  const [chatMessages, setChatMessages] = useState<ChatMessage[]>([]);
  const [chatLoading, setChatLoading] = useState(false);
  const [chatError, setChatError] = useState("");
  const [uploadStatus, setUploadStatus] = useState("");

  const [githubUrl, setGithubUrl] = useState("https://github.com/sachin992");
  const [repoSummary, setRepoSummary] = useState("No GitHub MCP summary yet.");
  const [repoRawProfile, setRepoRawProfile] = useState<Record<string, unknown> | null>(null);
  const [repoLoading, setRepoLoading] = useState(false);
  const [repoError, setRepoError] = useState("");
  const [githubQuestion, setGithubQuestion] = useState("");
  const [githubQuestionAnswer, setGithubQuestionAnswer] = useState("");
  const [githubQuestionLoading, setGithubQuestionLoading] = useState(false);
  const [toolsByServer, setToolsByServer] = useState<Record<string, string[]>>({});
  const [toolsError, setToolsError] = useState("");
  const [kbSearch, setKbSearch] = useState("");
  const [userSearch, setUserSearch] = useState("");

  const [sessionId, setSessionId] = useState(() => crypto.randomUUID());
  const myFiles = documents.filter((doc) => doc.visibility_scope !== "kb_global");
  const filteredKbDocuments = kbDocuments.filter((doc) => {
    const q = kbSearch.trim().toLowerCase();
    if (!q) {
      return true;
    }
    return (
      (doc.filename || "").toLowerCase().includes(q) ||
      (doc.path || "").toLowerCase().includes(q) ||
      (doc.content_hash || "").toLowerCase().includes(q)
    );
  });
  const filteredAdminUsers = adminUsers
    .filter((user) => user.role === "user")
    .filter((user) => {
      const q = userSearch.trim().toLowerCase();
      if (!q) {
        return true;
      }
      return user.email.toLowerCase().includes(q) || user.role.toLowerCase().includes(q);
    });

  async function loadDocuments() {
    if (!auth.userId) {
      return;
    }
    const docs = await fetchDocuments(auth.userId);
    setDocuments(docs);
  }

  async function loadAdminPanels() {
    if (!auth.userId || !isAdmin) {
      return;
    }
    const [kbRows, userRows] = await Promise.all([fetchAdminKbDocuments(auth.userId), fetchAdminUsers(auth.userId)]);
    setKbDocuments(kbRows);
    setAdminUsers(userRows);
  }

  useEffect(() => {
    if (!auth.userId) {
      return;
    }

    fetchUserProfile(auth.userId)
      .then((profile) => setAuthRole(profile.role))
      .catch(() => setAuthRole(auth.role));

    loadDocuments()
      .catch((err) => setChatError(err instanceof Error ? err.message : "Failed to load documents"));
  }, [auth.userId]);

  useEffect(() => {
    loadAdminPanels().catch((err) => setChatError(err instanceof Error ? err.message : "Failed to load admin panels"));
  }, [auth.userId, isAdmin]);

  useEffect(() => {
    if (!auth.userId) {
      return;
    }

    fetchMcpTools()
      .then(setToolsByServer)
      .catch((err) => setToolsError(err instanceof Error ? err.message : "Failed to load MCP tools"));

    const wsUrl = API_BASE.replace("http", "ws") + `/chat/activity_ws?session_id=${encodeURIComponent(sessionId)}`;
    const ws = new WebSocket(wsUrl);
    ws.onmessage = (event) => {
      try {
        const parsed = JSON.parse(event.data) as ActivityEvent;
        setActivity((prev) => [parsed, ...prev].slice(0, 50));
      } catch {
        setActivity((prev) => [{ stage: "parse_error", raw: event.data }, ...prev].slice(0, 50));
      }
    };

    return () => ws.close();
  }, [auth.userId, sessionId]);

  if (!auth.userId) {
    return <Navigate to="/" replace />;
  }

  async function onUpload(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    setChatError("");
    setUploadStatus(`Processing ${file.name}...`);
    try {
      const doc = await uploadDocument(auth.userId, file, "private");
      setDocuments((prev) => [doc, ...prev.filter((item) => item.doc_id !== doc.doc_id)]);
      setUploadStatus(`Indexed successfully: ${doc.filename}`);
    } catch (err) {
      setUploadStatus("");
      setChatError(err instanceof Error ? err.message : "Upload failed");
    }
  }

  async function onDeleteDocument(docId: string) {
    setChatError("");
    try {
      await deleteDocument(auth.userId, docId);
      setDocuments((prev) => prev.filter((doc) => doc.doc_id !== docId));
      setKbDocuments((prev) => prev.filter((doc) => doc.doc_id !== docId));
      setSelectedKbDocIds((prev) => prev.filter((id) => id !== docId));
    } catch (err) {
      setChatError(err instanceof Error ? err.message : "Delete failed");
    }
  }

  function toggleKbDocSelection(docId: string) {
    setSelectedKbDocIds((prev) => (prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]));
  }

  async function onAdminSingleKbUpload(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    setChatError("");
    try {
      await uploadDocument(auth.userId, file, "kb_global");
      await Promise.all([loadDocuments(), loadAdminPanels()]);
    } catch (err) {
      setChatError(err instanceof Error ? err.message : "KB upload failed");
    }
  }

  async function onAdminBulkKbUpload(event: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files || []);
    if (files.length === 0) {
      return;
    }

    const names = files.map((f) => f.name.trim().toLowerCase());
    if (new Set(names).size !== names.length) {
      setChatError("Bulk upload contains duplicate file names. Please rename files and retry.");
      return;
    }

    setChatError("");
    try {
      await uploadDocumentsBulk(auth.userId, files, "kb_global");
      await Promise.all([loadDocuments(), loadAdminPanels()]);
    } catch (err) {
      setChatError(err instanceof Error ? err.message : "Bulk KB upload failed");
    }
  }

  async function onBulkDeleteKb() {
    if (selectedKbDocIds.length === 0) {
      return;
    }
    setChatError("");
    try {
      const payload = await bulkDeleteDocuments(auth.userId, selectedKbDocIds);
      if (payload.denied_doc_ids.length > 0) {
        setChatError(`Some KB files could not be deleted: ${payload.denied_doc_ids.join(", ")}`);
      }
      setKbDocuments((prev) => prev.filter((doc) => !payload.deleted_doc_ids.includes(doc.doc_id)));
      setDocuments((prev) => prev.filter((doc) => !payload.deleted_doc_ids.includes(doc.doc_id)));
      setSelectedKbDocIds([]);
    } catch (err) {
      setChatError(err instanceof Error ? err.message : "Bulk delete failed");
    }
  }

  async function onOffboardUser(userId: string) {
    setChatError("");
    try {
      await offboardUser(auth.userId, userId);
      setAdminUsers((prev) => prev.filter((user) => user.email !== userId));
    } catch (err) {
      setChatError(err instanceof Error ? err.message : "User off-boarding failed");
    }
  }

  async function onAsk(event: FormEvent) {
    event.preventDefault();
    setChatLoading(true);
    setChatError("");
    try {
      const response = await apiFetch<{ answer: string }>("/chat/query", {
        method: "POST",
        body: JSON.stringify({
          session_id: sessionId,
          user_id: auth.userId,
          query: chatQuery,
        }),
      });
      const userMessage: ChatMessage = {
        role: "user",
        text: chatQuery,
        timestamp: new Date().toISOString(),
      };
      const assistantMessage: ChatMessage = {
        role: "assistant",
        text: response.answer || "No answer returned.",
        timestamp: new Date().toISOString(),
      };
      setChatMessages((prev) => [...prev, userMessage, assistantMessage]);
    } catch (err) {
      setChatError(err instanceof Error ? err.message : "Query failed");
    } finally {
      setChatLoading(false);
    }
  }

  async function onFetchProfileSummary(event: FormEvent) {
    event.preventDefault();
    setRepoLoading(true);
    setRepoError("");
    try {
      const response = await fetchGithubProfileSummaryViaBackend({
        sessionId,
        userId: auth.userId,
        githubUrl,
      });
      setRepoSummary(response.summary || "No content returned.");
      setRepoRawProfile(response.profile_data || null);
    } catch (err) {
      setRepoError(err instanceof Error ? err.message : "Failed to call GitHub MCP server");
    } finally {
      setRepoLoading(false);
    }
  }

  async function onAskGithubQuestion(event: FormEvent) {
    event.preventDefault();
    if (!githubQuestion.trim()) {
      setRepoError("Please type a GitHub question first.");
      return;
    }
    setRepoError("");
    setGithubQuestionLoading(true);
    try {
      const response = await apiFetch<{ answer: string }>("/chat/query", {
        method: "POST",
        body: JSON.stringify({
          session_id: sessionId,
          user_id: auth.userId,
          query: `GitHub URL: ${githubUrl}\nQuestion: ${githubQuestion}`,
        }),
      });
      setGithubQuestionAnswer(response.answer || "No answer returned.");
    } catch (err) {
      setRepoError(err instanceof Error ? err.message : "Failed to answer GitHub question");
    } finally {
      setGithubQuestionLoading(false);
    }
  }

  function onClearThread() {
    setChatMessages([]);
    setActivity([]);
    setChatError("");
    setRepoError("");
    setSessionId(crypto.randomUUID());
  }

  return (
    <main className="app-shell">
      <aside className="sidebar glass-card">
        <div>
          <p className="eyebrow">WORKSPACE</p>
          <h2>{isAdmin ? "Admin Workspace" : "User Workspace"}</h2>
          <p className="muted-inline">
            Knowledge base for this chat includes your files and admin-curated KB documents.
          </p>
        </div>
        <nav className="sidebar-nav">
          <div className="sidebar-files">
            <p className="sidebar-files-title">My Files</p>
            <label className="upload-btn sidebar-upload-btn">
              <input type="file" onChange={onUpload} />
              Upload Personal File
            </label>
            {uploadStatus && <p className="upload-status-text">{uploadStatus}</p>}
            <ul>
              {myFiles.map((doc) => (
                <li key={doc.doc_id}>
                  <span className="sidebar-file-name">{doc.filename}</span>
                  <button className="danger-btn" onClick={() => onDeleteDocument(doc.doc_id)} type="button">
                    Delete
                  </button>
                </li>
              ))}
            </ul>
          </div>

          <button
            type="button"
            className={`nav-link nav-btn ${activeView === "chat" ? "nav-btn-active" : ""}`}
            onClick={() => setActiveView("chat")}
          >
            Chat
          </button>
          <button
            type="button"
            className={`nav-link nav-btn ${activeView === "github_mcp" ? "nav-btn-active" : ""}`}
            onClick={() => setActiveView("github_mcp")}
          >
            GitHub MCP Summary
          </button>
          {isAdmin && (
            <>
              <button
                type="button"
                className={`nav-link nav-btn ${activeView === "knowledge_base" ? "nav-btn-active" : ""}`}
                onClick={() => setActiveView("knowledge_base")}
              >
                Knowledge Base
              </button>
              <button
                type="button"
                className={`nav-link nav-btn ${activeView === "user_management" ? "nav-btn-active" : ""}`}
                onClick={() => setActiveView("user_management")}
              >
                User Management
              </button>
            </>
          )}
        </nav>
        <button
          className="ghost-btn logout-btn"
          onClick={() => {
            clearAuth();
            location.href = "/";
          }}
        >
          Logout
        </button>
      </aside>

      <section className="content-shell">
        <header className="workspace-header glass-card">
          <div>
            <p className="eyebrow">COLLAB QA</p>
            <h1>
              {activeView === "chat" && "Collaborative Knowledge Assistant"}
              {activeView === "github_mcp" && "GitHub MCP Dashboard"}
              {activeView === "knowledge_base" && "Knowledge Base Dashboard"}
              {activeView === "user_management" && "User Management Dashboard"}
            </h1>
          </div>
        </header>
        {chatError && <p className="error-text">{chatError}</p>}

        {activeView === "chat" && (
          <>
            <section className="workspace-grid chat-grid">

              <section className="glass-card panel chat-panel">
                <div className="panel-title-row">
                  <h2>Chat</h2>
                  <button type="button" className="ghost-btn" onClick={onClearThread}>
                    Clear Chat Thread
                  </button>
                </div>
                <div className="chat-thread">
                  <div className="answer-box history-box">
                    {chatMessages.length === 0 && <p className="muted-inline">No answers yet.</p>}
                    {chatMessages.map((message, idx) => (
                      <div className={`chat-line chat-${message.role}`} key={`${message.timestamp}-${idx}`}>
                        <p className="chat-role">{message.role === "user" ? "You" : "Assistant"}</p>
                        <p>{message.text}</p>
                      </div>
                    ))}
                  </div>
                </div>
                <form onSubmit={onAsk} className="chat-form chat-form-bottom">
                  <input
                    value={chatQuery}
                    onChange={(e) => setChatQuery(e.target.value)}
                    placeholder="Ask about docs, or include a GitHub URL/owner-repo for GitHub details"
                  />
                  <button disabled={chatLoading} type="submit">
                    {chatLoading ? "Thinking..." : "Ask"}
                  </button>
                </form>
              </section>

              <aside className="glass-card panel activity-panel">
                <h2>Agent Activity</h2>
                <ul>
                  {activity.map((event, index) => (
                    <li key={index}>
                      <pre>{JSON.stringify(event, null, 2)}</pre>
                    </li>
                  ))}
                </ul>
              </aside>
            </section>
          </>
        )}

        {activeView === "github_mcp" && (
          <section className="glass-card panel mcp-panel">
            <h2>GitHub MCP Summary</h2>
            <p>For GitHub-specific questions, provide a GitHub URL or owner/repo details.</p>
            <form className="mcp-form" onSubmit={onAskGithubQuestion}>
              <textarea
                value={githubQuestion}
                onChange={(e) => setGithubQuestion(e.target.value)}
                placeholder="Ask any GitHub question, e.g. How many repos are there? Which repo was updated most recently?"
                className="mcp-textarea"
              />
              <button disabled={githubQuestionLoading} type="submit">
                {githubQuestionLoading ? "Answering..." : "Ask MCP Question"}
              </button>
            </form>
            {githubQuestionAnswer && <pre className="summary-box">{githubQuestionAnswer}</pre>}

            <form className="mcp-form" onSubmit={onFetchProfileSummary}>
              <input value={githubUrl} onChange={(e) => setGithubUrl(e.target.value)} placeholder="GitHub profile URL" />
              <button disabled={repoLoading} type="submit">
                {repoLoading ? "Fetching..." : "Fetch Summary"}
              </button>
            </form>
            {repoError && <p className="error-text">{repoError}</p>}
            <pre className="summary-box">{repoSummary}</pre>

            <h3>MCP Tool Discovery</h3>
            {toolsError && <p className="error-text">{toolsError}</p>}
            <pre className="summary-box">{JSON.stringify(toolsByServer, null, 2)}</pre>

            {repoRawProfile && (
              <>
                <h3>Raw Profile Data</h3>
                <pre className="summary-box">{JSON.stringify(repoRawProfile, null, 2)}</pre>
              </>
            )}
          </section>
        )}

        {activeView === "chat" && (
          <>
            <section className="glass-card panel mcp-panel">
              <h2>Tip</h2>
              <p>Use the left sidebar tab GitHub MCP Summary to open the full GitHub analysis dashboard.</p>
            </section>
          </>
        )}

        {isAdmin && activeView === "knowledge_base" && (
          <section className="glass-card panel kb-dashboard-panel">
            <h2>Knowledge Base Documents</h2>
            <p className="muted-inline">Manage global KB files uploaded by admin users.</p>
            <input
              value={kbSearch}
              onChange={(e) => setKbSearch(e.target.value)}
              placeholder="Search KB documents by name, path, or hash"
              className="admin-search-input"
            />
            <div className="kb-actions-row">
              <label className="upload-btn admin-upload-btn">
                <input type="file" onChange={onAdminSingleKbUpload} />
                Add KB File
              </label>
              <label className="upload-btn admin-upload-btn">
                <input type="file" multiple onChange={onAdminBulkKbUpload} />
                Bulk Add KB Files
              </label>
              <button className="danger-btn" disabled={selectedKbDocIds.length === 0} onClick={onBulkDeleteKb} type="button">
                Delete Selected ({selectedKbDocIds.length})
              </button>
            </div>
            <ul className="kb-list">
              {filteredKbDocuments.map((doc) => (
                <li key={doc.doc_id}>
                  <label className="doc-select-row">
                    <input
                      checked={selectedKbDocIds.includes(doc.doc_id)}
                      onChange={() => toggleKbDocSelection(doc.doc_id)}
                      type="checkbox"
                    />
                    Select
                  </label>
                  <strong>{doc.filename}</strong>
                  <span>{doc.path}</span>
                  <span>Version: {doc.version || 1}</span>
                  <span>Scope: {doc.visibility_scope || "kb_global"}</span>
                  {doc.content_hash && <span>Hash: {doc.content_hash.slice(0, 12)}...</span>}
                  <button className="danger-btn" onClick={() => onDeleteDocument(doc.doc_id)} type="button">
                    Delete
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}

        {isAdmin && activeView === "user_management" && (
          <section className="glass-card panel users-dashboard-panel">
            <h2>User Management</h2>
            <p className="muted-inline">Off-board normal users from the platform.</p>
            <input
              value={userSearch}
              onChange={(e) => setUserSearch(e.target.value)}
              placeholder="Search users by email"
              className="admin-search-input"
            />
            <ul className="users-list">
              {filteredAdminUsers.map((user) => (
                  <li key={user.email}>
                    <strong>{user.email}</strong>
                    <span>Role: {user.role}</span>
                    {user.created_at && <span>Created: {user.created_at}</span>}
                    <button className="danger-btn" onClick={() => onOffboardUser(user.email)} type="button">
                      Off-board User
                    </button>
                  </li>
                ))}
            </ul>
          </section>
        )}
      </section>
    </main>
  );
}
