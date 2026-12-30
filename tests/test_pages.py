"""Every page renders from the recorded runs. Needs no Docker and no model. Run: python tests/test_pages.py (needs httpx)"""
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("TRIAGE_DB", str(Path(tempfile.mkdtemp()) / "test.db"))  # before config is read

from fastapi.testclient import TestClient

from triage import app as web
from triage import config

RUN = {"exit_code": 1, "wall_ms": 412, "peak_mem_mb": None, "runtime": "runc", "kill_reason": None, "stderr": "",
       "stdout": "<script>alert(1)</script>", "events": [{"kind": "canary_read", "detail": "/home/triage/.aws/credentials"}]}


def test_pages():
    folder = Path(tempfile.mkdtemp())
    with patch.object(config, "DB_PATH", folder / "test.db"), patch.object(config, "CACHE", folder), TestClient(web.app) as client:
        home = client.get("/").text
        assert "Reproduced" in home and "Hostile" in home
        for report in client.get("/api/reports").json():
            page = client.get(f"/reports/{report['id']}")
            assert page.status_code == 200 and "What happened" in page.text, report
        assert client.get("/reports/999").status_code == 404
        assert "sqlparse" in client.get("/submit?sample=real").text

        with patch.object(web.sandbox, "run", return_value=RUN):
            page = client.post("/sandbox", data={"code": "print(1)"}).text
        assert ">Caught<" in page and "&lt;script&gt;alert" in page and "<script>alert" not in page

        with patch.object(web.sandbox, "run", side_effect=RuntimeError("no Docker")):
            assert "It did not run" in client.post("/sandbox", data={"code": "print(1)"}).text

        # A report that is still being worked on.
        waiting = {**web.db.report(1), "status": "running", "verdict": None, "claims": None,
                   "grounding": None, "intake": None, "runs": [], "finished_at": None}
        with patch.object(web.db, "report", return_value=waiting):
            assert "Checking the report" in client.get("/reports/1").text


if __name__ == "__main__":
    test_pages()
    print("ok")
