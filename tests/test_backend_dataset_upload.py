from __future__ import annotations

from io import BytesIO
from pathlib import Path

from app.core import database as backend_database
from app.services import data_registry


def test_register_uploaded_dataset_saves_file_and_creates_record(tmp_path: Path, monkeypatch) -> None:
    upload_root = tmp_path / "uploads"
    db_path = tmp_path / "storage" / "upload_test.db"
    monkeypatch.setattr(backend_database, "DATABASE_PATH", db_path)
    monkeypatch.setattr(data_registry, "DATA_UPLOADS_DIR", upload_root)

    record = data_registry.register_uploaded_dataset(
        BytesIO(b"feature,target\n1,10\n2,20\n"),
        "team_train.csv",
        name="uploaded_train",
        note="from browser upload",
    )

    assert record["created"] is True
    assert record["name"] == "uploaded_train"
    assert record["file_type"] == "csv"
    assert record["rows_count"] == 2
    assert record["columns_count"] == 2
    assert record["file_path"].startswith(str(upload_root.resolve()))
    assert Path(record["file_path"]).exists()
