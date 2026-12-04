import { StrictMode, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  api,
  type Session,
  type Message,
  type Run,
  type Scenario,
} from "./api";
import "./style.css";

const statusNames: Record<string, string> = {
  QUEUED: "排队中",
  RUNNING: "诊断中",
  WAITING_HUMAN: "等待现场反馈",
  SUCCEEDED: "诊断完成",
  FAILED: "执行失败",
  CANCELLED: "已取消",
  RECOVERY_REQUIRED: "需要人工核对",
};
const stepNames: Record<string, string> = {
  DONE: "已完成",
  PENDING: "待执行",
  WAITING: "等待反馈",
  BLOCKED: "受阻",
  SUPERSEDED: "已调整",
  RUNNING: "进行中",
};
const hypothesisNames: Record<string, string> = {
  CANDIDATE: "待验证",
  SUPPORTED: "有证据支持",
  CONTRADICTED: "存在反证",
  CONFLICTED: "证据冲突",
  CONFIRMED: "已确认",
};
const time = (value: string) =>
  new Date(value).toLocaleString("zh-CN", { hour12: false });
function App() {
  const [sessions, setSessions] = useState<Session[]>([]),
    [scenarios, setScenarios] = useState<Scenario[]>([]);
  const [selected, setSelected] = useState<string | null>(() =>
    localStorage.getItem("netops-session"),
  );
  const [run, setRun] = useState<Run | null>(null),
    [messages, setMessages] = useState<Message[]>([]);
  const [draft, setDraft] = useState(""),
    [scenario, setScenario] = useState("fiber");
  const [mode, setMode] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false),
    [loading, setLoading] = useState(true);
  const [modelName, setModelName] = useState("");
  const end = useRef<HTMLDivElement>(null),
    [tab, setTab] = useState<"plan" | "evidence">("plan");
  const request = useRef<{
    content: string;
    id: string;
    requestId: string | null;
  } | null>(null);
  const current = sessions.find((s) => s.id === selected);
  const waiting = run?.status === "WAITING_HUMAN";
  useEffect(() => {
    let active = true;
    Promise.all([
      api<{ model_mode: string; model_name: string }>("/health"),
      api<Scenario[]>("/scenarios"),
    ])
      .then(([h, s]) => {
        if (active) {
          setMode(h.model_mode);
          setModelName(h.model_name);
          setScenarios(s);
        }
      })
      .catch((e) => setError(e.message));
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    let active = true,
      timer: number;
    const poll = async () => {
      try {
        const list = await api<Session[]>("/sessions");
        if (!active) return;
        setSessions(list);
        const session = list.find((s) => s.id === selected);
        if (session) {
          const [view, history] = await Promise.all([
            api<Run>(`/runs/${session.run_id}`),
            api<Message[]>(`/sessions/${session.id}/messages`),
          ]);
          if (active) {
            setRun(view);
            setMessages(history);
          }
        } else if (selected) {
          setSelected(null);
          localStorage.removeItem("netops-session");
        }
      } catch (e) {
        if (active) setError((e as Error).message);
      } finally {
        if (active) {
          setLoading(false);
          timer = window.setTimeout(poll, 1200);
        }
      }
    };
    poll();
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [selected]);
  useEffect(() => {
    end.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages.length]);
  function choose(id: string | null) {
    setSelected(id);
    setRun(null);
    setMessages([]);
    setDraft("");
    setError("");
    setLoading(id !== null);
    request.current = null;
    if (id) localStorage.setItem("netops-session", id);
    else localStorage.removeItem("netops-session");
  }
  async function send() {
    if (!draft.trim() || busy) return;
    setBusy(true);
    setError("");
    const content = draft.trim();
    const requestId = run?.pending_observation?.request_id || null;
    if (
      !request.current ||
      request.current.content !== content ||
      request.current.requestId !== requestId
    )
      request.current = { content, id: crypto.randomUUID(), requestId };
    try {
      if (!selected) {
        const result = await api<{ session_id: string }>("/incidents", {
          content,
          client_request_id: request.current.id,
          scenario,
          device_id: scenarios.find((s) => s.id === scenario)?.device_id ?? "RO002",
          port: scenarios.find((s) => s.id === scenario)?.port ?? "P1",
        });
        choose(result.session_id);
      } else {
        await api(`/sessions/${selected}/messages`, {
          content,
          client_message_id: request.current.id,
          request_id: requestId,
          intent: "feedback",
        });
        setDraft("");
        request.current = null;
        if (run)
          setRun({ ...run, status: "QUEUED", pending_observation: null });
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  async function progress() {
    if (!selected) return;
    try {
      await api(`/sessions/${selected}/messages`, {
        content: "查询当前进度",
        client_message_id: crypto.randomUUID(),
        intent: "progress",
      });
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <div className="workspace">
      <aside className="sidebar">
        <a
          className="brand"
          href="#"
          onClick={(e) => {
            e.preventDefault();
            choose(null);
          }}
        >
          <span className="brandmark">N</span>
          <div>
            NetOps <b>Agent</b>
            <small>网络故障诊断工作台</small>
          </div>
        </a>
        <button className="new-button" onClick={() => choose(null)}>
          <span>＋</span> 新建诊断
        </button>
        <div className="section-label">
          历史会话 <span>{sessions.length}</span>
        </div>
        <nav aria-label="历史会话">
          {sessions.map((s) => (
            <button
              key={s.id}
              className={`session ${selected === s.id ? "selected" : ""}`}
              onClick={() => choose(s.id)}
            >
              <span className="session-title">{s.title}</span>
              <span className="session-meta">
                {statusNames[s.status] || s.status}
                <small>
                  {new Date(s.created_at).toLocaleDateString("zh-CN")}
                </small>
              </span>
            </button>
          ))}
          {!sessions.length && !loading && (
            <p className="muted sidebar-empty">
              还没有诊断记录
              <br />
              提交第一条报障开始排查
            </p>
          )}
        </nav>
        <footer>
          <span className="connection">PostgreSQL 持久化会话</span>
          <small>只读模拟网管 · 人工协同诊断</small>
        </footer>
      </aside>
      <main className="conversation">
        <header>
          <div>
            <div className="eyebrow">DIAGNOSTIC WORKSPACE</div>
            <h1>{selected ? "故障诊断" : "新建故障诊断"}</h1>
          </div>
          <span
            className={`mode ${(run?.model_mode || mode) === "fake" ? "fake" : ""}`}
          >
            {(run?.model_mode || mode) === "fake"
              ? "模拟模型 · Fake Model"
              : (run?.model_mode || mode) === "openai"
                ? `真实模型 · ${run?.model_name || modelName || "OpenAI compatible"}`
                : "连接中"}
          </span>
        </header>
        {selected && (
          <div className="runbar">
            <div>
              <span className={`status ${run?.status || current?.status}`}>
                {statusNames[run?.status || current?.status || ""] || "加载中"}
              </span>
              <span>
                {run?.target.device_id} / {run?.target.port}{" "}
                {run?.target.model && ` · ${run.target.model}`}
              </span>
            </div>
            <button className="text-button" onClick={progress}>
              查询进度
            </button>
          </div>
        )}
        {error && (
          <div role="alert" className="error">
            {error}
            <button aria-label="关闭错误" onClick={() => setError("")}>
              ×
            </button>
          </div>
        )}
        <div className="chat-scroll" aria-live="polite">
          {!selected ? (
            <div className="welcome">
              <span className="welcome-icon">⌁</span>
              <h2>从一条报障开始，逐步收集证据。</h2>
              <p>
                查询设备、读取适用
                SOP，并在需要时向现场工程师请求观测。关闭页面后，可从历史会话继续。
              </p>
              <label className="field-label" htmlFor="scenario">
                测试配置：模拟网管场景（不传给 Agent）
              </label>
              <select
                id="scenario"
                value={scenario}
                onChange={(e) => setScenario(e.target.value)}
              >
                {scenarios.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label} · {s.device_id}/{s.port}
                  </option>
                ))}
              </select>
              <div className="suggestion">
                <small>演示报障</small>
                <button
                  onClick={() =>
                    setDraft(
                      "RO002/P1 出现 RLOS 告警，部分业务中断，请查询关联设备并协助排查。",
                    )
                  }
                >
                  RO002/P1 出现 RLOS 告警，部分业务中断，请协助排查。
                </button>
              </div>
              <p className="demo-note">
                模拟网管的数据由后端生成。
                {mode === "fake"
                  ? "Fake Model 使用脚本策略演示流程，不代表真实模型的诊断表现。"
                  : "真实模型根据观测选择诊断行动；现场反馈请填写本次实测结果。"}
              </p>
            </div>
          ) : loading && !messages.length ? (
            <div className="empty">正在恢复会话与诊断状态…</div>
          ) : (
            <>
              {messages.map((m) => (
                <article key={m.id} className={`message ${m.role} ${m.kind}`}>
                  <div className="avatar">
                    {m.role === "user" ? "工" : m.role === "tool" ? "⌘" : "N"}
                  </div>
                  <div className="message-body">
                    <div className="message-heading">
                      <b>
                        {m.role === "user"
                          ? "运维工程师"
                          : m.role === "tool"
                            ? "只读网管工具"
                            : "NetOps Agent"}
                      </b>
                      <time>{time(m.created_at)}</time>
                    </div>
                    <div className="message-text">{m.content}</div>
                    {m.kind === "tool_result" && (
                      <details>
                        <summary>查看工具返回</summary>
                        <pre>{JSON.stringify(m.details.result, null, 2)}</pre>
                      </details>
                    )}
                  </div>
                </article>
              ))}
              {run?.report && (
                <section className="report-card">
                  <div className="eyebrow">
                    DIAGNOSIS REPORT · {run.report.outcome}
                  </div>
                  <h2>{run.report.content.summary}</h2>
                  {run.report.content.termination && (
                    <p>结束原因：{run.report.content.termination.detail}</p>
                  )}
                  {!!run.report.content.program_indications?.length && (
                    <details>
                      <summary>程序数值比较（不代表根因）</summary>
                      <pre>{JSON.stringify(run.report.content.program_indications, null, 2)}</pre>
                    </details>
                  )}
                  {run.report.content.model_draft && (
                    <div>
                      <h3>模型诊断草案（待复核）</h3>
                      <p>{run.report.content.model_draft}</p>
                    </div>
                  )}
                  {!!run.report.content.model_repair_suggestions?.length && (
                    <div>
                      <h3>模型补充建议（未执行）</h3>
                      <ul>
                        {run.report.content.model_repair_suggestions.map(
                          (x, i) => (
                            <li key={i}>{x}</li>
                          ),
                        )}
                      </ul>
                    </div>
                  )}
                  {(
                    [
                      "repair_plan",
                      "prerequisites",
                      "risks",
                      "rollback",
                      "verification",
                      "limitations",
                    ] as const
                  ).map((k) => (
                    <div key={k}>
                      <h3>
                        {
                          {
                            repair_plan: "修复建议",
                            prerequisites: "操作前置条件",
                            risks: "风险",
                            rollback: "回退要求",
                            verification: "修复后验证",
                            limitations: "结论限制",
                          }[k]
                        }
                      </h3>
                      <ul>
                        {run.report!.content[k].map((x, i) => (
                          <li key={i}>{x}</li>
                        ))}
                      </ul>
                    </div>
                  ))}
                  <details>
                    <summary>
                      报告证据来源 · {run.report.content.evidence.length} 条
                    </summary>
                    {run.report.content.evidence.map((e) => (
                      <p key={e.id}>
                        {e.observation_type} · {e.entity_id} · {e.source_type}
                        <br />
                        <code>{e.source_ref}</code>
                        <br />
                        {time(e.observed_at)}
                      </p>
                    ))}
                  </details>
                </section>
              )}
              {run?.status === "RUNNING" && (
                <p className="working">Agent 正在收集证据并更新排查计划…</p>
              )}
              {run?.execution && (
                <details
                  className="execution-trace"
                  open={
                    run.execution.tool_calls === 0 &&
                    run.execution.rejected_decisions > 0
                  }
                >
                  <summary>
                    执行记录 · 逻辑决策 {run.budget.decisions ?? 0} · 已接受 {run.execution.accepted_decisions} ·
                    校验未通过 {run.execution.rejected_decisions} · 工具调用{" "}
                    {run.execution.tool_calls}
                  </summary>
                  <ol>
                    {run.execution.recent_events.map((event) => (
                      <li key={event.seq}>
                        <time>{time(event.created_at)}</time> · {event.detail}
                      </li>
                    ))}
                  </ol>
                </details>
              )}
              {!!run?.text_knowledge_refs?.length && (
                <details className="execution-trace">
                  <summary>检索知识来源 · {run.text_knowledge_refs.length} 个父块</summary>
                  {run.text_knowledge_refs.map((ref) => (
                    <div key={ref.parent_id}>
                      <p>{ref.library} · {ref.source_path}</p>
                      <small className="knowledge-provenance">
                        索引 {ref.index_version} · 父块 {ref.parent_id} · 命中子块 {ref.child_ids.join(", ")}
                      </small>
                    </div>
                  ))}
                </details>
              )}
              {run?.status === "RECOVERY_REQUIRED" && (
                <div className="error">
                  执行状态需要人工核对：{run.error_code}
                  。请保留当前会话与日志，核对后处理原 Job。
                </div>
              )}
            </>
          )}
          <div ref={end} />
        </div>
        <div className="composer-area">
          {waiting && (
            <div className="waiting-note">
              <b>等待现场反馈</b>
              <span>检测结果会恢复当前 Run，已有排查记录将继续保留。</span>
            </div>
          )}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              send();
            }}
          >
            <label className="sr-only" htmlFor="message">
              {selected ? "现场检测结果" : "故障描述"}
            </label>
            <textarea
              id="message"
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              placeholder={
                !selected
                  ? "描述故障、告警码和业务影响…"
                  : waiting
                    ? "填写现场检测结果，例如：本端ODF接收 -48 dBm，对端ODF发送 1 dBm…"
                    : "当前无需现场反馈，可查询进度或新建诊断。"
              }
              disabled={busy || (!!selected && !waiting)}
              onKeyDown={(e) => {
                if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) {
                  e.preventDefault();
                  send();
                }
              }}
            />
            <div className="composer-bottom">
              <span>
                {selected
                  ? `Run ${run?.id.slice(0, 8) || "…"}`
                  : "设备 RO002 · 端口 P1"}{" "}
                · Ctrl / ⌘ + Enter 发送
              </span>
              <button
                className="primary"
                type="submit"
                disabled={busy || !draft.trim() || (!!selected && !waiting)}
              >
                {busy ? "提交中…" : selected ? "提交现场反馈" : "开始诊断"}
              </button>
            </div>
          </form>
          <p className="footnote">
            只读查询与维修建议 · 未验证恢复前，故障不会标记为已解决
          </p>
        </div>
      </main>
      <aside className="inspector">
        <div className="inspector-header">
          <div className="eyebrow">DIAGNOSIS STATE</div>
          <h2>诊断现场</h2>
          <p>
            {run
              ? `计划版本 ${run.plan_version} · ${run.budget.decisions || 0} 次决策`
              : "报障后自动更新排查进展"}
          </p>
          {run?.model_usage && run.model_mode === "openai" && (
            <p>
              模型调用 {run.model_usage.calls} 次 · 输入{" "}
              {run.model_usage.prompt_tokens} / 输出{" "}
              {run.model_usage.completion_tokens} Token ·{" "}
              {(run.model_usage.latency_ms / 1000).toFixed(1)} 秒
              {run.model_usage.usage_missing_calls > 0 &&
                ` · ${run.model_usage.usage_missing_calls} 次用量未知`}
            </p>
          )}
        </div>
        <div className="tabs">
          <button
            className={tab === "plan" ? "active" : ""}
            onClick={() => setTab("plan")}
          >
            计划与根因
          </button>
          <button
            className={tab === "evidence" ? "active" : ""}
            onClick={() => setTab("evidence")}
          >
            观测证据 {run?.evidence.length || 0}
          </button>
        </div>
        <div className="inspector-scroll">
          {!run ? (
            <div className="empty">
              诊断开始后，这里将展示实时计划、候选根因与证据来源。
            </div>
          ) : tab === "plan" ? (
            <>
              <section>
                <div className="section-label">
                  排查计划 <span>{run.plan.length}</span>
                </div>
                {run.plan.map((p) => (
                  <div className="plan-step" key={p.id}>
                    <span className={`step-icon ${p.status}`}>
                      {p.status === "DONE" ? "✓" : "·"}
                    </span>
                    <div>
                      <p>{p.objective}</p>
                      <small>
                        {stepNames[p.status] || p.status}
                        {p.evidence_ids.length > 0 &&
                          ` · ${p.evidence_ids.length} 条证据`}
                      </small>
                    </div>
                  </div>
                ))}
              </section>
              <section>
                <div className="section-label">
                  候选根因 <span>{run.hypotheses.length}</span>
                </div>
                {run.hypotheses.map((h) => (
                  <div className="hypothesis" key={h.id}>
                    <p>{h.cause}</p>
                    <small
                      className={h.status === "SUPPORTED" ? "supported" : ""}
                    >
                      {hypothesisNames[h.status] || h.status}
                      {h.supporting_evidence.length > 0 &&
                        ` · ${h.supporting_evidence.length} 条支持证据`}
                    </small>
                  </div>
                ))}
              </section>
            </>
          ) : (
            <section>
              {run.evidence.map((e) => (
                <details className="evidence-card" key={e.id}>
                  <summary>
                    <b>{e.observation_type}</b>
                    <span>
                      {e.entity_id} ·{" "}
                      {e.source_type === "human"
                        ? "人工现场观测"
                        : "模拟网管查询"}
                    </span>
                  </summary>
                  <small>
                    {e.measurement_time ? time(e.measurement_time) : "测量时间未知"}
                    {e.freshness === "UNKNOWN" ? " · 时效未知" : e.freshness === "STALE" ? " · 已过期" : " · 新鲜快照"}
                    {" · "}{String(e.value.location || "测点未知")}
                  </small>
                  <pre>{JSON.stringify(e.value, null, 2)}</pre>
                  <small>来源 {e.source_ref}</small>
                </details>
              ))}
            </section>
          )}
        </div>
      </aside>
    </div>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
