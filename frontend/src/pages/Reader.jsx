import { useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { api, downloadDocument, getUsername } from "../api";
import { formatDate, formatSize } from "../utils";

export default function Reader() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [doc, setDoc] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    api
      .doc(id)
      .then((data) => {
        if (alive) setDoc(data);
      })
      .catch((err) => {
        if (alive) setError(err.message);
      });
    return () => {
      alive = false;
    };
  }, [id]);

  async function handleDownload() {
    try {
      await downloadDocument(doc.id, doc.original_name);
    } catch (err) {
      setError(err.message);
    }
  }

  async function handleDelete() {
    if (!window.confirm("确定删除这篇文献吗？删除后不可恢复。")) return;
    setBusy(true);
    try {
      await api.remove(doc.id);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err.message);
      setBusy(false);
    }
  }

  if (error && !doc) {
    return (
      <div className="page">
        <button className="back-link" type="button" onClick={() => navigate(-1)}>
          ← 返回
        </button>
        <div className="alert">{error}</div>
      </div>
    );
  }

  if (!doc) {
    return (
      <div className="page">
        <div className="skeleton-line" />
        <div className="skeleton-line short" />
        <div className="skeleton-body" />
      </div>
    );
  }

  const isOwner = doc.uploader_name === getUsername();

  return (
    <div className="page reader-page">
      <button className="back-link" type="button" onClick={() => navigate(-1)}>
        ← 返回
      </button>

      <header className="reader-head">
        <div className="reader-tags">
          <span className="badge" data-cat={doc.category}>
            {doc.category}
          </span>
          {doc.is_ai && <span className="ai-tag small">AI 归类</span>}
        </div>
        <h1>{doc.title}</h1>
        <div className="reader-meta">
          <span>上传者：{doc.uploader_name}</span>
          <span>{formatDate(doc.created_at)}</span>
          <span>{formatSize(doc.size_bytes)}</span>
          {doc.page_count > 0 && <span>{doc.page_count} 页</span>}
          <span>{(doc.file_ext || "").toUpperCase()}</span>
        </div>
        <div className="reader-actions">
          <button className="btn btn-primary" type="button" onClick={handleDownload}>
            下载原文
          </button>
          {isOwner && (
            <button className="btn btn-danger" type="button" onClick={handleDelete} disabled={busy}>
              {busy ? "删除中…" : "删除文献"}
            </button>
          )}
        </div>
      </header>

      {error && <div className="alert">{error}</div>}

      {doc.summary && (
        <section className="reader-summary">
          <div className="section-label">{doc.is_ai ? "AI 提炼摘要" : "文献摘要"}</div>
          <p>{doc.summary}</p>
          {(doc.keywords || []).length > 0 && (
            <div className="keywords">
              {(doc.keywords || []).map((word) => (
                <span className="kw" key={word}>
                  {word}
                </span>
              ))}
            </div>
          )}
        </section>
      )}

      <article className="reader-body">{doc.content || "该文献暂无可提取的文字内容。"}</article>
    </div>
  );
}
