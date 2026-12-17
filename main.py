import hashlib
import json
import os
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path

import yaml
from celery import Celery
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import Counter, generate_latest
from pydantic import BaseModel, Field
from sqlalchemy import create_engine, text

from discovery import replay
from engine import analyze, diff, orbit, overlay, simulate

db = create_engine(os.environ["DATABASE_URL"], pool_pre_ping=True)
worker = Celery("aegis", broker=os.environ["BROKER"])
worker.conf.update(
    worker_prefetch_multiplier=1, task_acks_late=True, task_reject_on_worker_lost=True
)
hits = Counter("aegis_requests", "HTTP requests", ["status"])


def sql(c, q, **kw):
    return c.execute(text(q), kw).mappings()


def seed(c, w, password=None):
    if not sql(
        c,
        "insert into spaces values(:w,:p) on conflict do nothing returning id",
        w=w,
        p=password,
    ).first():
        return False
    c.execute(
        text(
            "insert into snapshots(space,seq,label,graph) values(:w,:n,:l,cast(:g as jsonb))"
        ),
        [
            dict(w=w, n=i, l=f"Nov {i}, 2026", g=json.dumps(orbit(i)))
            for i in range(1, 31)
        ],
    )
    return True


@asynccontextmanager
async def lifespan(app):
    with db.begin() as c:
        for statement in Path("schema.sql").read_text().split(";"):
            if statement.strip():
                c.execute(text(statement))
        seed(c, "demo")
    yield


app = FastAPI(title="Aegis Cloud", lifespan=lifespan)


@app.middleware("http")
async def observe(req: Request, call_next):
    if (
        req.method == "POST"
        and req.headers.get("content-type", "").split(";")[0] != "application/json"
    ):
        return Response(status_code=415)
    r = await call_next(req)
    hits.labels(str(r.status_code)).inc()
    return r


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def user(req: Request):
    with db.begin() as c:
        s = sql(
            c,
            "select * from sessions where token=:t and expires>now()",
            t=digest(req.cookies.get("session", "")),
        ).first()
        if not s:
            raise HTTPException(401)
        return s


def scope(space: str, s=Depends(user)):
    if s["space"] != space:
        raise HTTPException(403)
    return s


def actor(s):
    return digest(s["token"])


def audit(c, s, action):
    sql(
        c,
        "insert into audit(space,actor,action) values(:w,:a,:e)",
        w=s["space"],
        a=actor(s),
        e=action,
    )


class Login(BaseModel):
    space: str = Field(pattern="^[a-z0-9-]{3,32}$")
    password: str = Field(default="", max_length=128)
    create: bool = False


@app.post("/api/login")
def login(body: Login, response: Response):
    w = body.space
    with db.begin() as c:
        if w != "demo":
            if len(body.password) < 10:
                raise HTTPException(400, "Use at least 10 characters")
            h = hashlib.scrypt(
                body.password.encode(), salt=("aegis/" + w).encode(), n=16384, r=8, p=1
            ).hex()
            if body.create and not seed(c, w, h):
                raise HTTPException(409, "Workspace already exists")
            row = sql(c, "select password from spaces where id=:w", w=w).first()
            if not row or not secrets.compare_digest(h, row["password"]):
                raise HTTPException(401, "Invalid credentials")
        t = secrets.token_urlsafe()
        sql(c, "delete from sessions where expires<now()")
        sql(c, "delete from jobs where space='demo' and created<now()-interval '1 day'")
        sql(
            c,
            "insert into sessions(token,space,role) values(:t,:w,:r)",
            t=digest(t),
            w=w,
            r="VIEWER" if w == "demo" else "OWNER",
        )
        response.set_cookie(
            "session", t, httponly=True, samesite="strict", max_age=86400
        )
        return dict(space=w)


@app.get("/api/me")
def me(s=Depends(user)):
    return dict(space=s["space"], role=s["role"])


@app.post("/api/logout")
def logout(response: Response, s=Depends(user)):
    with db.begin() as c:
        sql(c, "delete from sessions where token=:t", t=s["token"])
    response.delete_cookie("session")


base = "/api/v1/workspaces/{space}"


def read(c, w, n):
    row = sql(
        c, "select graph from snapshots where space=:w and seq=:n", w=w, n=n
    ).first()
    if not row:
        raise HTTPException(404, "Snapshot unavailable")
    return row["graph"]


@app.get(base + "/snapshots")
def history(space: str, s=Depends(scope)):
    with db.begin() as c:
        return [
            dict(r)
            for r in sql(
                c,
                "select seq,label,created from snapshots where space=:w order by seq",
                w=space,
            )
        ]


@app.get(base + "/snapshots/{seq}/graph")
def graph(space: str, seq: int, compare: int | None = None, s=Depends(scope)):
    with db.begin() as c:
        g = read(c, space, seq)
        return dict(
            **g,
            findings=analyze(g),
            changes=diff(read(c, space, compare or max(1, seq - 1)), g),
        )


@app.get(base + "/resources/{name}/history")
def resource(space: str, name: str, s=Depends(scope)):
    with db.begin() as c:
        return [
            dict(r)
            for r in sql(
                c,
                "select seq,graph->'nodes'->cast(:n as text) as resource from snapshots where space=:w order by seq",
                n=name,
                w=space,
            )
        ]


@worker.task
def process(job):
    try:
        with db.begin() as c:
            row = sql(
                c,
                "update jobs set status='RUNNING' where id=:j and status in ('RUNNING','PENDING') returning *",
                j=job,
            ).first()
            if not row:
                return
        with db.begin() as c:
            if not sql(
                c,
                "select id from jobs where id=:j and status='RUNNING' for update",
                j=job,
            ).first():
                return
            w = row["space"]
            g = read(c, w, row["seq"])
            p = row["payload"]
            if row["kind"] == "simulation":
                start = time.perf_counter()
                result = {
                    "impact": simulate(g, p["failed"]),
                    "engine": "0.1",
                    "ms": (time.perf_counter() - start) * 1000,
                }
            else:
                sql(c, "select id from spaces where id=:w for update", w=w)
                i = sql(
                    c, "select max(seq)+1 as n from snapshots where space=:w", w=w
                ).one()["n"]
                if p.get("yaml"):
                    overlay(g, p["yaml"])
                else:
                    g = orbit(p["day"])
                    report = replay(g)
                    if report["status"] != "COMPLETED":
                        sql(
                            c,
                            "update jobs set status='PARTIAL',result=cast(:r as jsonb) where id=:j",
                            r=json.dumps(report["collectors"]),
                            j=job,
                        )
                        return
                    if set(report["inventory"]) != set(g["nodes"]):
                        raise ValueError("Inventory mismatch")
                    for name, fields in report["inventory"].items():
                        for key in ("tasks", "multi_az", "engine", "vpc"):
                            if key in fields:
                                g["nodes"][name]["config"][key] = fields[key]
                    g["collectors"] = report["collectors"]
                sql(
                    c,
                    "insert into snapshots(space,seq,label,graph) values(:w,:n,:l,cast(:g as jsonb))",
                    w=w,
                    n=i,
                    l=("YAML" if p.get("yaml") else "Replay Nov " + str(p["day"]))
                    + f" · #{i}",
                    g=json.dumps(g),
                )
                result = {"snapshot": i, "resources": len(g["nodes"])}
            sql(
                c,
                "update jobs set status='COMPLETED',result=cast(:r as jsonb) where id=:j",
                r=json.dumps(result),
                j=job,
            )
    except Exception:
        with db.begin() as c:
            sql(c, "update jobs set status='FAILED' where id=:j", j=job)
        raise


class Run(BaseModel):
    seq: int
    failed: str = ""
    day: int = Field(default=30, ge=1, le=30)
    declaration: str = Field(default="", max_length=32768)


@app.post(base + "/members/invite")
def invite(space: str, role: str, s=Depends(scope)):
    if s["role"] != "OWNER" or role not in ["ADMIN", "VIEWER"]:
        raise HTTPException(403)
    code = secrets.token_urlsafe()
    with db.begin() as c:
        sql(
            c,
            "insert into invitations(token,space,role) values(:t,:w,:r)",
            t=digest(code),
            w=space,
            r=role,
        )
        audit(c, s, "Invite " + role)
    return {"code": code}


class Invitation(BaseModel):
    code: str


@app.post("/api/join")
def join(body: Invitation, response: Response):
    with db.begin() as c:
        row = sql(
            c,
            "delete from invitations where token=:t and expires>now() returning space,role",
            t=digest(body.code),
        ).first()
        if not row:
            raise HTTPException(403, "Invalid or expired invite")
        t = secrets.token_urlsafe()
        sql(
            c,
            "insert into sessions(token,space,role) values(:t,:w,:r)",
            t=digest(t),
            w=row["space"],
            r=row["role"],
        )
        response.set_cookie(
            "session", t, httponly=True, samesite="strict", max_age=86400
        )
        return dict(row)


@app.get(base + "/audit")
def log(space: str, s=Depends(scope)):
    if s["role"] != "OWNER":
        raise HTTPException(403)
    with db.begin() as c:
        return [
            dict(r)
            for r in sql(
                c,
                "select action,created from audit where space=:w order by created desc limit 100",
                w=space,
            )
        ]


@app.get(base + "/dashboard")
def dashboard(space: str, s=Depends(scope)):
    with db.begin() as c:
        series = [
            dict(r)
            for r in sql(
                c,
                "select seq,label,jsonb_array_length(jsonb_path_query_array(graph,'$.nodes.*')) as count from snapshots where space=:w order by seq",
                w=space,
            )
        ]
        g = read(c, space, series[-1]["seq"])
        return dict(history=series, relationships=len(g["edges"]), findings=analyze(g))


@app.post(base + "/{kind}", status_code=202)
def run(space: str, kind: str, p: Run, s=Depends(scope)):
    if kind not in ("simulations", "scans", "import"):
        raise HTTPException(404)
    if kind != "simulations" and s["role"] == "VIEWER":
        raise HTTPException(403)
    job = secrets.token_hex(16)
    with db.begin() as c:
        g = read(c, space, p.seq)
        if kind == "simulations" and p.failed not in g["nodes"]:
            raise HTTPException(422, "Unknown resource")
        if kind == "import":
            try:
                overlay(g, p.declaration)
            except (
                ValueError,
                KeyError,
                AttributeError,
                TypeError,
                RecursionError,
                yaml.YAMLError,
            ):
                raise HTTPException(422, "Invalid v1 declaration or unknown source")
        payload = dict(
            failed=p.failed, day=p.day, yaml=p.declaration if kind == "import" else ""
        )
        sql(
            c,
            "insert into jobs(id,space,actor,kind,seq,payload) values(:j,:w,:a,:k,:n,cast(:p as jsonb))",
            j=job,
            w=space,
            a=actor(s),
            k="simulation" if kind == "simulations" else kind,
            n=p.seq,
            p=json.dumps(payload),
        )
        audit(c, s, kind + " " + job)
    try:
        process.delay(job)
    except Exception:
        with db.begin() as c:
            sql(
                c,
                "update jobs set status='FAILED' where id=:j and status='PENDING'",
                j=job,
            )
        raise HTTPException(503, "Worker queue unavailable")
    return dict(id=job)


@app.get(base + "/jobs")
def jobs(space: str, s=Depends(scope)):
    with db.begin() as c:
        return [
            dict(r)
            for r in sql(
                c,
                "select id,kind,seq,created,status,payload->>'failed' as failed from jobs where space=:w and (space!='demo' or actor=:a) order by created desc limit 40",
                w=space,
                a=actor(s),
            )
        ]


@app.get(base + "/jobs/{job}")
def result(space: str, job: str, s=Depends(scope)):
    with db.begin() as c:
        r = sql(
            c,
            "select id,status,result,seq,kind,payload->>'failed' as failed from jobs where space=:w and id=:j and (space!='demo' or actor=:a)",
            w=space,
            j=job,
            a=actor(s),
        ).first()
        if not r:
            raise HTTPException(404)
        return dict(r)


@app.get("/health/live")
def live():
    return {"status": "ok"}


@app.get("/health/ready")
def ready():
    with db.begin() as c:
        sql(c, "select 1")
    with worker.connection() as conn:
        conn.ensure_connection(max_retries=0)
    return live()


@app.get("/metrics")
def metrics():
    return Response(generate_latest(), media_type="text/plain")


app.mount("/", StaticFiles(directory="ui/out", html=True))
