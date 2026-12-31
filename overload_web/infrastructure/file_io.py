"""Local, S3, and FTP/SFTP file I/O implementations for Overload.

This module contains classes to load files from and write files to local
directories, AWS S3 buckets, and remote FTP/SFTP servers. The classes within
this module are concrete implementations of the `FileRetriever` and
`FileStorage` protocols within the domain model.
"""

from __future__ import annotations

import base64
import io
import logging
import pickle
import uuid
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import boto3
import paramiko
from botocore.exceptions import ClientError

from overload_web.domain.pvf import aggregate, ports

logger = logging.getLogger(__name__)


class LocalFileStorage(ports.FileStorage):
    """Performs file I/O operations on local storage."""

    def __init__(self, base_path: str = "temp/uploads") -> None:
        """Initialize `LocalFileStorage` object.

        Args:
            base_path: directory where files should be read/written as a string.

        """
        self.base_path = Path(base_path)
        self.base_path.mkdir(parents=True, exist_ok=True)

    def delete(self, reference: str) -> None:
        """Delete an uploaded file from local storage."""
        path = Path(reference)
        if path.exists():
            path.unlink()
            logger.info("Deleted original file: %s", path)

    def delete_intermediate_records(self, id: uuid.UUID) -> None:
        """Delete serialized intermediate domain state from disk."""
        file_path = self.base_path / f"{id}_state.pkl"
        if file_path.exists():
            file_path.unlink()
            logger.info("Deleted intermediate state file: %s", file_path)

    def load(self, reference: str) -> bytes:
        """Load a file from a local directory."""
        with open(reference, "rb") as fh:
            file = fh.read()
        return file

    def load_intermediate_records(
        self, id: uuid.UUID
    ) -> aggregate.AbstractProcessingJob:
        """Deserialize the domain objects back into memory."""
        file_path = self.base_path / f"{id}_state.pkl"
        if not file_path.exists():
            raise FileNotFoundError(
                f"Intermediate state file {id}_state.pkl not found."
            )
        with open(file_path, "rb") as f:
            return pickle.load(f)

    def save(self, id: str, filename: str, content: bytes) -> str:
        """Write a file to a local directory."""
        path = self.base_path / f"{id}_{filename}"

        with open(path, "wb") as f:
            f.write(content)

        return str(path)

    def save_intermediate_records(
        self, id: uuid.UUID, job: aggregate.AbstractProcessingJob
    ) -> None:
        """Serialize the intermediate domain objects to disk."""
        file_path = self.base_path / f"{id}_state.pkl"
        with open(file_path, "wb") as f:
            pickle.dump(job, f)


class S3FileStorage(ports.FileStorage):
    """Performs file I/O operations on an AWS S3 bucket.

    Files are stored as objects under `prefix` in `bucket`. The reference returned
    by `save` (and stored in the database) is the object's key.

    AWS credentials are not passed in: boto3 finds them on its own. On ECS they
    come from the task's IAM role; locally they come from your AWS CLI profile
    or the `AWS_*` environment variables.
    """

    def __init__(
        self, bucket: str, prefix: str = "uploads", client: Any | None = None
    ) -> None:
        """Initialize `S3FileStorage` object.

        Args:
            bucket: name of the S3 bucket where files should be read/written.
            prefix: "folder" within the bucket where files are stored.
            client: an optional boto3 S3 client. One is created if not provided.

        """
        self.bucket = bucket
        self.prefix = prefix.strip("/")
        self.client = client if client is not None else boto3.client("s3")

    def _key(self, name: str) -> str:
        return f"{self.prefix}/{name}" if self.prefix else name

    def _state_key(self, id: uuid.UUID) -> str:
        return self._key(f"{id}_state.pkl")

    def _get(self, key: str) -> bytes | None:
        """Return an object's content, or `None` if the object does not exist."""
        try:
            response = self.client.get_object(Bucket=self.bucket, Key=key)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") in ("NoSuchKey", "404"):
                return None
            raise
        return response["Body"].read()

    def delete(self, reference: str) -> None:
        """Delete an uploaded file from the bucket.

        S3 does not raise an error when the object does not exist.
        """
        self.client.delete_object(Bucket=self.bucket, Key=reference)
        logger.info("Deleted original file: s3://%s/%s", self.bucket, reference)

    def delete_intermediate_records(self, id: uuid.UUID) -> None:
        """Delete serialized intermediate domain state from the bucket."""
        key = self._state_key(id)
        self.client.delete_object(Bucket=self.bucket, Key=key)
        logger.info("Deleted intermediate state file: s3://%s/%s", self.bucket, key)

    def load(self, reference: str) -> bytes:
        """Load a file from the bucket."""
        content = self._get(reference)
        if content is None:
            raise FileNotFoundError(f"File {reference} not found.")
        return content

    def load_intermediate_records(
        self, id: uuid.UUID
    ) -> aggregate.AbstractProcessingJob:
        """Deserialize the domain objects back into memory."""
        content = self._get(self._state_key(id))
        if content is None:
            raise FileNotFoundError(
                f"Intermediate state file {id}_state.pkl not found."
            )
        return pickle.loads(content)

    def save(self, id: str, filename: str, content: bytes) -> str:
        """Write a file to the bucket and return its key."""
        key = self._key(f"{id}_{filename}")
        self.client.put_object(Bucket=self.bucket, Key=key, Body=content)
        return key

    def save_intermediate_records(
        self, id: uuid.UUID, job: aggregate.AbstractProcessingJob
    ) -> None:
        """Serialize the intermediate domain objects to the bucket."""
        self.client.put_object(
            Bucket=self.bucket, Key=self._state_key(id), Body=pickle.dumps(job)
        )


class SFTPFileRetriever(ports.FileRetriever):
    """Loads files from a remote FTP/SFTP server.

    Implements the `FileRetriever` protocol using the file-retriever library
    to connect to an FTP/SFTP server.
    """

    def __init__(self, name: str, sftp: paramiko.SFTPClient) -> None:
        """Initialize `SFTPFileRetriever` instance.

        Args:
            name: the name of the SFTP client (ie. NSDROP)
            sftp: the paramiko SFTPClient to use.

        """
        self.name = name.upper()
        self.sftp = sftp

    @classmethod
    @contextmanager
    def connect(
        cls,
        name: str,
        username: str,
        password: str,
        host: str,
        port: int,
        host_key_b64: str,
        host_key_type: str,
    ) -> Generator[SFTPFileRetriever]:
        """Connect to SFTP client with credentials."""
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.RejectPolicy())
        host_key = paramiko.RSAKey(data=base64.b64decode(host_key_b64))
        ssh.get_host_keys().add(hostname=host, keytype=host_key_type, key=host_key)
        ssh.connect(
            username=username,
            password=password,
            hostname=host,
            port=port,
            look_for_keys=False,
            allow_agent=False,
        )
        with ssh, ssh.open_sftp() as sftp:
            yield cls(name=name.upper(), sftp=sftp)

    def list_file_info(self, dir: str) -> list[dict[str, Any]]:
        """List files in a remote directory."""
        try:
            file_list = self.sftp.listdir_attr(dir)
        except FileNotFoundError as exc:
            raise FileNotFoundError(f"File directory {dir} not found: {exc}") from exc
        out = [
            {"filename": i.filename, "size": i.st_size, "update_date": i.st_mtime}
            for i in file_list
        ]
        logger.info("Files in %s: %s", dir, out)
        return out

    def download(self, dir: str, name: str) -> bytes:
        """Load a file from a remote directory."""
        fh = io.BytesIO()
        try:
            self.sftp.chdir(dir)
            self.sftp.getfo(remotepath=name, fl=fh)
        except FileNotFoundError as exc:
            raise FileNotFoundError(f"File {name} not found: {exc}") from exc
        fh.seek(0)
        logger.info("File loaded: %s", name)
        return fh.read()
