"""Synthetic, reproducible public articles. Runs only against cache_lab."""

import hashlib
import json
import time

from sqlalchemy import create_engine
from sqlalchemy.dialects.postgresql import insert

from app.adapters.outbound.persistence.models import (
    AboutProfile,
    AdminSessionRecord,
    ProjectRecord,
    User,
)
from app.config import Settings

s = Settings()
assert s.postgres_db == "cache_lab"
engine = create_engine(s.database_url.get_secret_value())
paragraph = "I separated read projections from commands and kept transaction checks in PostgreSQL. Redis caches deterministic evidence used by the MCP tools. The test compares API latency and throughput using the same data and compute limits. "
rows = []
for i in range(24):
    rows.append(
        dict(
            id=f"lab-project-{i:02}",
            title=f"Cache lab project {i:02}",
            summary="Synthetic engineering case study for local benchmarking.",
            year="2026",
            context="Synthetic local benchmark",
            project_type="Professional project",
            technologies=["Python", "PostgreSQL", "Redis", "MCP"],
            thumbnail="",
            contributions=["Implemented a synthetic read workload"],
            sections=[dict(heading="Implementation", paragraphs=[paragraph] * 60)],
            evidence=[],
            limitations=["Synthetic data, not a real project claim"],
            status="draft" if i == 23 else "published",
            body_html="<h2>Implementation</h2>"
            + "".join("<p>" + paragraph + "</p>" for _ in range(60)),
            archive=i == 22,
            revision=1,
            display_order=i,
        )
    )
with engine.begin() as c:
    for row in rows:
        st = insert(ProjectRecord).values(**row)
        c.execute(st.on_conflict_do_nothing(index_elements=["id"]))
    p = dict(
        id="main",
        name="Local benchmark profile",
        title="Software Engineer",
        body=[paragraph],
        resume_url="",
        email="lab@example.test",
        phone="",
        linkedin="",
        github="",
        experience=[],
        education=[],
        tech_stack=[{"category": "Backend", "skills": ["Python", "PostgreSQL"]}],
        revision=1,
    )
    c.execute(insert(AboutProfile).values(**p).on_conflict_do_nothing(index_elements=["id"]))
    c.execute(
        insert(User)
        .values(username="lab", email="lab@example.test", role="admin")
        .on_conflict_do_nothing(index_elements=["email"])
    )
    c.execute(
        insert(AdminSessionRecord)
        .values(
            token_hash=hashlib.sha256(b"local-cache-lab-test-session").hexdigest(),
            email="lab@example.test",
            expires_at=int(time.time()) + 86400,
        )
        .on_conflict_do_update(
            index_elements=["token_hash"], set_={"expires_at": int(time.time()) + 86400}
        )
    )
print(
    json.dumps(
        {
            "projects": 24,
            "public": 22,
            "article_body_bytes": len(rows[0]["body_html"].encode()),
            "full_project_bytes": len(json.dumps(rows[0]).encode()),
            "dataset_sha256": hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest(),
        }
    )
)
