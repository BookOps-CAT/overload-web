"""Test file I/O interactions within infrastructure layer."""

import pathlib
import uuid
from contextlib import nullcontext as does_not_raise
from typing import cast

import paramiko
import pytest
from botocore.exceptions import ClientError

from overload_web.domain.pvf import aggregate
from overload_web.infrastructure import file_io


class FakeFileObj:
    def __init__(self):
        self.filename = "foo.mrc"
        self.st_size = 1024
        self.st_mtime = 1794849966


class FakeHostKey:
    def __init__(self):
        self.data = "foo"


class FakeSSHClient:
    def __enter__(self, *args, **kwargs):
        return self

    def __exit__(self, *args, **kwargs):
        pass

    def get_host_keys(self, *args, **kwargs):
        return paramiko.HostKeys()

    def set_missing_host_key_policy(self, *args, **kwargs):
        pass

    def connect(self, *args, **kwargs):
        pass

    def open_sftp(self, *args, **kwargs):
        return FakeSFTPClient()


class FakeSFTPClient:
    def __init__(self, name: str | None = "FOO"):
        self.name = name

    def __enter__(self, *args, **kwargs):
        return self

    def __exit__(self, *args, **kwargs):
        pass

    def close(self, *args, **kwargs):
        pass

    def chdir(self, *args, **kwargs):
        pass

    def getfo(self, *args, **kwargs):
        pass

    def listdir(self, *args, **kwargs):
        return ["foo.mrc"]

    def listdir_attr(self, *args, **kwargs):
        return [FakeFileObj()]


@pytest.fixture
def mock_sftp(monkeypatch):
    def client(*args, **kwargs):
        return FakeSSHClient()

    def host_key(*args, **kwargs):
        return FakeHostKey()

    monkeypatch.setattr(paramiko, "SSHClient", client)
    monkeypatch.setattr("overload_web.infrastructure.file_io.paramiko.RSAKey", host_key)


class TestSFTPFileRetriever:
    def test_sftp_retriever(self, mock_sftp):
        with file_io.SFTPFileRetriever.connect(
            name="foo",
            username="bar",
            password="baz",
            host="qux",
            port=22,
            host_key_b64="spam",
            host_key_type="key",
        ) as retriever:
            assert hasattr(retriever, "list_file_info")
            assert hasattr(retriever, "download")
            assert retriever.name == "FOO"

    def test_sftp_list_file_info(self, mock_sftp):
        with file_io.SFTPFileRetriever.connect(
            name="foo",
            username="bar",
            password="baz",
            host="qux",
            port=22,
            host_key_b64="spam",
            host_key_type="key",
        ) as retriever:
            file_list = retriever.list_file_info(dir="test")
        assert len(file_list) == 1
        assert file_list[0]["filename"] == "foo.mrc"

    def test_sftp_list_file_info_file_not_found(self, mock_sftp, mocker):
        error = mocker.Mock(side_effect=FileNotFoundError("Foo"))
        mocker.patch.object(FakeSFTPClient, "listdir_attr", error)
        client = cast(paramiko.SFTPClient, FakeSFTPClient())
        retriever = file_io.SFTPFileRetriever(name="foo", sftp=client)
        with pytest.raises(FileNotFoundError) as exc:
            retriever.list_file_info(dir="test")
        assert str(exc.value) == "File directory test not found: Foo"

    def test_sftp_download(self, mock_sftp):
        client = cast(paramiko.SFTPClient, FakeSFTPClient())
        retriever = file_io.SFTPFileRetriever(name="foo", sftp=client)
        file = retriever.download(name="foo.mrc", dir="test")
        assert file == b""

    def test_sftp_download_file_not_found(self, mock_sftp, mocker):
        error = mocker.Mock(side_effect=FileNotFoundError("Foo"))
        mocker.patch.object(FakeSFTPClient, "getfo", error)
        client = cast(paramiko.SFTPClient, FakeSFTPClient())
        retriever = file_io.SFTPFileRetriever(name="foo", sftp=client)
        with pytest.raises(FileNotFoundError) as exc:
            retriever.download(name="foo.mrc", dir="test")
        assert str(exc.value) == "File foo.mrc not found: Foo"


@pytest.fixture
def mock_read_file(mocker) -> None:
    mock_read = mocker.mock_open(read_data=b"foo")
    mocker.patch("overload_web.infrastructure.file_io.open", mock_read)


@pytest.fixture
def mock_path(monkeypatch) -> None:
    def mock_path_exists(*args, **kwargs):
        return True

    def mock_unlink(*args, **kwargs):
        pass

    monkeypatch.setattr(pathlib.Path, "exists", mock_path_exists)
    monkeypatch.setattr(pathlib.Path, "unlink", mock_unlink)


class TestLocalFileStorage:
    def test_delete(self, tmp_path, mock_path, caplog):
        path = tmp_path / "temp"
        storage = file_io.LocalFileStorage(base_path=path)
        storage.delete(reference="12345.mrc")
        assert "Deleted original file: 12345.mrc" in caplog.text

    def test_delete_file_not_found(self, tmp_path):
        path = tmp_path / "temp"
        storage = file_io.LocalFileStorage(base_path=path)
        with does_not_raise():
            storage.delete(reference="12345.mrc")

    def test_delete_intermediate_records(self, tmp_path, mock_path, caplog):
        stub_id = uuid.uuid4()
        path = tmp_path / "temp"
        storage = file_io.LocalFileStorage(base_path=path)
        storage.delete_intermediate_records(id=stub_id)
        assert "Deleted intermediate state file: " in caplog.text
        assert f"{stub_id}_state.pkl" in caplog.text

    def test_delete_intermediate_records_not_found(self, tmp_path):
        stub_id = uuid.uuid4()
        path = tmp_path / "temp"
        storage = file_io.LocalFileStorage(base_path=path)
        with does_not_raise():
            storage.delete_intermediate_records(id=stub_id)

    def test_load(self, tmp_path, mock_read_file):
        path = tmp_path / "temp"
        storage = file_io.LocalFileStorage(base_path=path)
        loaded_file = storage.load(reference="12345.mrc")
        assert loaded_file == b"foo"

    def test_load_intermediate_records(self, tmp_path):
        stub_id = uuid.uuid4()
        path = tmp_path / "temp"
        storage = file_io.LocalFileStorage(base_path=path)
        with pytest.raises(FileNotFoundError) as exc:
            storage.load_intermediate_records(id=stub_id)
        assert (
            str(exc.value) == f"Intermediate state file {stub_id}_state.pkl not found."
        )

    def test_save(self, tmp_path):
        path = tmp_path / "temp"
        storage = file_io.LocalFileStorage(base_path=path)
        saved_file = storage.save(id="12345", filename="foo.mrc", content=b"")
        assert saved_file.endswith("12345_foo.mrc")

    def test_save_intermediate_records(self, tmp_path):
        stub_id = uuid.uuid4()
        path = tmp_path / "temp"
        storage = file_io.LocalFileStorage(base_path=path)
        job = aggregate.OrderLevelJob(workflow_id=stub_id, vendor="UNKNOWN")
        storage.save_intermediate_records(id=stub_id, job=job)
        loaded = storage.load_intermediate_records(id=stub_id)
        assert loaded is not None

    def test_init_creates_missing_parent_dirs(self, tmp_path):
        path = tmp_path / "temp" / "uploads"
        file_io.LocalFileStorage(base_path=str(path))
        assert path.is_dir()


class TestS3FileStorage:
    def test_default_client(self, s3_client):
        storage = file_io.S3FileStorage(bucket="test-bucket")
        assert storage.client is not None
        assert storage.prefix == "uploads"

    def test_delete(self, s3_client, caplog):
        storage = file_io.S3FileStorage(
            bucket="test-bucket", prefix="uploads", client=s3_client
        )
        reference = storage.save(id="12345", filename="foo.mrc", content=b"foo")
        storage.delete(reference=reference)
        listed = s3_client.list_objects_v2(Bucket="test-bucket")
        assert listed["KeyCount"] == 0
        assert f"Deleted original file: s3://test-bucket/{reference}" in caplog.text

    def test_delete_not_found(self, s3_client):
        storage = file_io.S3FileStorage(
            bucket="test-bucket", prefix="uploads", client=s3_client
        )
        with does_not_raise():
            storage.delete(reference="uploads/missing.mrc")

    def test_delete_intermediate_records(self, s3_client, caplog):
        storage = file_io.S3FileStorage(
            bucket="test-bucket", prefix="uploads", client=s3_client
        )
        stub_id = uuid.uuid4()
        job = aggregate.OrderLevelJob(workflow_id=stub_id, vendor="UNKNOWN")
        storage.save_intermediate_records(id=stub_id, job=job)
        storage.delete_intermediate_records(id=stub_id)
        assert s3_client.list_objects_v2(Bucket="test-bucket")["KeyCount"] == 0
        assert f"{stub_id}_state.pkl" in caplog.text

    def test_delete_intermediate_records_not_found(self, s3_client):
        storage = file_io.S3FileStorage(
            bucket="test-bucket", prefix="uploads", client=s3_client
        )
        with does_not_raise():
            storage.delete_intermediate_records(id=uuid.uuid4())

    @pytest.mark.parametrize(
        "prefix, file_ref",
        [
            ("uploads", "uploads/12345_foo.mrc"),
            ("", "12345_foo.mrc"),
            ("/a/b/", "a/b/12345_foo.mrc"),
        ],
    )
    def test_save_and_load(self, s3_client, prefix, file_ref):
        storage = file_io.S3FileStorage(
            bucket="test-bucket", prefix=prefix, client=s3_client
        )
        reference = storage.save(id="12345", filename="foo.mrc", content=b"foo")
        assert reference == file_ref
        assert storage.load(reference=reference) == b"foo"

    def test_load_file_not_found(self, s3_client):
        storage = file_io.S3FileStorage(
            bucket="test-bucket", prefix="uploads", client=s3_client
        )
        with pytest.raises(FileNotFoundError) as exc:
            storage.load(reference="uploads/missing.mrc")
        assert str(exc.value) == "File uploads/missing.mrc not found."

    def test_load_other_error_raised(self, s3_client, mocker):
        storage = file_io.S3FileStorage(
            bucket="test-bucket", prefix="uploads", client=s3_client
        )
        error = ClientError({"Error": {"Code": "AccessDenied"}}, "GetObject")
        mocker.patch.object(storage.client, "get_object", side_effect=error)
        with pytest.raises(ClientError):
            storage.load(reference="uploads/foo.mrc")

    def test_save_and_load_intermediate_records(self, s3_client):
        storage = file_io.S3FileStorage(
            bucket="test-bucket", prefix="uploads", client=s3_client
        )
        stub_id = uuid.uuid4()
        job = aggregate.OrderLevelJob(workflow_id=stub_id, vendor="UNKNOWN")
        storage.save_intermediate_records(id=stub_id, job=job)
        keys = [
            i["Key"]
            for i in s3_client.list_objects_v2(Bucket="test-bucket")["Contents"]
        ]
        assert keys == [f"uploads/{stub_id}_state.pkl"]
        loaded = storage.load_intermediate_records(id=stub_id)
        assert isinstance(loaded, aggregate.OrderLevelJob)
        assert loaded.workflow_id == stub_id

    def test_load_intermediate_records_not_found(self, s3_client):
        storage = file_io.S3FileStorage(
            bucket="test-bucket", prefix="uploads", client=s3_client
        )
        stub_id = uuid.uuid4()
        with pytest.raises(FileNotFoundError) as exc:
            storage.load_intermediate_records(id=stub_id)
        assert (
            str(exc.value) == f"Intermediate state file {stub_id}_state.pkl not found."
        )
