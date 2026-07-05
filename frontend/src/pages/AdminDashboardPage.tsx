import { useEffect, useMemo, useState } from "react";
import { Link, Navigate } from "react-router-dom";

import {
  bulkDeleteDocuments,
  deleteDocument,
  fetchAdminKbDocuments,
  fetchAdminUsers,
  offboardUser,
  uploadDocument,
  uploadDocumentsBulk,
  type AdminUser,
  type ApiDocument,
} from "../lib/api";
import { clearAuth, getAuth } from "../lib/auth";

export default function AdminDashboardPage() {
  const auth = useMemo(() => getAuth(), []);
  const [documents, setDocuments] = useState<ApiDocument[]>([]);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [users, setUsers] = useState<AdminUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const isAdmin = auth.role === "admin";

  async function loadAdminData() {
    setLoading(true);
    setError("");
    try {
      const [kbDocs, userRows] = await Promise.all([fetchAdminKbDocuments(auth.userId), fetchAdminUsers(auth.userId)]);
      setDocuments(kbDocs);
      setUsers(userRows);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load admin dashboard");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!auth.userId || !isAdmin) {
      return;
    }
    loadAdminData();
  }, [auth.userId, isAdmin]);

  if (!auth.userId) {
    return <Navigate to="/" replace />;
  }

  if (!isAdmin) {
    return <Navigate to="/chat" replace />;
  }

  async function onAdminSingleKbUpload(event: React.ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0];
    if (!file) {
      return;
    }
    setError("");
    try {
      await uploadDocument(auth.userId, file, "kb_global");
      await loadAdminData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "KB upload failed");
    }
  }

  async function onAdminBulkKbUpload(event: React.ChangeEvent<HTMLInputElement>) {
    const files = Array.from(event.target.files || []);
    if (files.length === 0) {
      return;
    }

    const names = files.map((f) => f.name.trim().toLowerCase());
    if (new Set(names).size !== names.length) {
      setError("Bulk upload contains duplicate file names. Please rename files and retry.");
      return;
    }

    setError("");
    try {
      await uploadDocumentsBulk(auth.userId, files, "kb_global");
      await loadAdminData();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bulk KB upload failed");
    }
  }

  async function onDeleteDocument(docId: string) {
    setError("");
    try {
      await deleteDocument(auth.userId, docId);
      setDocuments((prev) => prev.filter((doc) => doc.doc_id !== docId));
      setSelectedDocIds((prev) => prev.filter((id) => id !== docId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    }
  }

  async function onBulkDelete() {
    if (selectedDocIds.length === 0) {
      return;
    }
    setError("");
    try {
      const payload = await bulkDeleteDocuments(auth.userId, selectedDocIds);
      if (payload.denied_doc_ids.length > 0) {
        setError(`Some files could not be deleted: ${payload.denied_doc_ids.join(", ")}`);
      }
      setDocuments((prev) => prev.filter((doc) => !payload.deleted_doc_ids.includes(doc.doc_id)));
      setSelectedDocIds([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Bulk delete failed");
    }
  }

  async function onOffboardUser(userId: string) {
    setError("");
    try {
      await offboardUser(auth.userId, userId);
      setUsers((prev) => prev.filter((user) => user.email !== userId));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Offboard failed");
    }
  }

  function toggleDocSelection(docId: string) {
    setSelectedDocIds((prev) => (prev.includes(docId) ? prev.filter((id) => id !== docId) : [...prev, docId]));
  }

  return (
    <main className="app-shell">
      <aside className="sidebar glass-card">
        <div>
          <p className="eyebrow">ADMIN OPS</p>
          <h2>Control Center</h2>
          <p className="muted-inline">Knowledge base and user lifecycle operations.</p>
        </div>
        <nav className="sidebar-nav">
          <Link to="/chat" className="nav-link">
            Go To Chat Workspace
          </Link>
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
            <p className="eyebrow">ADMIN DASHBOARD</p>
            <h1>Knowledge Base + User Management</h1>
          </div>
        </header>

        {error && <p className="error-text">{error}</p>}

        <section className="workspace-grid admin-grid">
          <article className="glass-card panel docs-panel">
            <h2>Knowledge Base Documents</h2>
            <label className="upload-btn admin-upload-btn">
              <input type="file" onChange={onAdminSingleKbUpload} />
              Add KB File
            </label>
            <label className="upload-btn admin-upload-btn">
              <input type="file" multiple onChange={onAdminBulkKbUpload} />
              Bulk Add KB Files
            </label>
            <button className="danger-btn" disabled={selectedDocIds.length === 0} onClick={onBulkDelete} type="button">
              Delete Selected ({selectedDocIds.length})
            </button>

            <ul>
              {loading && <li>Loading KB documents...</li>}
              {!loading && documents.length === 0 && <li>No KB documents available.</li>}
              {documents.map((doc) => (
                <li key={doc.doc_id}>
                  <label className="doc-select-row">
                    <input checked={selectedDocIds.includes(doc.doc_id)} onChange={() => toggleDocSelection(doc.doc_id)} type="checkbox" />
                    Select
                  </label>
                  <strong>{doc.filename}</strong>
                  <span>{doc.path}</span>
                  <span>Version: {doc.version || 1}</span>
                  <span>Source: {doc.source_type || "unknown"}</span>
                  {doc.content_hash && <span>Hash: {doc.content_hash.slice(0, 12)}...</span>}
                  <button className="danger-btn" onClick={() => onDeleteDocument(doc.doc_id)} type="button">
                    Delete
                  </button>
                </li>
              ))}
            </ul>
          </article>

          <article className="glass-card panel users-panel">
            <h2>User Management</h2>
            <p className="muted-inline">Off-board normal users from the system.</p>
            <ul>
              {loading && <li>Loading users...</li>}
              {!loading && users.length === 0 && <li>No users available.</li>}
              {users
                .filter((user) => user.role === "user")
                .map((user) => (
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
          </article>
        </section>
      </section>
    </main>
  );
}
