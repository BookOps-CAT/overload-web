"""Test file I/O interactions within infrastructure layer."""

import os
import pathlib
from contextlib import nullcontext as does_not_raise

import paramiko
import pytest

from overload_web.domain.pvf import aggregate
from overload_web.infrastructure import file_io


@pytest.fixture
def tmp_files(tmp_path):
    file1 = tmp_path / "foo.mrc"
    file1.write_bytes(b"333331234567890")
    file2 = tmp_path / "bar.mrc"
    file2.write_bytes(b"333339876543210")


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


class FakeFileObj:
    def __init__(self):
        self.filename = "foo.mrc"
        self.st_size = 1024
        self.st_mtime = 1794849966


class FakeHostKey:
    def __init__(self):
        self.data = "foo"


class FakeSSHClient:
    def get_host_keys(*args, **kwargs):
        return paramiko.HostKeys()

    def set_missing_host_key_policy(*args, **kwargs):
        pass

    def connect(*args, **kwargs):
        pass

    def open_sftp(*args, **kwargs):
        return FakeSFTPClient()


class FakeSFTPClient:
    def __init__(self, name: str | None = "FOO"):
        self.name = name

    def chdir(*args, **kwargs):
        pass

    def getfo(*args, **kwargs):
        pass

    def listdir(*args, **kwargs):
        return ["foo.mrc"]

    def listdir_attr(*args, **kwargs):
        return [FakeFileObj()]


@pytest.fixture
def mock_client(monkeypatch):
    def client(*args, **kwargs):
        return FakeSSHClient()

    def host_key(*args, **kwargs):
        return FakeHostKey()

    monkeypatch.setattr(paramiko, "SSHClient", client)
    monkeypatch.setattr("overload_web.infrastructure.file_io.paramiko.RSAKey", host_key)


class TestLocalFileRetriever:
    def test_local_download(self, tmp_path, tmp_files):
        retriever = file_io.LocalFileRetriever()
        loaded_file = retriever.download(name="foo.mrc", dir=tmp_path)
        assert b"333331234567890" in loaded_file
        assert "foo.mrc" in os.listdir(tmp_path)


class TestSFTPFileRetriever:
    def test_sftp_retriever(self, mock_client):
        retriever = file_io.SFTPFileRetriever(
            name="foo", username="bar", password="baz", host="qux", port=22
        )
        assert hasattr(retriever, "list_file_info")
        assert hasattr(retriever, "list_files")
        assert hasattr(retriever, "download")
        assert retriever.name == "FOO"

    def test_sftp_list_file_info(self, mock_client):
        retriever = file_io.SFTPFileRetriever(
            name="foo", username="bar", password="baz", host="qux", port=22
        )
        file_list = retriever.list_file_info(dir="test")
        assert len(file_list) == 1
        assert file_list[0]["filename"] == "foo.mrc"

    def test_sftp_list_file_info_file_not_found(self, mock_client, mocker):
        error = mocker.Mock(side_effect=FileNotFoundError("Foo"))
        mocker.patch.object(FakeSFTPClient, "listdir_attr", error)
        retriever = file_io.SFTPFileRetriever(
            name="foo", username="bar", password="baz", host="qux", port=22
        )
        with pytest.raises(FileNotFoundError) as exc:
            retriever.list_file_info(dir="test")
        assert str(exc.value) == "File directory test not found: Foo"

    def test_sftp_download(self, mock_client):
        retriever = file_io.SFTPFileRetriever(
            name="foo", username="bar", password="baz", host="qux", port=22
        )
        file = retriever.download(name="foo.mrc", dir="test")
        assert file == b""

    def test_sftp_download_file_not_found(self, mock_client, mocker):
        error = mocker.Mock(side_effect=FileNotFoundError("Foo"))
        mocker.patch.object(FakeSFTPClient, "getfo", error)
        retriever = file_io.SFTPFileRetriever(
            name="foo", username="bar", password="baz", host="qux", port=22
        )
        with pytest.raises(FileNotFoundError) as exc:
            retriever.download(name="foo.mrc", dir="test")
        assert str(exc.value) == "File foo.mrc not found: Foo"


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
        path = tmp_path / "temp"
        storage = file_io.LocalFileStorage(base_path=path)
        storage.delete_intermediate_records(id="12345")
        assert "Deleted intermediate state file: " in caplog.text
        assert "12345_state.pkl" in caplog.text

    def test_delete_intermediate_records_not_found(self, tmp_path):
        path = tmp_path / "temp"
        storage = file_io.LocalFileStorage(base_path=path)
        with does_not_raise():
            storage.delete_intermediate_records(id="12345")

    def test_load(self, tmp_path, mock_read_file):
        path = tmp_path / "temp"
        storage = file_io.LocalFileStorage(base_path=path)
        loaded_file = storage.load(reference="12345.mrc")
        assert loaded_file == b"foo"

    def test_load_intermediate_records(self, tmp_path):
        path = tmp_path / "temp"
        storage = file_io.LocalFileStorage(base_path=path)
        with pytest.raises(FileNotFoundError) as exc:
            storage.load_intermediate_records(id="12345")
        assert str(exc.value) == "Intermediate state file 12345_state.pkl not found."

    def test_save(self, tmp_path):
        path = tmp_path / "temp"
        storage = file_io.LocalFileStorage(base_path=path)
        saved_file = storage.save(id="12345", filename="foo.mrc", content=b"")
        assert saved_file.endswith("12345_foo.mrc")

    def test_save_intermediate_records(self, tmp_path):
        path = tmp_path / "temp"
        storage = file_io.LocalFileStorage(base_path=path)
        job = aggregate.OrderLevelJob(workflow_id="1", vendor="UNKNOWN")
        storage.save_intermediate_records(id="12345", job=job)
        loaded = storage.load_intermediate_records(id="12345")
        assert loaded is not None
