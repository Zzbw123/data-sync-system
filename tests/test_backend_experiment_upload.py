from __future__ import annotations

import json
from io import BytesIO
from pathlib import Path

import yaml

from app.core import database as backend_database
from app.services import data_registry
from app.services import experiment_registry


def test_import_uploaded_experiment_saves_package_and_creates_record(
    tmp_path: Path,
    monkeypatch,
) -> None:
    db_path = tmp_path / "storage" / "experiment_upload_test.db"
    experiments_root = tmp_path / "experiments"
    upload_root = tmp_path / "uploads" / "experiments"
    monkeypatch.setattr(backend_database, "DATABASE_PATH", db_path)
    monkeypatch.setattr(experiment_registry, "EXPERIMENTS_DIR", experiments_root)
    monkeypatch.setattr(experiment_registry, "EXPERIMENT_UPLOADS_DIR", upload_root)

    data_file = tmp_path / "train.csv"
    data_file.write_text("feature,target\n1,10\n2,20\n", encoding="utf-8")
    dataset = data_registry.register_dataset(data_file, name="train")

    config = yaml.safe_dump(
        {"dataset_id": dataset["id"], "experiment_name": "browser_upload_run"},
        allow_unicode=True,
        sort_keys=False,
    )
    uploaded_files = [
        ("incoming_run/config.yaml", BytesIO(config.encode("utf-8"))),
        ("incoming_run/metrics.json", BytesIO(json.dumps({"MAE": 1.2}).encode("utf-8"))),
        ("incoming_run/predictions.csv", BytesIO(b"y_true,y_pred\n10,11\n20,19\n")),
        ("incoming_run/figures/error_curve.txt", BytesIO(b"figure placeholder")),
        ("incoming_run/README.md", BytesIO(b"# browser upload run\n")),
    ]

    record = experiment_registry.import_uploaded_experiment(
        uploaded_files,
        dataset_id=dataset["id"],
        note="from browser directory picker",
    )

    assert record["name"] == "browser_upload_run"
    assert record["dataset_id"] == dataset["id"]
    assert record["metrics"] == {"MAE": 1.2}
    assert Path(record["experiment_path"]).is_dir()
    assert Path(record["config_path"]).is_file()
    assert Path(record["figures_dir"]).is_dir()
    assert not upload_root.exists() or not any(upload_root.rglob("config.yaml"))
