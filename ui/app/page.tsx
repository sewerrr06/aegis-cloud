"use client";
import { useEffect, useState, useRef } from "react";
import {
  Shield,
  Network,
  LayoutDashboard,
  Blocks,
  History,
  TriangleAlert,
  Settings,
  Search,
  Download,
  Play,
  Pause,
  ArrowRight,
  Activity,
  ChevronLeft,
  ChevronRight,
} from "lucide-react";
import MapView, { Badge, health } from "./Map";

const tabs = [
  "Overview",
  "Topology",
  "Resources",
  "Changes",
  "Findings",
  "Activity",
  "Settings",
];
const icons = [
  LayoutDashboard,
  Network,
  Blocks,
  History,
  TriangleAlert,
  Activity,
  Settings,
];
async function api(url: string, body?: any) {
  const r = await fetch(
    url,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  const data = await r.json();
  if (!r.ok)
    throw Error(
      typeof data.detail === "string"
        ? data.detail
        : "Check workspace name and input",
    );
  return data;
}
const sample = `version: 1
services:
  checkout:
    resource: ecs:checkout-api
    dependencies:
      - target: rds:catalog-db
        type: depends_on
        required: true`;
export default function App() {
  const [space, W] = useState(""),
    [tab, T] = useState(1),
    [seq, D] = useState(30),
    [compare, C] = useState(0),
    [snaps, H] = useState<any[]>([]),
    [graph, G] = useState<any>(),
    [impact, I] = useState<any>({}),
    [failed, F] = useState(""),
    [selected, S] = useState("main-postgres"),
    [mode, M] = useState("Focus"),
    [q, Q] = useState(""),
    [err, E] = useState(""),
    [busy, B] = useState(false),
    [playing, P] = useState(false),
    [jobs, J] = useState<any[]>([]),
    [yaml, Y] = useState(sample),
    [type, K] = useState("All"),
    [history, R] = useState<any[]>([]);
  const [role, A] = useState(""),
    [code, Z] = useState(""),
    [series, U] = useState<any[]>([]);
  const [step, advance] = useState(0);
  useEffect(() => {
    advance(0);
    const count = Math.max(
      0,
      ...Object.values(impact).map((v: any) => v.path.length - 1),
    );
    if (!count) return;
    let i = 0;
    const t = setInterval(() => {
      advance(++i);
      if (i >= count) clearInterval(t);
    }, 250);
    return () => clearInterval(t);
  }, [impact]);
  const ticket = useRef(0);
  const base = "/api/v1/workspaces/" + space;
  async function login(body: any) {
    try {
      await api("/api/login", body);
      location.reload();
    } catch (e: any) {
      E(e.message);
    }
  }
  useEffect(() => {
    api("/api/me")
      .catch(() => api("/api/login", { space: "demo" }))
      .then((x) => {
        W(x.space);
        A(x.role || "VIEWER");
      })
      .catch((e) => E(e.message));
  }, []);
  async function refresh(w: string) {
    const list = await api(w + "/snapshots");
    U((await api(w + "/dashboard")).history);
    H(list);
    D(list.length);
  }
  useEffect(() => {
    if (space) refresh(base).catch((e) => E(e.message));
  }, [space]);
  useEffect(() => {
    if (space && tab === 5)
      api(base + "/jobs")
        .then(J)
        .catch((e) => E(e.message));
  }, [tab, space]);
  async function run(kind: string, params: any = {}, n = seq, id = "") {
    const my = ++ticket.current;
    B(true);
    P(false);
    E("");
    try {
      const job =
        id || (await api(base + "/" + kind, { seq: n, ...params })).id;
      for (let i = 0; i < 45; i++) {
        const r = await api(base + "/jobs/" + job);
        if (my !== ticket.current) return;
        if (["FAILED", "PARTIAL"].includes(r.status)) throw Error("Job failed");
        if (r.status === "COMPLETED") {
          if (r.kind === "simulation") {
            F(r.failed);
            I(r.result.impact);
          } else {
            F("");
            I({});
            await refresh(base);
            T(3);
            C(0);
          }
          return;
        }
        await new Promise((ok) => setTimeout(ok, 400));
      }
      throw Error("Still running. Check Activity.");
    } catch (e: any) {
      E(e.message);
    } finally {
      if (my === ticket.current) B(false);
    }
  }
  useEffect(() => {
    if (!space) return;
    let valid = true;
    api(base + "/snapshots/" + seq + "/graph?compare=" + compare)
      .then((g) => {
        if (!valid) return;
        G(g);
        R([]);
        if (!g.nodes[selected]) S("main-postgres");
        if (failed && g.nodes[failed]) {
          I({});
          run("simulations", { failed }, seq);
        } else {
          I({});
          F("");
        }
      })
      .catch((e) => E(e.message));
    return () => {
      valid = false;
    };
  }, [seq, space, compare]);
  useEffect(() => {
    if (!playing) return;
    const t = setInterval(() => D((i) => (i % snaps.length) + 1), 1250);
    return () => clearInterval(t);
  }, [playing, snaps]);
  if (!graph || !snaps.length)
    return <main>{err || "Loading Orbit Commerce…"}</main>;
  const nodes = Object.values(graph.nodes) as any[],
    n = graph.nodes[selected] || nodes[0];
  const physical = (v: any) =>
    !["ECS", "SQS", "RDS"].includes(v.kind) || v.name.endsWith("-dlq");
  function pick(name: string) {
    if (!graph.nodes[name]) return;
    S(name);
    R([]);
    if (physical(graph.nodes[name])) M("Physical");
    T(1);
    Q("");
  }
  function reset() {
    F("");
    I({});
    P(false);
  }
  const conn = graph.edges.filter((e: any) => [e.src, e.dst].includes(n.name));
  const matches = (x: string) => x.toLowerCase().includes(q.toLowerCase());
  function exportData() {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(
      new Blob(
        [JSON.stringify({ space, seq, failed, impact, ...graph }, null, 2)],
        { type: "application/json" },
      ),
    );
    a.download = "aegis-" + seq + ".json";
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  }
  const results =
    tab === 2
      ? nodes
          .filter((v) => type === "All" || type === v.kind)
          .map((v) => [v.name, v.kind, JSON.stringify(v.config)])
      : tab === 3
        ? graph.changes
        : graph.findings.map((f: any) => [
            f.name,
            f.code + " · " + f.severity,
            f.detail + " · " + f.fix,
          ]);
  const state = impact[n.name];
  return (
    <>
      <header>
        <Shield color="#56dbff" size={30} />
        <strong>Aegis Cloud</strong>
        <span className="muted desktop">/</span>
        <b className="desktop">Orbit Commerce</b>
        <div className="push" />
        <button onClick={() => T(6)} className="pill">
          {space === "demo" ? "Demo workspace" : space}
        </button>
        <small className="desktop">eu-west-1</small>
        <a target="_blank" href="/docs">
          API ↗
        </a>
      </header>
      <nav>
        {tabs.map((t, i) => {
          const Icon = icons[i];
          return (
            <button
              key={t}
              className={tab === i ? "on" : ""}
              onClick={() => {
                T(i);
                Q("");
              }}
            >
              <Icon size={16} />
              {t}
              {i === 4 && <span>{graph.findings.length}</span>}
            </button>
          );
        })}
      </nav>
      <main>
        {err && (
          <button className="error" onClick={() => E("")}>
            {err} ×
          </button>
        )}
        <section>
          <div>
            <h1>
              {tab === 1
                ? failed
                  ? "Failure simulation"
                  : "Infrastructure topology"
                : tabs[tab]}
            </h1>
            <small>
              {failed
                ? failed +
                  " · " +
                  Object.keys(impact).length +
                  " impacted or uncertain"
                : nodes.length +
                  " resources · " +
                  graph.edges.length +
                  " relationships · Synthetic AWS"}
            </small>
          </div>
          <div className="push" />
          {tab > 0 && tab < 5 && (
            <label>
              <Search size={16} />
              <input
                value={q}
                onChange={(e) => {
                  Q(e.target.value);
                  if (mode === "Focus") M("Physical");
                }}
                placeholder="Search…"
              />
            </label>
          )}
          <button className="box" onClick={exportData}>
            <Download size={16} />
            Export JSON
          </button>
        </section>
        <article className="box">
          <div className="canvas">
            {tab === 1 ? (
              <>
                <MapView
                  graph={graph}
                  selected={n.name}
                  pick={pick}
                  mode={mode}
                  impact={Object.fromEntries(
                    Object.entries(impact).filter(
                      ([, v]: any) => v.path.length <= step + 1,
                    ),
                  )}
                  query={q}
                />
                <div className="switch">
                  {["Focus", "Logical", "Physical"].map((m) => (
                    <button
                      key={m}
                      className={mode === m ? "active" : ""}
                      onClick={() => {
                        M(m);
                        if (m !== "Physical" && physical(n)) S("main-postgres");
                      }}
                    >
                      {m}
                    </button>
                  ))}
                </div>
                <div className="legend">━━ Required &nbsp; ┄┄ Optional</div>
              </>
            ) : (
              <div className="content">
                {tab === 0 && (
                  <>
                    <div className="stats">
                      {[
                        [nodes.length, "Resources", 2],
                        [graph.edges.length, "Relations", 1],
                        [graph.findings.length, "Findings", 4],
                        [graph.changes.length, "Changes", 3],
                      ].map(([a, b, c]) => (
                        <button key={b} onClick={() => T(Number(c))}>
                          <strong>{a}</strong>
                          {b}
                        </button>
                      ))}
                    </div>
                    <h2>Resources over time</h2>
                    <div className="spark">
                      {series.map((r) => (
                        <button
                          key={r.seq}
                          title={r.label + " · " + r.count + " resources"}
                          style={{
                            height: Math.max(5, r.count - 47) * 9,
                            background: r.seq === seq ? "#64dfff" : "#375880",
                          }}
                          onClick={() => D(r.seq)}
                        />
                      ))}
                    </div>
                    <h2>Inventory by service</h2>
                    {Array.from(new Set(nodes.map((v) => v.kind))).map((k) => {
                      const count = nodes.filter((v) => v.kind === k).length;
                      return (
                        <button
                          className="line"
                          key={k}
                          onClick={() => {
                            K(k);
                            T(2);
                          }}
                        >
                          <Badge kind={k} />
                          {k}
                          <div
                            className="bar"
                            style={{ width: count * 4 + "%" }}
                          />
                          {count}
                        </button>
                      );
                    })}
                  </>
                )}
                {tab === 2 && (
                  <select value={type} onChange={(e) => K(e.target.value)}>
                    {["All", ...new Set(nodes.map((v) => v.kind))].map((k) => (
                      <option key={k}>{k}</option>
                    ))}
                  </select>
                )}
                {tab === 3 && (
                  <>
                    Compare{" "}
                    <select
                      value={compare}
                      onChange={(e) => C(+e.target.value)}
                    >
                      <option value={0}>Previous snapshot</option>
                      {snaps.map((s) => (
                        <option key={s.seq} value={s.seq}>
                          {s.label}
                        </option>
                      ))}
                    </select>{" "}
                    → {snaps[seq - 1]?.label}
                  </>
                )}
                {tab >= 2 &&
                  tab <= 4 &&
                  (results.some((r: any) => matches(r.join(" "))) ? (
                    results.map(
                      ([name, ...fields]: string[], i: number) =>
                        matches(name + " " + fields.join(" ")) && (
                          <button
                            className="line"
                            key={i}
                            disabled={!graph.nodes[name]}
                            onClick={() => pick(name)}
                          >
                            {graph.nodes[name] && (
                              <Badge kind={graph.nodes[name].kind} />
                            )}
                            <b>{name}</b>
                            {fields.map((f) => (
                              <small key={f}>{f}</small>
                            ))}
                          </button>
                        ),
                    )
                  ) : (
                    <p>No matching entries</p>
                  ))}
                {tab === 5 && (
                  <>
                    <h2>Recent jobs</h2>
                    {!jobs.length && (
                      <p>Run a simulation to see its results here.</p>
                    )}
                    {jobs.map((j) => (
                      <button
                        className="line"
                        key={j.id}
                        disabled={busy || j.status !== "COMPLETED"}
                        onClick={async () => {
                          const r = await api(base + "/jobs/" + j.id);
                          reset();
                          D(r.result.snapshot || j.seq);
                          T(1);
                          if (j.failed) {
                            S(j.failed);
                            F(j.failed);
                            I(r.result.impact);
                            M("Physical");
                          }
                        }}
                      >
                        {j.kind} {j.failed}{" "}
                        <small>
                          #{j.seq} · {new Date(j.created).toLocaleString()}
                        </small>
                        {j.status}
                      </button>
                    ))}
                  </>
                )}
                {tab === 6 && (
                  <>
                    <h2>Local workspace</h2>
                    <p>
                      Orbit Commerce · Synthetic AWS only. No cloud credentials
                      required.
                    </p>
                    {space === "demo" && (
                      <details>
                        <summary>Join by invitation</summary>
                        <input
                          placeholder="One-time code"
                          value={code}
                          onChange={(e) => Z(e.target.value)}
                        />
                        <button
                          onClick={() =>
                            api("/api/join", { code })
                              .then(() => location.reload())
                              .catch((e) => E(e.message))
                          }
                        >
                          Join
                        </button>
                      </details>
                    )}
                    {space === "demo" ? (
                      <form
                        onSubmit={(e) => {
                          e.preventDefault();
                          const f = new FormData(e.currentTarget);
                          login({
                            ...Object.fromEntries(f),
                            create: f.has("create"),
                          });
                        }}
                      >
                        <input
                          name="space"
                          placeholder="Workspace ID"
                          required
                          pattern="[a-z0-9-]{3,32}"
                        />
                        <input
                          name="password"
                          type="password"
                          required
                          minLength={10}
                          placeholder="Password · 10+ characters"
                        />
                        <label>
                          <input type="checkbox" name="create" /> Create a new
                          workspace
                        </label>
                        <button className="primary">Continue</button>
                      </form>
                    ) : (
                      <>
                        <button
                          className="box"
                          onClick={async () => {
                            await api("/api/logout", {});
                            location.reload();
                          }}
                        >
                          Sign out
                        </button>
                        <h2>
                          {space} · {role}
                        </h2>
                        {role === "OWNER" && (
                          <details>
                            <summary>One-time invitation · 30 minutes</summary>
                            {["VIEWER", "ADMIN"].map((r) => (
                              <button
                                key={r}
                                onClick={() =>
                                  api(
                                    base + "/members/invite?role=" + r,
                                    {},
                                  ).then((x) => Z(x.code))
                                }
                              >
                                Invite {r}
                              </button>
                            ))}
                            <code>{code}</code>
                          </details>
                        )}
                        {role !== "VIEWER" && (
                          <>
                            <h2>Replay inventory</h2>
                            <p>
                              Append a clean copy of the selected demo day
                              without YAML overrides.
                            </p>
                            <button
                              disabled={busy}
                              className="box"
                              onClick={() =>
                                run("scans", { day: Math.min(seq, 30) })
                              }
                            >
                              Scan demo · Nov {Math.min(seq, 30)}
                            </button>
                            <h2>Dependency declaration</h2>
                            <textarea
                              value={yaml}
                              onChange={(e) => Y(e.target.value)}
                            />
                            <button
                              disabled={busy}
                              className="primary"
                              onClick={() =>
                                run("import", { declaration: yaml })
                              }
                            >
                              Import as new snapshot
                            </button>
                          </>
                        )}
                      </>
                    )}
                  </>
                )}
              </div>
            )}
          </div>
          <aside>
            <div className="row">
              <Badge kind={n.kind} />
              <div>
                <h2>{n.name}</h2>
                <small>{n.kind} · eu-west-1</small>
              </div>
            </div>
            <div style={{ color: health[state?.level || 0] }}>
              ● {state?.status || "Healthy"}
            </div>
            <div className="details">
              {failed ? (
                <>
                  <h3>Impact paths · step {step}</h3>
                  <p>{state?.path.join(" → ") || "No modeled impact"}</p>
                  {Object.entries(impact).map(([id, v]: any) => (
                    <button className="line" key={id} onClick={() => pick(id)}>
                      {id}
                      <small style={{ color: health[v.level] }}>
                        {v.status}
                      </small>
                    </button>
                  ))}
                </>
              ) : (
                <>
                  {graph.collectors && (
                    <small>Verified replay · 5 collectors</small>
                  )}
                  <h3>Configuration</h3>
                  {Object.entries(n.config).map(([k, v]) => (
                    <p key={k}>
                      {k} <b>{String(v)}</b>
                    </p>
                  ))}
                  <button
                    className="box"
                    onClick={async () =>
                      R(
                        history.length
                          ? []
                          : await api(
                              base + "/resources/" + n.name + "/history",
                            ),
                      )
                    }
                  >
                    Resource history
                  </button>
                  {history.map((r) => (
                    <button
                      key={r.seq}
                      className="line"
                      onClick={() => D(r.seq)}
                    >
                      #{r.seq}
                      <small>
                        {JSON.stringify(r.resource?.config) || "Absent"}
                      </small>
                    </button>
                  ))}
                  <h3>Connections · {conn.length}</h3>
                  {conn.map((e: any, i: number) => (
                    <button
                      key={i}
                      className="line"
                      onClick={() => pick(e.src === n.name ? e.dst : e.src)}
                    >
                      <ArrowRight
                        size={15}
                        style={{
                          transform: e.dst === n.name ? "rotate(180deg)" : "",
                        }}
                      />
                      <div>
                        {e.src === n.name ? e.dst : e.src}
                        <small>
                          {e.type} · {e.source}
                        </small>
                      </div>
                    </button>
                  ))}
                </>
              )}
            </div>
            <button
              className="primary"
              disabled={busy}
              onClick={() => {
                T(1);
                failed ? reset() : run("simulations", { failed: n.name });
              }}
            >
              <Play size={15} />
              {busy
                ? "Processing…"
                : failed
                  ? "Reset simulation"
                  : "Simulate failure"}
            </button>
          </aside>
        </article>
        <footer className="box">
          <div>
            <b>Time Machine</b>
            <small>{snaps[seq - 1]?.label}</small>
          </div>
          <input
            aria-label="Snapshot"
            type="range"
            min={1}
            max={snaps.length}
            value={seq}
            disabled={busy}
            onChange={(e) => D(+e.target.value)}
          />
          <button
            aria-label="Previous"
            disabled={busy || seq === 1}
            onClick={() => D(seq - 1)}
          >
            <ChevronLeft />
          </button>
          <button
            aria-label="Play history"
            onClick={() => {
              reset();
              P(!playing);
            }}
          >
            {playing ? <Pause /> : <Play />}
          </button>
          <button
            aria-label="Next"
            disabled={busy || seq === snaps.length}
            onClick={() => D(seq + 1)}
          >
            <ChevronRight />
          </button>
        </footer>
      </main>
    </>
  );
}
