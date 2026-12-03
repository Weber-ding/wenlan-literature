import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";

import { api } from "../api";
import { formatSize } from "../utils";

const ACCEPT = ".pdf,.docx,.txt,.md";

export default function Upload() {
  const navigate = useNavigate();
  const inputRef = useRef(null);
  const [file, setFile] = useState(null);
  const [title, setTitle] = useState("");
  const [dragging, setDragging] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  function pickFile(nextFile) {
    if (!nextFile) return;
    setFile(nextFile);
    setError("");
    setResult(null);
  }

  function handleDrop(event) {
    event.preventDefault();
    setDragging(false);
    pickFile(event.dataTransfer.files?.[0]);
  }

  async function handleSubmit(event) {
    event.preventDefault();
    if (!file) {
      setError("请先选择要上传的文献文件");
      return;
    }
    setBusy(true);
    setError("");
    try {
      const formData = new FormData();
      formData.append("file", file);
      if (title.trim()) formData.append("title", title.trim());
      const doc = await api.upload(formData);
      setResult(doc);
      setFile(null);
      setTitle("");
      if (inputRef.current) inputRef.current.value = "";
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page">
      <header className="page-head">
        <div>
          <h1 className="page-title">上传文献</h1>
          <p className="page-sub">AI 将自动提炼核心内容、提取关键词，并按文献类型归档</p>
        </div>
      </header>

      <div className="upload-layout">
        <section className="panel">
          <form onSubmit={handleSubmit}>
            <div
              className={`dropzone${dragging ? " drag" : ""}`}
              onClick={() => inputRef.current?.click()}
              onDragOver={(event) => {
                event.preventDefault();
                setDragging(true);
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={handleDrop}
            >
              <div className="dropzone-icon">
                <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round">
                  <path d="M12 16V4" />
                  <path d="m7 9 5-5 5 5" />
                  <path d="M4 16v3a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-3" />
                </svg>
              </div>
              <strong>点击选择或拖拽文献到此处</strong>
              <span>支持 PDF / DOCX / TXT / MD，单个文件不超过 50 MB</span>
              <input
                ref={inputRef}
                type="file"
                accept={ACCEPT}
                hidden
                onChange={(event) => pickFile(event.target.files?.[0])}
              />
            </div>

            {file && (
              <div className="file-chip">
                <div>
                  <div className="file-name">{file.name}</div>
                  <div className="file-size">{formatSize(file.size)}</div>
                </div>
                <button type="button" onClick={() => setFile(null)}>
                  移除
                </button>
              </div>
            )}

            <label className="field">
              <span>文献标题（选填）</span>
              <input
                value={title}
                onChange={(event) => setTitle(event.target.value)}
                placeholder="留空则由 AI 根据正文自动识别"
                maxLength={200}
              />
              <div className="hint">标题将用于文献库展示与检索匹配</div>
            </label>

            {error && <div className="alert">{error}</div>}

            <div className="form-actions">
              <button className="btn btn-primary" type="submit" disabled={busy || !file}>
                {busy ? (
                  <>
                    <span className="spinner" />
                    AI 正在解析与归类…
                  </>
                ) : (
                  "上传并智能归类"
                )}
              </button>
            </div>
          </form>
        </section>

        <section className="panel">
          {result ? (
            <div className="result-panel">
              <div className="section-label">{result.is_ai ? "AI 处理结果" : "处理结果"}</div>
              <h2 className="result-title">{result.title}</h2>
              <div className="result-row">
                <span className="badge" data-cat={result.category}>
                  {result.category}
                </span>
                <span className="muted">已存入 {result.category} 目录</span>
              </div>
              <p className="result-summary">{result.summary}</p>
              <div className="keywords">
                {(result.keywords || []).map((word) => (
                  <span className="kw" key={word}>
                    {word}
                  </span>
                ))}
              </div>
              <div className="form-actions">
                <button className="btn btn-primary" type="button" onClick={() => navigate(`/doc/${result.id}`)}>
                  查看文献
                </button>
                <button className="btn" type="button" onClick={() => setResult(null)}>
                  继续上传
                </button>
              </div>
            </div>
          ) : (
            <div className="tips">
              <div className="section-label">平台能力</div>
              <ul>
                <li>自动识别文献类型：期刊论文、会议论文、学位论文、综述、技术报告等</li>
                <li>生成 120-180 字核心摘要，并提取 3-6 个关键词</li>
                <li>原文按类型目录存储，全员可检索、可在线阅读</li>
                <li>未配置大模型时自动降级为规则摘要，不影响使用</li>
              </ul>
            </div>
          )}
        </section>
      </div>
    </div>
  );
}
