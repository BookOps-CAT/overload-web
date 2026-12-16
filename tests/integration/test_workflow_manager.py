"""Test domain commands and events via WorkflowManager saga."""

import uuid

import pytest

from overload_web.domain.pvf import commands, events, models


@pytest.fixture
def stub_uuid():
    return uuid.uuid4()


class TestWorkflowManager:
    def test_initialize_workflow(self, stub_full_level_manager, caplog):
        bus = stub_full_level_manager.bus
        workflow = models.WorkflowStateBase(status=models.WorkflowStatus.PENDING)
        bus.send(
            commands.InitializeWorkflow(workflow_id=workflow.id, status=workflow.status)
        )
        assert (
            f"Workflow {workflow.id} created. Status is PENDING." == caplog.messages[-1]
        )

    def test_start_order_level_workflow(
        self, stub_order_level_manager, stub_uuid, caplog
    ):
        bus = stub_order_level_manager.bus
        bus.send(
            commands.StartOrderLevelRecordsWorkflow(
                collection="foo",
                library="bar",
                matchpoints={},
                record_type="baz",
                template_data={},
                vendor="UNKNOWN",
                workflow_id=stub_uuid,
            )
        )
        assert len(caplog.records) == 12
        assert f"Workflow {stub_uuid} transitioned to COMPLETED" == caplog.messages[-1]

    def test_start_full_level_workflow(
        self, stub_full_level_manager, stub_uuid, caplog
    ):
        caplog.set_level("INFO")
        bus = stub_full_level_manager.bus
        bus.send(
            commands.StartFullLevelRecordsWorkflow(
                collection="foo",
                library="bar",
                record_type="baz",
                workflow_id=stub_uuid,
            )
        )
        assert len(caplog.records) == 12
        assert f"Workflow {stub_uuid} transitioned to COMPLETED" == caplog.messages[-1]


class TestWorkflowManagerHandlers:
    def test_handle_workflow_initialized(self, stub_order_level_manager, caplog):
        workflow = models.WorkflowStateBase(status=models.WorkflowStatus.PENDING)
        stub_order_level_manager.handle_workflow_initialized(
            event=events.WorkflowInitialized(
                workflow_id=workflow.id, status=workflow.status
            )
        )
        assert f"Workflow {workflow.id} created. Status is PENDING." in caplog.text

    def test_handle_workflow_started_order_level(
        self, stub_order_level_manager, stub_uuid, caplog
    ):
        stub_order_level_manager.handle_workflow_started_order_level(
            event=events.WorkflowStartedOrderLevel(
                workflow_id=stub_uuid,
                vendor="Foo",
                template_data={"format": "a", "vendor": "UNKNOWN"},
                matchpoints={"primary_matchpoint": "isbn"},
                library="foo",
                collection="bar",
                record_type="baz",
            )
        )
        assert f"Workflow {stub_uuid} transitioned to PROCESSING" in caplog.text
        assert f"Workflow {stub_uuid} transitioned to MATCHING" in caplog.text
        assert f"Workflow {stub_uuid} transitioned to UPDATING" in caplog.text
        assert f"Workflow {stub_uuid} transitioned to COMPLETED" in caplog.text

    def test_handle_workflow_started_order_level_error(
        self, stub_order_level_manager, stub_uuid, caplog, mocker
    ):
        error = mocker.Mock(side_effect=IndexError())
        mocker.patch.object(
            stub_order_level_manager.uow.processed_batches, "save", error
        )
        stub_order_level_manager.handle_workflow_started_order_level(
            event=events.WorkflowStartedOrderLevel(
                workflow_id=stub_uuid,
                vendor="Foo",
                template_data={"format": "a", "vendor": "UNKNOWN"},
                matchpoints={"primary_matchpoint": "isbn"},
                library="foo",
                collection="bar",
                record_type="baz",
            )
        )
        assert len(caplog.messages) == 11
        assert caplog.messages[0] == f"Workflow {stub_uuid} transitioned to PROCESSING"
        assert caplog.messages[1] == "Handling command: ParseOrderLevelFiles"
        assert caplog.messages[2] == "Publishing event: WorkflowParsedOrderLevel"
        assert caplog.messages[3] == f"Workflow {stub_uuid} transitioned to MATCHING"
        assert caplog.messages[4] == "Handling command: MatchOrderLevelRecords"
        assert caplog.messages[5] == "Publishing event: WorkflowMatchedOrderLevel"
        assert caplog.messages[6] == f"Workflow {stub_uuid} transitioned to UPDATING"
        assert caplog.messages[7] == "Handling command: OutputOrderLevelRecords"
        assert (
            caplog.messages[8]
            == f"Workflow {stub_uuid} failed during OutputOrderLevelRecords: IndexError"
        )
        assert caplog.messages[9] == "Publishing event: WorkflowFailed"
        assert caplog.messages[10] == f"Workflow {stub_uuid} transitioned to FAILED"

    def test_handle_workflow_started_full_level(
        self, stub_full_level_manager, stub_uuid, caplog
    ):
        stub_full_level_manager.handle_workflow_started_full_level(
            event=events.WorkflowStartedFullLevel(
                workflow_id=stub_uuid,
                library="foo",
                collection="bar",
                record_type="baz",
            )
        )
        assert f"Workflow {stub_uuid} transitioned to PROCESSING" in caplog.text
        assert f"Workflow {stub_uuid} transitioned to MATCHING" in caplog.text
        assert f"Workflow {stub_uuid} transitioned to UPDATING" in caplog.text
        assert f"Workflow {stub_uuid} transitioned to COMPLETED" in caplog.text

    def test_handle_workflow_started_full_level_error(
        self, stub_full_level_manager, stub_uuid, mocker, caplog
    ):
        error = mocker.Mock(side_effect=IndexError())
        mocker.patch.object(
            stub_full_level_manager.uow.processed_batches, "save", error
        )
        stub_full_level_manager.handle_workflow_started_full_level(
            event=events.WorkflowStartedFullLevel(
                workflow_id=stub_uuid,
                library="foo",
                collection="bar",
                record_type="baz",
            )
        )
        assert len(caplog.messages) == 11
        assert caplog.messages[0] == f"Workflow {stub_uuid} transitioned to PROCESSING"
        assert caplog.messages[1] == "Handling command: ParseFullLevelFiles"
        assert caplog.messages[2] == "Publishing event: WorkflowParsedFullLevel"
        assert caplog.messages[3] == f"Workflow {stub_uuid} transitioned to MATCHING"
        assert caplog.messages[4] == "Handling command: MatchFullLevelRecords"
        assert caplog.messages[5] == "Publishing event: WorkflowMatchedFullLevel"
        assert caplog.messages[6] == f"Workflow {stub_uuid} transitioned to UPDATING"
        assert caplog.messages[7] == "Handling command: OutputFullLevelRecords"
        assert (
            caplog.messages[8]
            == f"Workflow {stub_uuid} failed during OutputFullLevelRecords: IndexError"
        )
        assert caplog.messages[9] == "Publishing event: WorkflowFailed"
        assert caplog.messages[10] == f"Workflow {stub_uuid} transitioned to FAILED"


class TestWorkflowManagerErrors:
    def test_handle_workflow_started_order_level_error(
        self, stub_order_level_manager, manager_no_workflows, stub_uuid, caplog
    ):
        bus = stub_order_level_manager.bus
        bus.send(
            commands.StartOrderLevelRecordsWorkflow(
                workflow_id=stub_uuid,
                vendor="Foo",
                template_data={"format": "a", "vendor": "UNKNOWN"},
                matchpoints={"primary_matchpoint": "isbn"},
                library="foo",
                collection="bar",
                record_type="baz",
            )
        )
        assert f"Cannot update state: Workflow {stub_uuid} not found." in caplog.text

    def test_handle_files_parsed_order_level_error(
        self, stub_order_level_manager, manager_no_workflows, stub_uuid, caplog
    ):
        bus = stub_order_level_manager.bus
        bus.send(
            commands.ParseOrderLevelFiles(
                workflow_id=stub_uuid,
                vendor="Foo",
                library="foo",
                collection="bar",
                record_type="baz",
            )
        )
        assert f"Cannot update state: Workflow {stub_uuid} not found." in caplog.text

    def test_handle_records_matched_order_level_error(
        self, stub_order_level_manager, manager_no_workflows, stub_uuid, caplog
    ):
        bus = stub_order_level_manager.bus
        bus.send(
            commands.MatchOrderLevelRecords(
                workflow_id=stub_uuid,
                matchpoints={"primary_matchpoint": "isbn"},
                library="foo",
            )
        )

        assert f"Cannot update state: Workflow {stub_uuid} not found." in caplog.text

    def test_handle_workflow_ended_order_level_error(
        self, stub_order_level_manager, manager_no_workflows, stub_uuid, caplog
    ):
        bus = stub_order_level_manager.bus
        bus.send(
            commands.OutputOrderLevelRecords(
                workflow_id=stub_uuid,
                template_data={"format": "a", "vendor": "UNKNOWN"},
                library="foo",
                collection="bar",
                record_type="baz",
            )
        )
        assert f"Cannot update state: Workflow {stub_uuid} not found." in caplog.text

    def test_handle_workflow_started_full_level_error(
        self, stub_full_level_manager, manager_no_workflows, stub_uuid, caplog
    ):
        bus = stub_full_level_manager.bus
        bus.send(
            commands.StartFullLevelRecordsWorkflow(
                workflow_id=stub_uuid,
                library="foo",
                collection="bar",
                record_type="baz",
            )
        )
        assert f"Cannot update state: Workflow {stub_uuid} not found." in caplog.text

    def test_handle_files_parsed_full_level_error(
        self, stub_full_level_manager, manager_no_workflows, stub_uuid, caplog
    ):
        bus = stub_full_level_manager.bus
        bus.send(
            commands.ParseFullLevelFiles(
                workflow_id=stub_uuid,
                library="foo",
                collection="bar",
                record_type="baz",
            )
        )
        assert f"Cannot update state: Workflow {stub_uuid} not found." in caplog.text

    def test_handle_records_matched_full_level_error(
        self, stub_full_level_manager, manager_no_workflows, stub_uuid, caplog
    ):
        bus = stub_full_level_manager.bus
        bus.send(commands.MatchFullLevelRecords(workflow_id=stub_uuid, library="foo"))
        assert f"Cannot update state: Workflow {stub_uuid} not found." in caplog.text

    def test_handle_workflow_ended_full_level_error(
        self, stub_full_level_manager, manager_no_workflows, stub_uuid, caplog
    ):
        bus = stub_full_level_manager.bus
        bus.send(
            commands.OutputFullLevelRecords(
                workflow_id=stub_uuid,
                library="foo",
                collection="bar",
                record_type="baz",
            )
        )
        assert f"Cannot update state: Workflow {stub_uuid} not found." in caplog.text
