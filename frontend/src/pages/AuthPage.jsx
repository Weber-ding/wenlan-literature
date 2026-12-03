import { useState } from "react";
import { Navigate, useNavigate } from "react-router-dom";

import { api, getToken, saveSession } from "../api";

export default function AuthPage() {
  const navigate = useNavigate();
  const [mode, setMode] = useState("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (getToken()) return <Navigate to="/" replace />;

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");

    const name = username.trim();
    if (name.length < 2) {
      setError("用户名至少需要 2 个字符");
      return;
    }
    if (password.length < 6) {
      setError("密码至少需要 6 位");
      return;
    }

    setBusy(true);
    try {
      const payload = { username: name, password };
      const data = mode === "login" ? await api.login(payload) : await api.register(payload);
      saveSession(data.token, data.username);
      navigate("/", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-shell">
      <section className="auth-brand">
        <div className="brand-mark large">文</div>
        <h1>文澜</h1>
        <p className="auth-tagline">让团队的每一篇文献，都被看见、被检索、被复用。</p>
        <ul className="auth-points">
          <li>AI 自动提炼要点，按文献类型归类入库</li>
          <li>关键词全文检索，AI 汇总关键结论</li>
          <li>多人共享阅读，沉淀团队知识资产</li>
        </ul>
      </section>

      <section className="auth-panel">
        <div className="auth-card">
          <h2>{mode === "login" ? "登录平台" : "创建账号"}</h2>
          <p className="auth-hint">
            {mode === "login" ? "使用账号进入团队共享文献空间" : "注册后即可上传、检索与阅读共享文献"}
          </p>

          <form onSubmit={handleSubmit} noValidate>
            <label className="field">
              <span>用户名</span>
              <input
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                placeholder="请输入用户名"
                autoComplete="username"
                maxLength={32}
              />
            </label>
            <label className="field">
              <span>密码</span>
              <input
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="至少 6 位"
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                maxLength={64}
              />
            </label>

            {error && <div className="alert">{error}</div>}

            <button className="btn btn-primary btn-block" type="submit" disabled={busy}>
              {busy ? "处理中…" : mode === "login" ? "登录" : "注册并进入"}
            </button>
          </form>

          <div className="auth-switch">
            {mode === "login" ? (
              <>
                还没有账号？
                <button type="button" onClick={() => { setMode("register"); setError(""); }}>
                  立即注册
                </button>
              </>
            ) : (
              <>
                已有账号？
                <button type="button" onClick={() => { setMode("login"); setError(""); }}>
                  去登录
                </button>
              </>
            )}
          </div>
        </div>
      </section>
    </div>
  );
}
