"""End-to-end tests for overload."""

import pytest
from fastapi.testclient import TestClient
from sqlmodel import create_engine
from starlette.exceptions import HTTPException as StarletteHTTPException

from overload_web.application.pvf import file_handling, queries, report_service
from overload_web.domain.pvf import aggregate, files, ports
from overload_web.infrastructure import file_io, message_bus, tables
from overload_web.main import app


class FakeFetcher:
    def _get_credentials(self) -> str:
        return "creds"


class FakeFTPClient:
    def __init__(self) -> None:
        self.name = "foo"

    def __enter__(self):
        pass

    def __exit__(self, *args, **kwargs):
        pass

    @classmethod
    def connect(cls, *args, **kwargs):
        return cls(*args, **kwargs)


class FakeFileStorage:
    def __init__(self) -> None:
        self.base_path = "temp/uploads"

    def save(self):
        return "foo"

    def load(self):
        return b"foo"


class FakeUnitOfWork(ports.UnitOfWorkProtocol):
    def __enter__(self):
        pass

    def __exit__(self, *args, **kwargs):
        pass

    def commit(self):
        pass

    def rollback(self):
        pass


@pytest.fixture
def overrides(monkeypatch):
    def fetcher(*args, **kwargs):
        return FakeFetcher()

    def client(*args, **kwargs):
        return FakeFTPClient()

    def storage(*args, **kwargs):
        return FakeFileStorage()

    def uow(*args, **kwargs):
        return FakeUnitOfWork()

    monkeypatch.setattr(
        "overload_web.infrastructure.sierra_clients.FetcherFactory.make", fetcher
    )
    monkeypatch.setattr(
        "overload_web.infrastructure.file_io.SFTPFileRetriever.connect", client
    )
    monkeypatch.setattr("overload_web.infrastructure.file_io.S3FileStorage", storage)

    monkeypatch.setattr(
        "overload_web.infrastructure.unit_of_work.SqlModelUnitOfWork", uow
    )


@pytest.fixture
def engine_override(monkeypatch):
    def engine(*args, **kwargs):
        return create_engine("sqlite:///:memory:")

    monkeypatch.setattr("overload_web.infrastructure.db_handler.create_engine", engine)


@pytest.fixture
def s3_storage(s3_client):
    return file_io.S3FileStorage(
        bucket="test-bucket", prefix="uploads", client=s3_client
    )


@pytest.mark.usefixtures("overrides")
class TestApp:
    client = TestClient(app, raise_server_exceptions=False)
    app.state.engine = create_engine("sqlite:///:memory:")
    base_url = client.base_url

    def test_files_router_list_remote_files_get(self, mocker):
        files = mocker.Mock(return_value=[{"filename": "foo.mrc"}])
        mocker.patch.object(file_handling.ListVendorFiles, "execute", files)
        response = self.client.get("/files/remote/list?vendor=foo")
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert response.url == f"{self.base_url}/files/remote/list?vendor=foo"
        assert sorted(response.context.keys()) == sorted(["files", "request", "vendor"])
        assert response.context["files"] == [{"filename": "foo.mrc"}]

    def test_files_router_select_ftp_file(self, stub_uuid, mocker):
        download = mocker.Mock(
            return_value=files.VendorFile(content=b"", filename="bar.mrc")
        )
        upload = mocker.Mock()
        mocker.patch.object(file_handling.DownloadVendorFile, "execute", download)
        mocker.patch.object(message_bus.MessageBus, "send", upload)
        response = self.client.post(
            "/files/remote/select?vendor=foo",
            data={"remote_file": "bar.mrc", "workflow_id": stub_uuid},
        )
        assert response.status_code == 204
        assert response.url == f"{self.base_url}/files/remote/select?vendor=foo"
        assert dict(response.headers.items()) == {
            "hx-trigger": "workflow-files-changed"
        }

    def test_files_router_download_file(self, mocker):
        file = mocker.Mock(
            return_value=files.VendorFile(content=b"filecontent", filename="foo.mrc")
        )
        mocker.patch.object(queries, "get_processed_file", file)
        response = self.client.get("/files/download/1")
        assert response.status_code == 200
        assert response.url == f"{self.base_url}/files/download/1"
        assert dict(response.headers.items()) == {
            "content-disposition": "attachment; filename*=UTF-8''foo.mrc",
            "content-length": "11",
            "content-type": "application/octet-stream",
        }
        assert response.content == b"filecontent"

    def test_files_router_list_workflow_files(self, stub_uuid, mocker):
        file = {
            "filename": "baz.mrc",
            "reference": "baz",
            "workflow_id": stub_uuid,
            "source": "local",
        }
        file_list = mocker.Mock(return_value=[file])
        mocker.patch.object(queries, "list_workflow_files", file_list)
        response = self.client.get(f"/files/list?workflow_id={stub_uuid}")
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert response.url == f"{self.base_url}/files/list?workflow_id={stub_uuid}"
        assert len(response.context["files"]) == 1
        assert response.context["files"][0]["filename"] == "baz.mrc"
        assert response.context["files"][0]["source"] == "local"

    def test_files_router_upload_file(self, stub_uuid, mocker):
        mock = mocker.Mock()
        mocker.patch.object(message_bus.MessageBus, "send", mock)
        response = self.client.post(
            "/files/upload",
            data={"vendor": None, "workflow_id": str(stub_uuid)},
            files={"file": ("baz.mrc", b"", "text/plain")},
        )
        assert response.status_code == 204
        assert response.url == f"{self.base_url}/files/upload"
        assert dict(response.headers.items()) == {
            "hx-trigger": "workflow-files-changed"
        }

    def test_files_router_remove_file(self, stub_uuid, mocker):
        mock = mocker.Mock()
        mocker.patch.object(message_bus.MessageBus, "send", mock)
        response = self.client.post(
            "/files/remove?file_id=1", data={"workflow_id": stub_uuid}
        )
        assert response.status_code == 204
        assert response.url == f"{self.base_url}/files/remove?file_id=1"
        assert dict(response.headers.items()) == {
            "hx-trigger": "workflow-files-changed"
        }

    def test_files_router_cleanup(self, stub_uuid, mocker):
        mock = mocker.Mock()
        mocker.patch.object(message_bus.MessageBus, "send", mock)
        response = self.client.post("/files/cleanup", data={"workflow_id": stub_uuid})
        assert response.status_code == 204
        assert response.url == f"{self.base_url}/files/cleanup"
        assert dict(response.headers.items()) == {
            "hx-trigger": "workflow-files-changed"
        }

    def test_files_router_cleanup_s3(self, stub_uuid, mocker, s3_storage):
        mock = mocker.Mock()
        mocker.patch.object(message_bus.MessageBus, "send", mock)
        response = self.client.post("/files/cleanup", data={"workflow_id": stub_uuid})
        assert response.status_code == 204
        assert response.url == f"{self.base_url}/files/cleanup"
        assert dict(response.headers.items()) == {
            "hx-trigger": "workflow-files-changed"
        }

    def test_frontend_router_root_get(self):
        response = self.client.get("/")
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert "Overload Web" in response.text
        assert response.url == f"{self.base_url}/"

    def test_frontend_router_vendor_file_page_get(self, engine_override):
        with TestClient(app) as client:
            response = client.get("/process")
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert "Process Vendor File" in response.text
        assert response.url == f"{self.base_url}/process"
        assert response.context["page_title"] == "Process Vendor File"

    @pytest.mark.parametrize(
        "library, collection, record_type",
        [("nypl", "BL", "acq"), ("nypl", "RL", "cat"), ("bpl", "", "sel")],
    )
    def test_frontend_router_get_context_update(
        self, library, collection, record_type, engine_override
    ):
        with TestClient(app) as client:
            response = client.get(
                f"/context/header?library={library}&collection={collection}&record_type={record_type}"
            )
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert response.context["library"] == library
        assert response.context["collection"] == collection
        assert response.context["record_type"] == record_type
        assert (
            response.url
            == f"{self.base_url}/context/header?library={library}&collection={collection}&record_type={record_type}"
        )

    @pytest.mark.parametrize(
        "library, collection, collection_disabled",
        [("nypl", "BL", False), ("nypl", "RL", False), ("bpl", "", True)],
    )
    def test_frontend_router_get_collection_select(
        self, library, collection, collection_disabled, engine_override
    ):
        with TestClient(app) as client:
            response = client.get(
                f"/context/collection?library={library}&collection={collection}"
            )
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert response.context["collection"] == collection
        assert response.context["collection_disabled"] == collection_disabled
        assert (
            response.url
            == f"{self.base_url}/context/collection?library={library}&collection={collection}"
        )

    def test_frontend_router_wc2sierra_page_get(self, engine_override):
        with TestClient(app) as client:
            response = client.get("/wc2sierra")
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert "WorldCat2Sierra" in response.text
        assert response.url == f"{self.base_url}/wc2sierra"
        assert response.context["page_title"] == "WorldCat2Sierra"

    def test_ot_router_get_template_form(self, engine_override):
        with TestClient(app) as client:
            response = client.get("/ot/section")
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert sorted(response.context.keys()) == sorted(
            [
                "request",
                "fixed_fields",
                "material_form",
                "matchpoints",
                "var_fields",
                "record_type",
            ]
        )
        assert response.url == f"{self.base_url}/ot/section"

    def test_ot_router_create_template(self, mocker):
        mock = mocker.Mock()
        mocker.patch.object(message_bus.MessageBus, "send", mock)
        response = self.client.post(
            "/ot/template",
            data={"name": "Foo", "agent": "Bar", "primary_matchpoint": "isbn"},
        )
        assert response.status_code == 204
        assert dict(response.headers.items()) == {"hx-trigger": "templates-changed"}
        assert response.url == f"{self.base_url}/ot/template"

    def test_ot_router_get_template(self, mocker, engine_override):
        template = mocker.Mock()
        mocker.patch.object(queries, "get_order_template", template)
        with TestClient(app) as client:
            response = client.get("/ot/template?template_id=1")
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert sorted(response.context.keys()) == sorted(
            [
                "request",
                "template",
                "fixed_fields",
                "material_form",
                "matchpoints",
                "var_fields",
            ]
        )
        assert response.url == f"{self.base_url}/ot/template?template_id=1"

    def test_ot_router_get_template_list(self, mocker):
        templates = mocker.Mock(return_value=[])
        mocker.patch.object(queries, "list_order_templates", templates)
        response = self.client.get("/ot/templates")
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert sorted(response.context.keys()) == ["request", "templates"]
        assert response.url == f"{self.base_url}/ot/templates"

    def test_ot_router_update_template(self, mocker):
        mock = mocker.Mock()
        mocker.patch.object(message_bus.MessageBus, "send", mock)
        response = self.client.patch(
            "/ot/template",
            data={
                "name": "foo",
                "agent": "bar",
                "primary_matchpoint": "upc",
                "lang": "rus",
                "template_id": 1,
            },
        )
        assert response.status_code == 204
        assert dict(response.headers.items()) == {"hx-trigger": "templates-changed"}
        assert response.url == f"{self.base_url}/ot/template"

    def test_pvf_router_initialize_workflow(self, mocker):
        mock_obj = mocker.Mock()
        mocker.patch.object(message_bus.MessageBus, "send", mock_obj)
        response = self.client.post("/pvf/workflow")
        assert response.status_code == 200
        assert 'name="workflow_id"' in response.text
        assert response.url == f"{self.base_url}/pvf/workflow"

    @pytest.mark.parametrize(
        "record_type, context_data",
        [
            (
                "acq",
                {
                    "vendor": "INGRAM",
                    "primary_matchpoint": "isbn",
                    "name": "foo",
                    "agent": "bar",
                    "id": 1,
                },
            ),
            ("cat", {}),
            (
                "sel",
                {
                    "vendor": "INGRAM",
                    "primary_matchpoint": "isbn",
                    "name": "foo",
                    "agent": "bar",
                    "id": 1,
                },
            ),
        ],
    )
    @pytest.mark.parametrize("collection", ["BL", "RL"])
    def test_pvf_router_process_nypl(
        self, collection, record_type, context_data, stub_uuid, mocker
    ):
        mock = mocker.Mock()
        mocker.patch.object(message_bus.MessageBus, "send", mock)
        context = {
            "library": "nypl",
            "collection": collection,
            "record_type": record_type,
            "workflow_id": stub_uuid,
        }
        context.update(context_data)
        response = self.client.post("/pvf/process", data=context)
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert response.url == f"{self.base_url}/pvf/process"

    @pytest.mark.parametrize(
        "collection", [{"collection": ""}, {"collection": None}, {}]
    )
    @pytest.mark.parametrize(
        "record_type, context_data",
        [
            (
                "acq",
                {
                    "vendor": "INGRAM",
                    "primary_matchpoint": "isbn",
                    "name": "foo",
                    "agent": "bar",
                    "id": 1,
                },
            ),
            ("cat", {}),
            (
                "sel",
                {
                    "vendor": "INGRAM",
                    "primary_matchpoint": "isbn",
                    "name": "foo",
                    "agent": "bar",
                    "id": 1,
                },
            ),
        ],
    )
    def test_pvf_router_process_bpl(
        self, collection, record_type, context_data, stub_uuid, mocker
    ):
        mock = mocker.Mock()
        mocker.patch.object(message_bus.MessageBus, "send", mock)
        context = {
            "library": "bpl",
            "record_type": record_type,
            "workflow_id": stub_uuid,
        }
        context.update(context_data)
        context.update(collection)
        response = self.client.post("/pvf/process", data=context)
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert response.url == f"{self.base_url}/pvf/process"

    @pytest.mark.parametrize(
        "collection", [{"collection": ""}, {"collection": None}, {}]
    )
    def test_pvf_router_process_nypl_collection_error(
        self, collection, stub_uuid, caplog
    ):
        """Tests incorrect collection passed to `ProcessingContext` called in `deps.py`."""
        context = {
            "library": "nypl",
            "record_type": "cat",
            "vendor": "FOO",
            "workflow_id": stub_uuid,
        }
        context.update(collection)
        response = self.client.post("/pvf/process", data=context)
        assert response.status_code == 422
        assert "Validation error on /pvf/process: " in caplog.text
        assert "Value error, Collection is required for NYPL records." in caplog.text

    def test_pvf_router_process_bpl_collection_error(self, stub_uuid, caplog):
        """Tests incorrect collection passed to `ProcessingContext` called in `deps.py`."""
        context = {
            "library": "bpl",
            "collection": "BL",
            "record_type": "sel",
            "vendor": "FOO",
            "workflow_id": stub_uuid,
        }
        response = self.client.post("/pvf/process", data=context)
        assert response.status_code == 422
        assert "Validation error on /pvf/process: " in caplog.text
        assert (
            "Value error, Collection should be `None` for BPL records." in caplog.text
        )

    def test_pvf_router_workflow_status_check_pending(self, stub_uuid, mocker):
        mock_obj = mocker.Mock(
            return_value=tables.WorkflowStateModel(id=stub_uuid, status="PENDING")
        )
        mocker.patch.object(queries, "get_workflow_state", mock_obj)
        response = self.client.get(f"/pvf/workflow/{stub_uuid}/status")
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert "Processing vendor file..." in response.text
        assert response.url == f"{self.base_url}/pvf/workflow/{stub_uuid}/status"

    def test_pvf_router_workflow_status_check_completed(self, stub_uuid, mocker):
        mock_obj = mocker.Mock(
            return_value=tables.WorkflowStateModel(
                id=stub_uuid, status="COMPLETED", record_type="acq"
            )
        )
        mock_batch = mocker.Mock(
            return_value=aggregate.ProcessedFileBatch(
                id=stub_uuid,
                file_names=[],
                missing_barcodes=[],
                stats=[],
                files=[],
                record_type="cat",
            )
        )
        mocker.patch.object(queries, "get_workflow_state", mock_obj)
        mocker.patch.object(queries, "get_batch_data", mock_batch)
        response = self.client.get(f"/pvf/workflow/{stub_uuid}/status")
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert "workflow_id" in response.context
        assert "vendor_report" in response.context
        assert response.url == f"{self.base_url}/pvf/workflow/{stub_uuid}/status"

    def test_pvf_router_workflow_status_check_failed(self, stub_uuid, mocker):
        mock_obj = mocker.Mock(
            return_value=tables.WorkflowStateModel(
                id=stub_uuid,
                status="FAILED",
                error_message="Workflow failed",
                error="Foo",
            )
        )
        mocker.patch.object(queries, "get_workflow_state", mock_obj)
        response = self.client.get(f"/pvf/workflow/{stub_uuid}/status")
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert (
            '<span class="alert-dismiss" role="button" aria-label="Dismiss alert"></span>'
            in response.text
        )
        assert response.url == f"{self.base_url}/pvf/workflow/{stub_uuid}/status"

    def test_reports_router_write_report_to_google_sheet(self, stub_uuid, mocker):
        mock_data = mocker.Mock(return_value=([{"foo": "bar"}], [{"foo": "bar"}]))
        mocker.patch.object(queries, "get_processing_report", mock_data)
        mock = mocker.Mock()
        mocker.patch.object(report_service.WriteOutputReport, "execute", mock)
        response = self.client.post("/reports/write", data={"workflow_id": stub_uuid})
        assert response.status_code == 200
        assert response.url == f"{self.base_url}/reports/write"
        assert (
            'class="status-banner status-ok">Processing Statistics Saved'
            in response.text
        )

    @pytest.mark.parametrize(
        "library, collection", [("nypl", "BL"), ("nypl", "RL"), ("bpl", "")]
    )
    def test_wc2s_router_match_record(self, library, collection, mock_wc_session):
        context = {
            "library": library,
            "collection": collection,
            "id_type": "isbn",
            "material_type": "print",
            "action": "catalog",
            "record_level": "1",
            "cat_agency": "any",
            "cat_rules": "any",
            "data_source": "id",
        }
        response = self.client.post(
            "/wc2s/match_record",
            data=context,
            files={"file": ("foo.txt", b"9781234567890", "text/plain")},
        )
        assert response.status_code == 200
        assert hasattr(response, "context")
        assert isinstance(response.context, dict)
        assert len(response.context["wc2s_results"]) > 0
        assert response.url == f"{self.base_url}/wc2s/match_record"

    def test_wc2s_router_match_record_unicode_error(self, mock_wc_session, caplog):
        context = {
            "library": "nypl",
            "collection": "BL",
            "id_type": "isbn",
            "material_type": "print",
            "action": "catalog",
            "record_level": "1",
            "cat_agency": "any",
            "cat_rules": "any",
            "data_source": "id",
        }
        response = self.client.post(
            "/wc2s/match_record",
            data=context,
            files={"file": ("foo.txt", b"\x80", "text/plain")},
        )
        assert response.status_code == 422
        assert "Invalid file encoding on /wc2s/match_record" in caplog.text

    def test_health_check(self):
        response = self.client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}

    def test_request_validation_error(self, mocker, caplog):
        mock = mocker.Mock()
        mocker.patch.object(message_bus.MessageBus, "send", mock)
        response = self.client.get("/files/list")
        assert response.status_code == 422
        assert "Validation error on /files/list: " in caplog.text
        assert (
            "Validation error on /files/list: [{'type': 'missing', 'loc': ('query', 'workflow_id'), 'msg': 'Field required', 'input': None}]"
            in caplog.text
        )

    def test_timeout_error(self, stub_uuid, mocker, caplog):
        error = mocker.Mock(side_effect=TimeoutError())
        mocker.patch.object(queries, "list_workflow_files", error)
        response = self.client.get(f"/files/list?workflow_id={stub_uuid}")
        assert response.status_code == 504
        assert "Timeout on /files/list: " in caplog.text
        assert (
            "The operation took too long to respond. Please try again." in response.text
        )

    def test_missing_storage_settings(self, stub_uuid, monkeypatch, caplog):
        monkeypatch.delenv("S3_BUCKET")
        monkeypatch.setenv("POSTGRES_PASSWORD", "do-not-log-me")
        response = self.client.post(
            "/files/upload",
            data={"vendor": None, "workflow_id": str(stub_uuid)},
            files={"file": ("baz.mrc", b"", "text/plain")},
        )
        assert response.status_code == 500
        assert (
            "Unhandled error on /files/upload: Missing or invalid settings: S3_BUCKET"
            in caplog.text
        )
        assert "do-not-log-me" not in caplog.text

    @pytest.mark.parametrize(
        "status_code, title", [(404, "Not Found"), (405, "Request Failed")]
    )
    def test_http_exception(self, stub_uuid, mocker, status_code, title):
        error = mocker.Mock(side_effect=StarletteHTTPException(status_code=status_code))
        mocker.patch.object(queries, "list_workflow_files", error)
        response = self.client.get(f"/files/list?workflow_id={stub_uuid}")
        assert response.status_code == status_code
        assert title in response.text

    def test_http_exception_hx_headers(self, stub_uuid, mocker):
        error = mocker.Mock(side_effect=StarletteHTTPException(status_code=404))
        mocker.patch.object(queries, "list_workflow_files", error)
        response = self.client.get(
            f"/files/list?workflow_id={stub_uuid}", headers={"HX-Request": "true"}
        )
        assert response.status_code == 404
        assert (
            '<span class="alert-dismiss" role="button" aria-label="Dismiss alert"></span>'
            in response.text
        )

    def test_unexpected_exception(self, mocker, caplog):
        error = mocker.Mock(side_effect=IndexError("Foo"))
        mocker.patch.object(queries, "list_workflow_files", error)
        response = self.client.get("/files/list?workflow_id=1")
        assert response.status_code == 500
        assert "Unhandled error on /files/list" in caplog.text
        assert "Unexpected System Error" in response.text
