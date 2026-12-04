"""Local and FTP/SFTP file I/O implementations for Overload.

This module contains classes to load files from and write files to local
directories and remote FTP/SFTP servers. The classes that interact with remote
directories within this module use the BookOps/file-retriever library.
The classes within this module are concrete implementations of the `FileRetriever`,
`FileStorage` and `FileWriter` protocols within the domain model.
"""

from __future__ import annotations

import base64
import io
import logging
import os
import pickle
from pathlib import Path
from typing import Any

import paramiko

from overload_web.domain.pvf import aggregate, ports
from overload_web.domain.shared.exceptions import RecordNotFoundError

logger = logging.getLogger(__name__)


class LocalFileStorage(ports.FileStorage):
    """Performs file I/O operations on local storage."""

    def __init__(self, base_path: str = "temp/uploads") -> None:
        """Initialize `LocalFileStorage` object.

        Args:
            base_path: directory where files should be read/written as a string.

        """
        self.base_path = Path(base_path)
        self.base_path.mkdir(exist_ok=True)

    def delete(self, reference: str) -> None:
        """Delete an uploaded file from local storage."""
        path = Path(reference)
        if path.exists():
            path.unlink()
            logger.info("Deleted original file: %s", path)

    def delete_intermediate_records(self, id: str) -> None:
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

    def load_intermediate_records(self, id: str) -> aggregate.AbstractProcessingJob:
        """Deserialize the domain objects back into memory."""
        file_path = self.base_path / f"{id}_state.pkl"

        if not file_path.exists():
            raise RecordNotFoundError(
                resource_type="bytes object", resource_id=f"{id}_state.pkl"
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
        self, id: str, job: aggregate.AbstractProcessingJob
    ) -> None:
        """Serialize the intermediate domain objects to disk."""
        file_path = self.base_path / f"{id}_state.pkl"
        with open(file_path, "wb") as f:
            pickle.dump(job, f)


class LocalFileRetriever(ports.FileRetriever):
    """Loads files from the local filesystem.

    This class implements the `FileRetriever` protocol by listing and loading file
    contents from a specific directory on a local computer.
    """

    def download(self, dir: str, name: str) -> bytes:
        """Load a file from a local directory."""
        with open(os.path.join(dir, name), "rb") as fh:
            file = fh.read()
        logger.info("File loaded: %s", name)
        return file

    def list_files(self, dir: str) -> list[str]:
        """List available files in a local directory."""
        files = os.listdir(dir)
        logger.info("Files in %s: %s", dir, files)
        return files


class LocalFileWriter(ports.FileWriter):
    """Writes files to the local filesystem.

    This class implements the `FileWriter` protocol by writing binary content
    to files within a specific directory on a local computer.
    """

    def write(self, dir: str, file: bytes, filename: str) -> str:
        """Write a file to a local directory."""
        path = os.path.join(dir, filename)
        with open(path, "wb") as f:
            f.write(file)
        logger.info("Writing file to directory: %s", path)
        return path


class SFTPFileRetriever(ports.FileRetriever):
    """Loads files from a remote FTP/SFTP server.

    Implements the `FileRetriever` protocol using the file-retriever library
    to connect to an FTP/SFTP server.
    """

    def __init__(
        self, name: str, username: str, password: str, host: str, port: int
    ) -> None:
        """Initialize `SFTPFileRetriever` instance.

        Args:
            host: the client's host
            name: the name of the SFTP client (ie. NSDROP)
            password: the password to use when logging into the client
            port: the client's port
            username: the username to use when logging into the client

        """
        self.name = name.upper()

        host = os.environ["NSDROP_HOST"]
        ssh = paramiko.SSHClient()
        ssh.set_missing_host_key_policy(paramiko.RejectPolicy())
        host_key = paramiko.RSAKey(data=base64.b64decode(os.environ["NSDROP_HOST_KEY"]))
        ssh.get_host_keys().add(
            hostname=host, keytype=os.environ["NSDROP_HOST_KEY_TYPE"], key=host_key
        )
        ssh.connect(
            username=username,
            password=password,
            hostname=host,
            port=port,
            look_for_keys=False,
            allow_agent=False,
        )
        self.sftp = ssh.open_sftp()

    def list_file_info(self, dir: str) -> list[dict[str, Any]]:
        """List files in a remote directory."""
        out: list[dict[str, Any]] = []
        file_list = self.sftp.listdir_attr(dir)
        for file in file_list:
            out.append(
                {
                    "filename": file.filename,
                    "size": file.st_size,
                    "update_date": file.st_mtime,
                }
            )
        logger.info("Files in %s: %s", dir, out)
        return out

    def list_files(self, dir: str) -> list[str]:
        """List files in a remote directory."""
        file_list = self.sftp.listdir(dir)
        logger.info("Files in %s: %s", dir, file_list)
        return file_list

    def download(self, dir: str, name: str) -> bytes:
        """Load a file from a remote directory."""
        fh = io.BytesIO()
        self.sftp.chdir(dir)
        self.sftp.getfo(remotepath=name, fl=fh)
        fh.seek(0)
        logger.info("File loaded: %s", name)
        return fh.read()
