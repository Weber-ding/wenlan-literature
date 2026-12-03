import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";

import { api } from "../api";
import { formatDate, formatSize } from "../utils";

export default function Library() {
  const navigate = useNavigate();
  const [stats, setStats] = useState(null);
  const [categories, setCategories] = useState([]);
  const [documents, setDocuments] = useState([]);
  const [activeCategory, setActiveCategory] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    api.stats().then(setStats).catch(() => {});
    api
      .categories()
      .then((data) => setCategories(data.items || []))
      .catch(() => {});
  }, []);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError("");
    api
      .docs(activeCategory ? { category: activeCategory } : {})
      .then((data) => {
        if (alive) setDocuments(data.items || []);
      })
      .catch((err) => {
        if (alive) setError(err.message);
      })
      .finally(() => {
        if (alive) setLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [activeCategory]);

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1 className="page-title">文献库</h1>
          <p className="page-sub">团队共享的全部文献，AI 已完成要点提炼与类型归类</p>
        </div>
        <button className="btn btn-primary" type="button" onClick={() => navigate("/upload")}>
          上传文献
        </button>
      </header>

      <section className="stats-grid">
        <div className="stat-card">
          <div className="stat-value">{stats ? stats.total : "—"}</div>
          <div className="stat-label">文献总量</div>
        </div>
        <div className="stat-card">
          <div className="stat-value">{stats ? stats.category_count : "—"}</div>
          <div className="stat-label">收录分类</div>
        </div>
        <div className="stat-card">
          <div className="stat-value">{stats ? stats.recent_7d : "—"}</div>
          <div className="stat-label">近 7 天新增</div>
        </div>
      </section>

      <div className="chips">
        <button
          type="button"
          className={`chip${activeCategory === "" ? " active" : ""}`}
          onClick={() => setActiveCategory("")}
        >
          全部
          {stats ? <span>{stats.total}</span> : null}
        </button>
        {categories.map((item) => (
          <button
            key={item.name}
            type="button"
            className={`chip${activeCategory === item.name ? " active" : ""}`}
            onClick={() => setActiveCategory(item.name)}
          >
            {item.name}
            <span>{item.count}</span>
          </button>
        ))}
      </div>

      {error && <div className="alert">{error}</div>}

      {loading ? (
        <div className="doc-grid">
          {[0, 1, 2, 3, 4, 5].map((key) => (
            <div className="skeleton-card" key={key} />
          ))}
        </div>
      ) : documents.length === 0 ? (
        <div className="empty">
          <svg width="40" height="40" viewBox="0 0 24 24" fill="none" stroke="#0f766e" strokeWidth="1.4">
            <path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20" />
            <path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z" />
          </svg>
          <h3>{activeCategory ? `「${activeCategory}」下暂无文献` : "还没有共享文献"}</h3>
          <p>上传第一篇文献，AI 会自动提炼摘要、提取关键词并归入对应目录。</p>
          <button className="btn btn-primary" type="button" onClick={() => navigate("/upload")}>
            上传第一篇文献
          </button>
        </div>
      ) : (
        <div className="doc-grid">
          {documents.map((doc) => (
            <article className="doc-card" key={doc.id} onClick={() => navigate(`/doc/${doc.id}`)}>
              <div className="doc-card-top">
                <span className="badge" data-cat={doc.category}>
                  {doc.category}
                </span>
                <span className="doc-ext">{(doc.file_ext || "").toUpperCase()}</span>
              </div>
              <h3>{doc.title}</h3>
              <p className="doc-summary">{doc.summary || "暂无摘要"}</p>
              <div className="keywords">
                {(doc.keywords || []).slice(0, 4).map((word) => (
                  <span className="kw" key={word}>
                    {word}
                  </span>
                ))}
              </div>
              <footer className="doc-meta">
                <span>{doc.uploader_name}</span>
                <span>{formatDate(doc.created_at)}</span>
                <span>{formatSize(doc.size_bytes)}</span>
              </footer>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}
