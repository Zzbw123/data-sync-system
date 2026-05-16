"""Schemas for workspace cleanup management."""

from __future__ import annotations

from pydantic import BaseModel


class ManagedRunResponse(BaseModel):
    run_id: str
    experiment_name: str
    dataset_id: str
    run_dir: str | None = None
    sources: list[str]
    sources_text: str
    imported_at: str | None = None


class ManagedDatasetResponse(BaseModel):
    data_id: str
    dataset_name: str
    file_path: str | None = None
    sources: list[str]
    sources_text: str
    created_at: str | None = None
    managed_file: bool


class CleanupRequest(BaseModel):
    scopes: list[str] | None = None
    run_ids: list[str] | None = None
    data_ids: list[str] | None = None


class CleanupResponse(BaseModel):
    message: str


class CleanupPreviewItem(BaseModel):
    kind: str
    title: str
    path: str | None = None
    note: str


class CleanupPreviewResponse(BaseModel):
    mode: str
    message: str
    items: list[CleanupPreviewItem]
    blocking_messages: list[str]
