import datetime
import random
import uuid
from typing import Any

import boto3
import pytest
import requests
from bookops_worldcat.errors import BookopsWorldcatError
from moto import mock_aws

from overload_web.application.pvf.workflow_manager import WorkflowManager
from overload_web.bootstrap import bootstrap_message_bus
from overload_web.domain.pvf import (
    aggregate,
    files,
    models,
    order_templates,
    ports,
    services,
)
from overload_web.infrastructure import oclc, sierra_clients, tables, unit_of_work
from overload_web.settings import get_settings

STUB_ID = uuid.uuid4()


@pytest.fixture(autouse=True)
def test_env(caplog, monkeypatch):
    caplog.set_level("DEBUG")
    monkeypatch.setenv("NYPL_PLATFORM_CLIENT_KEY", "foo")
    monkeypatch.setenv("NYPL_PLATFORM_SECRET", "bar")
    monkeypatch.setenv("NYPL_PLATFORM_OAUTH", "baz")
    monkeypatch.setenv("NYPL_PLATFORM_TARGET", "dev")
    monkeypatch.setenv("NSDROP_USER", "foo")
    monkeypatch.setenv("NSDROP_PASSWORD", "bar")
    monkeypatch.setenv("NSDROP_HOST", "baz")
    monkeypatch.setenv("NSDROP_PORT", "22")
    monkeypatch.setenv("NSDROP_HOST_KEY", "YWJj")
    monkeypatch.setenv("NSDROP_HOST_KEY_TYPE", "spam")
    monkeypatch.setenv("BPL_SOLR_CLIENT_KEY", "foo")
    monkeypatch.setenv("BPL_SOLR_TARGET", "test")
    monkeypatch.setenv("GOOGLE_SHEET_TOKEN", "foo")
    monkeypatch.setenv("GOOGLE_SHEET_REFRESH_TOKEN", "bar")
    monkeypatch.setenv("GOOGLE_SHEET_CLIENT_KEY", "baz")
    monkeypatch.setenv("GOOGLE_SHEET_CLIENT_SECRET", "qux")
    monkeypatch.setenv("GOOGLE_SHEET_NAME", "sheet")
    monkeypatch.setenv("GOOGLE_SHEET_ID", "id")
    monkeypatch.setenv("NYPL_WORLDCAT_CLIENT_KEY", "foo")
    monkeypatch.setenv("NYPL_WORLDCAT_SECRET", "bar")
    monkeypatch.setenv("BPL_WORLDCAT_CLIENT_KEY", "foo")
    monkeypatch.setenv("BPL_WORLDCAT_SECRET", "bar")
    monkeypatch.setenv("DB_TYPE", "sqlite")
    monkeypatch.setenv("POSTGRES_USER", "bar")
    monkeypatch.setenv("POSTGRES_PASSWORD", "baz")
    monkeypatch.setenv("POSTGRES_HOST", "qux")
    monkeypatch.setenv("POSTGRES_PORT", "1")
    monkeypatch.setenv("POSTGRES_DB", "1")
    monkeypatch.setenv("S3_BUCKET", "test-bucket")
    monkeypatch.delenv("AWS_ENDPOINT_URL", raising=False)
    monkeypatch.delenv("AWS_ENDPOINT_URL_S3", raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


class MockHTTPResponse:
    def __init__(
        self, status_code: int, ok: bool, _json: dict, _content: bytes | None = None
    ):
        self.status_code = status_code
        self.ok = ok
        self._json = _json
        self._content = _content

    @property
    def content(self):
        return self._content

    def json(self):
        return self._json


class FakeSierraSession(sierra_clients.SierraSessionProtocol):
    def _get_credentials(self):
        return "foo"

    def _get_bibs_by_bib_id(self, value: str | int):
        pass

    def _get_bibs_by_isbn(self, value: str | int):
        pass

    def _get_bibs_by_issn(self, value: str | int):
        pass

    def _get_bibs_by_control_number(self, value: str | int):
        pass

    def _get_bibs_by_upc(self, value: str | int):
        pass

    def _parse_response(self, response: requests.Response) -> list[dict[str, Any]]:
        return [{"id": "123456789", "title": "foo"}]


@pytest.fixture
def mock_sierra_session(monkeypatch):
    def response(*args, **kwargs):
        record = {"id": "123456789", "title": "foo"}
        json = {"response": {"docs": [record]}, "data": [record]}
        return MockHTTPResponse(status_code=200, ok=True, _json=json)

    def token_response(*args, **kwargs):
        token_json = {"access_token": "foo", "expires_in": 10}
        return MockHTTPResponse(status_code=200, ok=True, _json=token_json)

    monkeypatch.setattr("requests.Session.get", response)
    monkeypatch.setattr("requests.post", token_response)
    return FakeSierraSession()


@pytest.fixture
def mock_wc_session(monkeypatch):
    def response(*args, **kwargs):
        json = {
            "numberOfRecords": 1,
            "briefRecords": [
                {
                    "oclcNumber": "1103229133",
                    "title": "Foo: bar",
                    "creator": "Baz",
                    "language": "eng",
                    "generalFormat": "Book",
                    "specificFormat": "PrintBook",
                    "isbns": ["9781470398842"],
                    "catalogingInfo": {
                        "catalogingAgency": "DLC",
                        "transcribingAgency": "DLC",
                        "catalogingLanguage": "eng",
                        "levelOfCataloging": " ",
                    },
                    "date": {"replaceDate": "260901"},
                }
            ],
            "date": {"replaceDate": "260901"},
        }
        return MockHTTPResponse(status_code=200, ok=True, _json=json, _content=b"")

    def token_response(*args, **kwargs):
        token_json = {
            "access_token": "foo",
            "expires_at": "2020-08-23 01:00:00Z",
            "token_type": "bearer",
        }
        return MockHTTPResponse(status_code=200, ok=True, _json=token_json)

    monkeypatch.setattr("requests.Session.send", response)
    monkeypatch.setattr("requests.post", token_response)
    return FakeOCLCSession()


@pytest.fixture
def mock_wc_session_error(monkeypatch, mock_wc_session):
    def worldcat_error(*args, **kwargs):
        raise BookopsWorldcatError

    def token_response(*args, **kwargs):
        now = datetime.datetime.now(tz=datetime.UTC)
        new_expiration = now + datetime.timedelta(hours=1)
        token_json = {
            "access_token": "foo",
            "expires_at": datetime.datetime.strftime(
                new_expiration, "%Y-%m-%d %H:%M:%SZ"
            ),
            "token_type": "bearer",
        }
        return MockHTTPResponse(status_code=200, ok=True, _json=token_json)

    monkeypatch.setattr("requests.Session.send", worldcat_error)
    monkeypatch.setattr("requests.post", token_response)
    return FakeOCLCSession()


class FakeOCLCSession(oclc.OclcSessionProtocol):
    def _get_credentials(self, *args, **kwargs):
        return "foo"

    def _check_authorization(self):
        pass

    def _parse_brief_record_response(self, response: requests.Response):
        return [
            {
                "oclcNumber": "12345678",
                "date": "2020",
                "title": "Foo.",
                "creator": "Bar",
                "language": "eng",
                "generalFormat": "Book",
                "specificFormat": "PrintBook",
                "isbns": [],
                "mergedOclcNumbers": [],
                "catalogingInfo": {
                    "catalogingAgency": "N$T",
                    "transcribingAgency": "N$T",
                    "catalogingLanguage": "eng",
                    "levelOfCataloging": "7",
                },
            }
        ]

    def _prepare_and_send_request(self, request: requests.Request):
        pass

    def _brief_bibs_get_by_id(self, params: dict[str, Any]):
        pass

    def _full_bib_get_by_id(self, oclc_number: str | int):
        return MockHTTPResponse(status_code=200, ok=True, _json={}, _content=b"")

    def _full_bib_json_get_by_id(self, oclc_number: str):
        return MockHTTPResponse(
            status_code=200, ok=True, _json={"date": {"replaceDate": "200801"}}
        )


@pytest.fixture
def fake_oclc_fetcher():
    return oclc.WorldcatFetcher(session=FakeOCLCSession())


@pytest.fixture
def fake_oclc_fetcher_no_matches(monkeypatch):
    def empty_list(*rgs, **kwargs):
        return []

    monkeypatch.setattr(oclc.WorldcatFetcher, "get_brief_bibs_by_id", empty_list)
    return oclc.WorldcatFetcher(session=FakeOCLCSession())


def create_stub_bib(record_type: str):
    number = random.randint(0, 10000)
    barcode = f"33333{str(number).zfill(8)}"
    return models.DomainBib(
        library="nypl",
        collection="BL",
        isbn="9781234567890",
        title="Foo",
        record_type=record_type,
        binary_data=b"",
        barcodes=[barcode],
        orders=[],
        vendor_info=models.VendorInfo(
            name="UNKNOWN", bib_fields=[], matchpoints={"primary_matchpoint": "isbn"}
        ),
        parsed_fields=[],
    )


class FakeMatcher(services.BibMatcher):
    def __init__(self):
        self.fetcher = None
        self.response = {
            "call_number": "Foo",
            "id": "12345",
            "isbn": ["9781234567890"],
            "sm_bib_varfields": ["005 || 20200101000001.0", "024 || {{a}} 12345"],
            "sm_item_data": ['{"barcode": "33333123456789"}'],
            "ss_marc_tag_001": "ocn123456789",
            "ss_marc_tag_003": "OCoLC",
            "ss_marc_tag_005": "20000101010000.0",
            "title": "Record 1",
        }

    def match_order_record(self, *args, **kwargs):
        return [self.response]

    def match_full_record(self, *args, **kwargs):
        return [self.response]


class FakeParser(services.BibParser):
    def __init__(self):
        self.count = 1

    def combine_marc_files(self, data, *args, **kwargs):
        self.count = len(data)
        return b""

    def parse_marc_data(self, *args, **kwargs):
        return [create_stub_bib("cat") for _ in [None] * self.count]


class FakeUpdater(services.BibUpdater):
    def __init__(self):
        self.handler = None

    def apply_field_updates(self, *args, **kwargs):
        pass

    def get_full_record_updates(self, *args, **kwargs):
        return []

    def get_order_level_updates(self, *args, **kwargs):
        return []

    def write(self, *args, **kwargs):
        return b""


class FakeBatchRepository(unit_of_work.PVFBatchRepository):
    BATCH = aggregate.ProcessedFileBatch(
        files=[aggregate.ProcessedFile(filename="foo.mrc", records=b"")],
        stats=[
            {
                "action": "insert",
                "call_number": "Foo",
                "call_number_match": True,
                "duplicate_records": [],
                "mixed": [],
                "other": [],
                "resource_id": "12345",
                "target_bib_id": "23456",
                "target_call_no": "Foo",
                "target_title": None,
                "updated_by_vendor": False,
                "vendor": "UNKNOWN",
            }
        ],
        file_names=["foo.mrc"],
        missing_barcodes=[],
        record_type="foo",
        id=STUB_ID,
    )

    def __init__(self):
        self.session = None

    def get(self, id):
        return self.BATCH

    def save(self, obj):
        batch = obj
        batch.id = 1
        return batch


class FakeIncomingFileRepository(unit_of_work.IncomingFileRepository):
    FILE = files.IncomingFile(
        id="1",
        filename="foo.mrc",
        workflow_id=STUB_ID,
        source="local",
        reference="temp/foo.mrc",
    )

    def __init__(self):
        self.session = None

    def get(self, id):
        return self.FILE

    def delete(self, id):
        pass

    def list_by_id(self, id):
        files = self.FILE
        files.workflow_id = id
        return [files]

    def save(self, obj):
        return obj


class FakeProcessedFileRepository(unit_of_work.ProcessedFileRepository):
    def __init__(self):
        self.session = None

    def get(self, id):
        return tables.ProcessedFileModel(
            id=id, workflow_id=STUB_ID, filename="foo.mrc", records=b""
        )


class FakeTemplateRepository(unit_of_work.OrderTemplateRepository):
    def __init__(self):
        self.session = None
        self.templates = []

    def get(self, id):
        templates = [i for i in self.templates if i.id in [id, int(id)]]
        if templates:
            return templates[0]
        return None

    def list_templates(self, offset=0, limit=5):
        return self.templates

    def save(self, obj):
        if not getattr(obj, "id"):
            obj.id = self.templates[-1].id + 1
        template = self.get(obj.id)
        if template:
            self.templates = [i for i in self.templates if i != template]
        self.templates.append(obj)
        return obj

    def update(self, data, id):
        obj = self.get(id)
        if not obj:
            return None
        updates = {"id": id}
        self.templates = [i for i in self.templates if i != obj]
        for k, v in data.__dict__.items():
            if not getattr(obj, k):
                updates[k] = v
        new = order_templates.OrderTemplate(**updates)
        self.templates.append(new)
        return new


class FakeWorkflowRepository(unit_of_work.WorkflowStatusRepository):
    WORKFLOW = tables.WorkflowStateModel(id="1", status="PENDING")

    def __init__(self):
        self.session = None

    def delete(self, id):
        pass

    def get(self, id):
        return self.WORKFLOW

    def save(self, obj):
        return obj

    def update(self, data, id):
        for k, v in data.items():
            if not getattr(self.WORKFLOW, k):
                setattr(self.WORKFLOW, k, v)
        return self.WORKFLOW


class FakeUnitOfWork(ports.UnitOfWorkProtocol):
    processed_batches = FakeBatchRepository()
    incoming_files = FakeIncomingFileRepository()
    order_templates = FakeTemplateRepository()
    processed_files = FakeProcessedFileRepository()
    workflow_states = FakeWorkflowRepository()

    def __enter__(self, *args, **kwargs):
        pass

    def __exit__(self, *args, **kwargs):
        pass

    def commit(self) -> None:
        pass

    def rollback(self) -> None:
        pass


class FakeFileStorage(ports.FileStorage):
    def delete(self, *args, **kwargs):
        return b""

    def delete_intermediate_records(self, *args, **kwargs):
        pass

    def load(self, *args, **kwargs):
        return b""

    def load_intermediate_records(self, *args, **kwargs):
        pass

    def save(self, *args, **kwargs):
        return "foo"

    def save_intermediate_records(self, *args, **kwargs):
        pass


class FakeFileStorageWithFullParsedFiles(FakeFileStorage):
    def load_intermediate_records(self, *args, **kwargs):
        job = aggregate.FullRecordJob(workflow_id=kwargs["id"])
        job.batches_data = {"foo.mrc": b""}
        job.file_names = ["foo.mrc"]
        job.records = [create_stub_bib("cat")]
        job.report_data = [{"foo": "bar"}]
        job.records[0].action = "attach"
        return job


class FakeFileStorageWithOrderLevelParsedFiles(FakeFileStorage):
    def load_intermediate_records(self, *args, **kwargs):
        job = aggregate.OrderLevelJob(workflow_id=kwargs["id"], vendor="UNKNOWN")
        job.batches_data = {"foo.mrc": b""}
        job.file_names = ["foo.mrc"]
        job.file_records = {"foo.mrc": [create_stub_bib("acq")]}
        job.report_data = [{"foo": "bar"}]
        return job


@pytest.fixture
def fake_matcher():
    return FakeMatcher()


@pytest.fixture
def fake_parser():
    return FakeParser()


@pytest.fixture
def fake_storage():
    return FakeFileStorage()


@pytest.fixture
def fake_updater():
    return FakeUpdater()


@pytest.fixture
def stub_order_level_manager():
    uow = FakeUnitOfWork()
    updater = FakeUpdater()
    matcher = FakeMatcher()
    parser = FakeParser()
    bus = bootstrap_message_bus(
        matcher=matcher,
        parser=parser,
        uow=uow,
        updater=updater,
        storage=FakeFileStorageWithOrderLevelParsedFiles(),
    )
    return WorkflowManager(bus=bus, uow=uow)


@pytest.fixture
def stub_full_level_manager():
    uow = FakeUnitOfWork()
    updater = FakeUpdater()
    matcher = FakeMatcher()
    parser = FakeParser()
    bus = bootstrap_message_bus(
        matcher=matcher,
        parser=parser,
        uow=uow,
        updater=updater,
        storage=FakeFileStorageWithFullParsedFiles(),
    )
    return WorkflowManager(bus=bus, uow=uow)


@pytest.fixture
def fake_uow():
    return FakeUnitOfWork()


@pytest.fixture
def fake_uow_no_data(monkeypatch, fake_uow):
    def mock_get_data(*args, **kwargs):
        return None

    monkeypatch.setattr(FakeBatchRepository, "get", mock_get_data)
    monkeypatch.setattr(FakeProcessedFileRepository, "get", mock_get_data)
    monkeypatch.setattr(FakeWorkflowRepository, "get", mock_get_data)
    return fake_uow


@pytest.fixture
def manager_no_workflows(monkeypatch):
    def mock_get_workflows(*args, **kwargs):
        return None

    monkeypatch.setattr(FakeWorkflowRepository, "update", mock_get_workflows)


@pytest.fixture
def stub_uuid():
    return STUB_ID


@pytest.fixture
def s3_client(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    with mock_aws():
        client = boto3.client("s3")
        client.create_bucket(Bucket="test-bucket")
        yield client
