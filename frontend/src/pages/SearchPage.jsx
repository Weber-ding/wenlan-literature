import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { api } from "../api";
import { formatDate, formatSize } from "../utils";

function Highlighted({ text, keyword }) {
  const source = text || "";
  const word = (keyword || "").trim();
  if (!word) return <>{source}</>;
  const index = source.toLowerCase().indexOf(word.toLowerCase());
  if (index === -1) return <>{source}</>;
  return (
    <>
      {source.slice(0, index)}
      <mark>{source.slice(index, index + word.length)}</mark>
      {source.slice(index + word.length)}
    </>
  );
}

export default function SearchPage() {
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const initialQuery = params.get("q") || "";
  const [input, setInput] = useState(initialQuery);
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function runSearch(keyword) {
    const query = keyword.trim();
    if (!query) return;
    setLoading(true);
    setError("");
    setData(null);
    try {
      const response = await api.search({ q: query });
      setData(response);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (initialQuery) runSearch(initialQuery);
    // 只在首次进入时按地址栏参数检索
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function handleSubmit(event) {
    event.preventDefault();
    const keyword = input.trim();
    if (!keyword) {
      setError("请输入检索关键词");
      return;
    }
    setParams({ q: keyword });
    runSearch(keyword);
  }

  return (
    <div className="page">
      <section className="search-hero">
        <h1>智能检索</h1>
        <p>匹配标题、摘要、关键词与正文，并由 AI 提炼跨文献的关键结论</p>
        <form className="search-box" onSubmit={handleSubmit}>
          <input
            value={input}
            onChange={(event) => setInput(event.target.value)}
            placeholder="输入研究主题或关键词，例如：图神经网络、碳中和、医学影像"
            autoFocus
          />
          <button className="btn btn-primary" type="submit" disabled={loading}>
            {loading ? "检索中…" : "检索"}
          </button>
        </form>
      </section>

      {error && <div className="alert">{error}</div>}

      {loading && (
        <div className="loading-inline">
          <span className="spinner spinner-dark" />
          正在检索文献并汇总关键结论…
        </div>
      )}

      {data && !loading && (
        <>
          <section className="ai-card">
            <div className="ai-card-head">
              <span className="ai-tag">{data.ai_summary_is_ai ? "AI 汇总" : "摘要汇总"}</span>
              <span className="ai-model">
                {data.ai_summary_is_ai ? "由大模型基于命中文献生成" : "未启用大模型，展示原文摘要"}
              </span>
            </div>
            <p className="ai-text">{data.ai_summary}</p>
          </section>

          <div className="results-head">
            <span>相关文献</span>
            <span className="results-count">{data.total} 篇命中</span>
          </div>

          {data.results.length === 0 ? (
            <div className="empty">
              <h3>没有找到相关文献</h3>
              <p>换一个关键词试试，或先上传相关文献再检索。</p>
              <button className="btn btn-primary" type="button" onClick={() => navigate("/upload")}>
                上传文献
              </button>
            </div>
          ) : (
            <div className="result-list">
              {data.results.map((doc) => (
                <article className="result-item" key={doc.id} onClick={() => navigate(`/doc/${doc.id}`)}>
                  <div className="result-head">
                    <span className="badge" data-cat={doc.category}>
                      {doc.category}
                    </span>
                    <span className="result-date">{formatDate(doc.created_at)}</span>
                  </div>
                  <h3>
                    <Highlighted text={doc.title} keyword={data.query} />
                  </h3>
                  <p className="result-excerpt">
                    <Highlighted text={doc.excerpt || doc.summary} keyword={data.query} />
                  </p>
                  <footer className="doc-meta">
                    <span>{doc.uploader_name}</span>
                    <span>{(doc.file_ext || "").toUpperCase()}</span>
                    {doc.page_count > 0 && <span>{doc.page_count} 页</span>}
                    <span>{formatSize(doc.size_bytes)}</span>
                  </footer>
                </article>
              ))}
            </div>
          )}
        </>
      )}

      {!data && !loading && (
        <div className="search-guide">
          <div className="guide-card">
            <div className="guide-index">01</div>
            <h3>全文匹配</h3>
            <p>同时检索标题、摘要、关键词与正文内容，中文关键词直接命中。</p>
          </div>
          <div className="guide-card">
            <div className="guide-index">02</div>
            <h3>AI 汇总</h3>
            <p>跨多篇文献归纳核心结论与主要方法，并标注观点来源。</p>
          </div>
          <div className="guide-card">
            <div className="guide-index">03</div>
            <h3>一键阅读</h3>
            <p>点击结果即可进入在线阅读，支持下载原文与查看摘要关键词。</p>
          </div>
        </div>
      )}
    </div>
  );
}
