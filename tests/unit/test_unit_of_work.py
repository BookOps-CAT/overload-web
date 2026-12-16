"""Test db interactions via unit of work within infrastructure layer."""

import logging
import uuid

import pytest
from sqlmodel import SQLModel, create_engine

from overload_web.domain.pvf import aggregate, files, models, order_templates
from overload_web.domain.shared.exceptions import ClosedSQLModelSessionError
from overload_web.infrastructure import unit_of_work

logger = logging.getLogger(__name__)


@pytest.fixture
def mock_engine():
    engine = create_engine("sqlite:///:memory:")
    SQLModel.metadata.create_all(engine)
    yield engine
    engine.dispose()


class TestSqlModelUnitOfWork:
    def test_uow__session(self, mock_engine):
        uow = unit_of_work.SqlModelUnitOfWork(engine=mock_engine)
        assert uow._session is None
        with uow:
            assert uow._session is not None
        assert uow._session is None

    def test_uow_session(self, mock_engine):
        uow = unit_of_work.SqlModelUnitOfWork(engine=mock_engine)
        with uow:
            assert uow.session is not None
            uow._session = None
        with pytest.raises(ClosedSQLModelSessionError) as exc:
            uow.session
        assert (
            str(exc.value)
            == "Cannot access session attribute outside of an active 'with' block."
        )

    def test_uow_exit_with_rollback(self, mock_engine):
        uow = unit_of_work.SqlModelUnitOfWork(engine=mock_engine)
        with pytest.raises(IndexError), uow:
            empty = []
            empty[1]

    def test_incoming_files(self, mock_engine):
        stub_id = uuid.uuid4()
        file = files.IncomingFile(
            id="1",
            workflow_id=stub_id,
            filename="foo.mrc",
            source="ftp",
            reference="bar/foo.mrc",
        )
        uow = unit_of_work.SqlModelUnitOfWork(engine=mock_engine)
        with uow:
            new_file = uow.incoming_files.save(file)
            new_file_data = new_file.model_dump()
            uow.commit()
            uow.incoming_files.delete(new_file.id)
            uow.commit()
            all_files = uow.incoming_files.list_by_id(id=stub_id)
            get_file = uow.incoming_files.get("1")
        assert new_file_data == {
            "id": "1",
            "workflow_id": stub_id,
            "filename": "foo.mrc",
            "source": "ftp",
            "reference": "bar/foo.mrc",
        }
        assert len(all_files) == 0
        assert get_file is None

    def test_order_templates(self, mock_engine, caplog):
        template = order_templates.OrderTemplate(
            id=1, primary_matchpoint="isbn", name="foo", agent="bar"
        )
        update_data = order_templates.OrderTemplateBase(
            primary_matchpoint="oclc_number", name="foo", agent="bar"
        )
        uow = unit_of_work.SqlModelUnitOfWork(engine=mock_engine)
        with uow:
            new_template = uow.order_templates.save(template)
            new_template_data = new_template.model_dump()
            uow.commit()
            saved_template = uow.order_templates.get(new_template.id)
            assert saved_template is not None
            saved_id = saved_template.id
            saved_template_primary = saved_template.primary_matchpoint
            uow.commit()
            updated_template = uow.order_templates.update(data=update_data, id=1)
            assert updated_template is not None
            updated_template_id = updated_template.id
            updated_template_primary = updated_template.primary_matchpoint
            uow.commit()
            invalid_template = uow.order_templates.update(data=update_data, id=2)
            uow.commit()
            all_templates = uow.order_templates.list_templates(limit=20)
        assert new_template_data["primary_matchpoint"] == "isbn"
        assert new_template_data["format"] is None
        assert saved_id == 1
        assert saved_id == updated_template_id
        assert saved_template_primary != updated_template_primary
        assert len(all_templates) == 1
        assert invalid_template is None
        assert "Template '2' does not exist" in caplog.text

    def test_processed_batches(self, mock_engine):
        stub_id = uuid.uuid4()
        batch = aggregate.ProcessedFileBatch(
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
            id=stub_id,
        )
        uow = unit_of_work.SqlModelUnitOfWork(engine=mock_engine)
        with uow:
            new_batch = uow.processed_batches.save(batch)
            new_batch_data = new_batch.model_dump()
            uow.commit()
            saved_batch = uow.processed_batches.get(new_batch.id)
            assert saved_batch is not None
            saved_batch_data = saved_batch.model_dump()
            uow.commit()
            invalid_batch = uow.processed_batches.get(id=uuid.uuid4())
            uow.commit()
        assert sorted(new_batch_data.keys()) == sorted(
            [
                "file_names",
                "total_records",
                "processing_integrity",
                "total_files",
                "id",
                "stats",
                "missing_barcodes",
                "call_number_report",
                "duplicate_report",
                "vendor_report",
                "record_type",
            ]
        )
        assert new_batch_data == saved_batch_data
        assert invalid_batch is None

    def test_processed_files(self, mock_engine):
        uow = unit_of_work.SqlModelUnitOfWork(engine=mock_engine)
        with uow:
            processed_file = uow.processed_files.get("1")
            uow.commit()
        assert processed_file is None

    def test_workflow_states(self, mock_engine, caplog):
        stub_id = uuid.uuid4()
        invalid_id = uuid.uuid4()
        workflow = models.WorkflowState(
            status=models.WorkflowStatus.PENDING,
            id=stub_id,
            library="foo",
            collection="bar",
            record_type="baz",
        )
        update_data = {"status": models.WorkflowStatus.PROCESSING}
        uow = unit_of_work.SqlModelUnitOfWork(engine=mock_engine)
        with uow:
            new_workflow = uow.workflow_states.save(workflow)
            new_workflow_status = new_workflow.status
            uow.commit()
            saved_workflow = uow.workflow_states.get(new_workflow.id)
            assert saved_workflow is not None
            saved_workflow_id = saved_workflow.id
            saved_workflow_status = saved_workflow.status
            uow.commit()
            updated_workflow = uow.workflow_states.update(data=update_data, id=stub_id)
            assert updated_workflow is not None
            updated_workflow_id = updated_workflow.id
            updated_workflow_status = updated_workflow.status
            uow.commit()
            invalid_workflow = uow.workflow_states.update(
                data=update_data, id=invalid_id
            )
            uow.commit()
            uow.workflow_states.delete(stub_id)
            uow.commit()
            workflow = uow.workflow_states.get(stub_id)
        assert new_workflow_status == "PENDING"
        assert saved_workflow_id == stub_id
        assert saved_workflow_id == updated_workflow_id
        assert saved_workflow_status != updated_workflow_status
        assert invalid_workflow is None
        assert f"Workflow '{invalid_id}' does not exist" in caplog.text
        assert workflow is None
