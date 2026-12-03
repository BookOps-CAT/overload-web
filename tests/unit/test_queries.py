"""Test read queries used in application services."""

import pytest

from overload_web.application.pvf import queries
from overload_web.domain.shared.exceptions import RecordNotFoundError


class TestQueries:
    def test_get_batch_data(self, fake_uow):
        out = queries.get_batch_data(workflow_id="1", uow=fake_uow)
        assert sorted(out.model_dump().keys()) == sorted(
            [
                "id",
                "stats",
                "total_records",
                "file_names",
                "total_files",
                "vendor_report",
                "duplicate_report",
                "missing_barcodes",
                "processing_integrity",
                "call_number_report",
                "record_type",
            ]
        )

    def test_get_batch_data_no_batch(self, fake_uow_no_data):
        with pytest.raises(RecordNotFoundError) as exc:
            queries.get_batch_data(workflow_id="1", uow=fake_uow_no_data)
        assert str(exc.value) == "ProcessedFileBatch 1 not found."

    def test_get_detailed_report_data(self, fake_uow):
        out = queries.get_detailed_report_data(workflow_id="1", uow=fake_uow)
        assert sorted(out[0].keys()) == sorted(
            [
                "vendor",
                "resource_id",
                "action",
                "target_bib_id",
                "updated_by_vendor",
                "target_title",
                "call_number_match",
                "call_number",
                "target_call_no",
                "duplicate_records",
                "mixed",
                "other",
            ]
        )

    def test_get_detailed_report_data_no_data(self, fake_uow_no_data):
        with pytest.raises(RecordNotFoundError) as exc:
            queries.get_detailed_report_data(workflow_id="1", uow=fake_uow_no_data)
        assert str(exc.value) == "ProcessedFileBatch 1 not found."

    def test_get_order_template(self, fake_uow):
        template = queries.get_order_template(template_id=1, uow=fake_uow)
        assert template is not None
        assert template.id == 1

    def test_get_processing_report(self, fake_uow):
        out = queries.get_processing_report(workflow_id="1", uow=fake_uow)
        assert out == {
            "total_records": 1,
            "file_names": ["foo.mrc"],
            "total_files": 1,
            "vendor_report": [],
            "duplicate_report": [],
            "call_number_report": [],
            "missing_barcodes": [],
            "processing_integrity": True,
        }

    def test_get_processing_report_no_data(self, fake_uow_no_data):
        with pytest.raises(RecordNotFoundError) as exc:
            queries.get_processing_report(workflow_id="1", uow=fake_uow_no_data)
        assert str(exc.value) == "ProcessedFileBatch 1 not found."

    def test_get_processed_file(self, fake_uow):
        out = queries.get_processed_file(file_id="1", uow=fake_uow)
        assert out.filename == "foo.mrc"

    def test_get_processed_file_no_data(self, fake_uow_no_data):
        with pytest.raises(RecordNotFoundError) as exc:
            queries.get_processed_file(file_id="1", uow=fake_uow_no_data)
        assert str(exc.value) == "ProcessedFile 1 not found."

    def test_get_workflow_state(self, fake_uow):
        out = queries.get_workflow_state(workflow_id="1", uow=fake_uow)
        assert out.status is not None

    def test_get_workflow_state_no_data(self, fake_uow_no_data):
        with pytest.raises(RecordNotFoundError) as exc:
            queries.get_workflow_state(workflow_id="1", uow=fake_uow_no_data)
        assert str(exc.value) == "WorkflowState 1 not found."

    def test_list_order_templates(self, fake_uow):
        templates = queries.list_order_templates(uow=fake_uow, offset=0, limit=20)
        assert len(templates) > 0

    def test_list_workflow_files(self, fake_uow):
        files = queries.list_workflow_files(uow=fake_uow, workflow_id="12345")
        assert len(files) > 0
        assert files[0]["workflow_id"] == "12345"
