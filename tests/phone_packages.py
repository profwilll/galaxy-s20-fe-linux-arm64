"""Read an ARM64 Node build from SQLite and serve it inside a disposable ASGI client."""
import asyncio
from contextlib import closing
import os
from pathlib import Path
import sqlite3
import subprocess
import sys


def read_total(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Database integrity check failed")
        rows = db.execute("SELECT total FROM builds").fetchall()
    if rows != [(42,)]:
        raise ValueError("Unexpected build output")
    return rows[0][0]


async def read_api():
    from fastapi import FastAPI
    import httpx
    from psycopg import pq
    from PIL import features

    if pq.__impl__ != "binary" or pq.version() <= 0 or not features.check("jpg"):
        raise RuntimeError("Missing native Python extension")
    app = FastAPI()

    @app.get("/build")
    def build_result():
        return {"total": read_total(Path("build.db"))}

    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://localhost") as client:
        response = await client.get("/build")
        if response.status_code != 200 or response.json() != {"total": 42}:
            raise RuntimeError("Build result did not reach the API")
    print("ARM64 venv, native extensions, SQLite and FastAPI passed")


def main():
    if (os.uname().machine != "aarch64" or "-r8q-debian" not in os.uname().release
            or os.geteuid() < 61184 or Path.cwd() != Path("/tmp/workload")
            or "r8q.target=G780GXXS3CVJ1" not in Path("/proc/cmdline").read_text().split()
            or "NoNewPrivs:\t1" not in Path("/proc/self/status").read_text().splitlines()):
        sys.exit("Requires the isolated CVJ1 workload service.")
    if sys.argv[1:] == ["api"]:
        asyncio.run(read_api())
        return
    if sys.argv[1:]:
        sys.exit("Unexpected arguments")
    subprocess.run(["node", "phone_packages.cjs"], check=True)
    subprocess.run(["python3", "-I", "-m", "venv", "env"], check=True)
    pip = ["env/bin/python", "-I", "-m", "pip", "--isolated", "--disable-pip-version-check"]
    subprocess.run([*pip, "install", "--no-cache-dir", "--no-index", "--find-links=wheels",
                    "--only-binary=:all:", "--require-hashes", "--no-compile", "-q",
                    "-r", "wheels/python.lock"], check=True)
    subprocess.run([*pip, "check"], check=True)
    subprocess.run(["env/bin/python", "-I", __file__, "api"], check=True)


if __name__ == "__main__":
    main()
