import io
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from app.adapters.outbound.storage.media_storage import MediaStorageAdapter
from app.config import Settings


def test_model_is_read_from_environment(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", "  gemini-test-flash  ")
    assert Settings(_env_file=None).gemini_models == "gemini-test-flash"


def test_process_environment_overrides_env_file(monkeypatch, tmp_path):
    env_file = tmp_path / "model.env"
    env_file.write_text("GEMINI_MODELS=file-model\n")
    monkeypatch.setenv("GEMINI_MODELS", "process-model")
    assert Settings(_env_file=env_file).gemini_models == "process-model"


@pytest.mark.parametrize("value", [None, "", "   "])
def test_missing_or_blank_model_is_rejected(monkeypatch, value):
    if value is None:
        monkeypatch.delenv("GEMINI_MODELS", raising=False)
    else:
        monkeypatch.setenv("GEMINI_MODELS", value)
    with pytest.raises(ValidationError) as captured:
        Settings(_env_file=None)
    assert captured.value.errors()[0]["loc"] == ("gemini_models",)


def test_media_storage_defaults_to_repository(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", "gemini-test-flash")
    monkeypatch.delenv("MEDIA_STORAGE_MODE", raising=False)
    monkeypatch.delenv("USE_S3_MEDIA", raising=False)
    settings = Settings(_env_file=None)
    assert settings.media_storage_mode == "repository"
    assert settings.is_s3_media_enabled is False


def test_media_storage_switches_to_s3_via_env_flag(monkeypatch):
    monkeypatch.setenv("GEMINI_MODELS", "gemini-test-flash")
    monkeypatch.setenv("MEDIA_STORAGE_MODE", "s3")
    assert Settings(_env_file=None).is_s3_media_enabled is True

    monkeypatch.setenv("MEDIA_STORAGE_MODE", "repository")
    monkeypatch.setenv("USE_S3_MEDIA", "true")
    assert Settings(_env_file=None).is_s3_media_enabled is True


def test_media_storage_adapter_repository_vs_s3(tmp_path):
    repo_adapter = MediaStorageAdapter(use_s3=False, local_upload_dir=tmp_path)
    res = repo_adapter.store_media("sample.png", "image/png", io.BytesIO(b"png-bytes"))
    assert res == {"url": "/images/sample.png", "storage": "repository"}
    assert (tmp_path / "sample.png").read_bytes() == b"png-bytes"

    sample_project = {
        "id": "p1",
        "thumbnail": "/images/thumb.png",
        "body_html": '<figure><a href="/images/diagram.png" target="_blank"><img src="/images/diagram.png" alt="diag"/></a></figure>',
    }
    assert repo_adapter.resolve_project_dict(sample_project) == sample_project

    mock_s3 = MagicMock()
    s3_adapter = MediaStorageAdapter(
        use_s3=True,
        s3_bucket_name="portfolio-media-prod",
        aws_region="eu-central-1",
        cdn_base_url="https://cdn.example.dev",
        s3_client=mock_s3,
    )
    s3_res = s3_adapter.store_media("cloud.png", "image/png", io.BytesIO(b"cloud-bytes"))
    assert s3_res == {"url": "https://cdn.example.dev/images/cloud.png", "storage": "s3"}
    mock_s3.upload_fileobj.assert_called_once()

    resolved = s3_adapter.resolve_project_dict(sample_project)
    assert resolved["thumbnail"] == "https://cdn.example.dev/images/thumb.png"
    assert (
        resolved["body_html"]
        == '<figure><a href="https://cdn.example.dev/images/diagram.png" target="_blank"><img src="https://cdn.example.dev/images/diagram.png" alt="diag"/></a></figure>'
    )

    localstack_adapter = MediaStorageAdapter(
        use_s3=True,
        s3_bucket_name="portfolio-media-prod",
        s3_endpoint_url="http://localhost:4566",
        s3_client=mock_s3,
    )
    assert localstack_adapter.remote_base_url == "http://localhost:4566/portfolio-media-prod"

