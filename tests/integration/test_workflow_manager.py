"""Test domain commands and events via WorkflowManager saga."""

import pytest

from overload_web.domain.pvf import commands, events
from overload_web.domain.shared.exceptions import WorkflowFailedError


class TestWorkflowManager:
    def test_initialize_workflow(self, stub_full_level_manager, caplog):
        bus = stub_full_level_manager.bus
        bus.send(commands.InitializeWorkflow(workflow_id="12345"))
        assert "Workflow 12345 created. Status is PENDING." == caplog.messages[-1]

    def test_start_order_level_workflow(self, stub_order_level_manager, caplog):
        bus = stub_order_level_manager.bus
        bus.send(
            commands.StartOrderLevelRecordsWorkflow(
                collection="foo",
                library="bar",
                matchpoints={},
                record_type="baz",
                template_data={},
                vendor="UNKNOWN",
                workflow_id="12345",
            )
        )
        assert len(caplog.records) == 12
        assert "Workflow 12345 transitioned to COMPLETED" == caplog.messages[-1]

    def test_start_full_level_workflow(self, stub_full_level_manager, caplog):
        caplog.set_level("INFO")
        bus = stub_full_level_manager.bus
        bus.send(
            commands.StartFullLevelRecordsWorkflow(
                collection="foo", library="bar", record_type="baz", workflow_id="12345"
            )
        )
        assert len(caplog.records) == 12
        assert "Workflow 12345 transitioned to COMPLETED" == caplog.messages[-1]


class TestWorkflowManagerHandlers:
    def test_handle_workflow_initialized(self, stub_order_level_manager, caplog):
        stub_order_level_manager.handle_workflow_initialized(
            event=events.WorkflowInitialized(workflow_id="1")
        )
        assert "Workflow 1 created. Status is PENDING." in caplog.text

    def test_handle_workflow_started_order_level(
        self, stub_order_level_manager, caplog
    ):
        stub_order_level_manager.handle_workflow_started_order_level(
            event=events.OrderLevelWorkflowStarted(
                workflow_id="1",
                vendor="Foo",
                template_data={"format": "a", "vendor": "UNKNOWN"},
                matchpoints={"primary_matchpoint": "isbn"},
                library="foo",
                collection="bar",
                record_type="baz",
            )
        )
        assert "Workflow 1 transitioned to PROCESSING" in caplog.text
        assert "Workflow 1 transitioned to MATCHING" in caplog.text
        assert "Workflow 1 transitioned to UPDATING" in caplog.text
        assert "Workflow 1 transitioned to COMPLETED" in caplog.text

    def test_handle_workflow_started_order_level_error(
        self, stub_order_level_manager, caplog, mocker
    ):
        error = mocker.Mock(side_effect=IndexError())
        mocker.patch.object(
            stub_order_level_manager.uow.processed_batches, "save", error
        )
        with pytest.raises(WorkflowFailedError):
            stub_order_level_manager.handle_workflow_started_order_level(
                event=events.OrderLevelWorkflowStarted(
                    workflow_id="1",
                    vendor="Foo",
                    template_data={"format": "a", "vendor": "UNKNOWN"},
                    matchpoints={"primary_matchpoint": "isbn"},
                    library="foo",
                    collection="bar",
                    record_type="baz",
                )
            )
        assert len(caplog.messages) == 11
        assert caplog.messages[0] == "Workflow 1 transitioned to PROCESSING"
        assert caplog.messages[1] == "Handling command: ParseOrderLevelFiles"
        assert caplog.messages[2] == "Publishing event: OrderLevelFilesParsed"
        assert caplog.messages[3] == "Workflow 1 transitioned to MATCHING"
        assert caplog.messages[4] == "Handling command: MatchOrderLevelRecords"
        assert caplog.messages[5] == "Publishing event: OrderLevelRecordsMatched"
        assert caplog.messages[6] == "Workflow 1 transitioned to UPDATING"
        assert caplog.messages[7] == "Handling command: OutputOrderLevelRecords"
        assert caplog.messages[8] == "Workflow 1 failed during OutputOrderLevelRecords"
        assert caplog.messages[9] == "Publishing event: WorkflowFailed"
        assert caplog.messages[10] == "Workflow 1 transitioned to FAILED"

    def test_handle_workflow_started_full_level(self, stub_full_level_manager, caplog):
        stub_full_level_manager.handle_workflow_started_full_level(
            event=events.FullLevelWorkflowStarted(
                workflow_id="1", library="foo", collection="bar", record_type="baz"
            )
        )
        assert "Workflow 1 transitioned to PROCESSING" in caplog.text
        assert "Workflow 1 transitioned to MATCHING" in caplog.text
        assert "Workflow 1 transitioned to UPDATING" in caplog.text
        assert "Workflow 1 transitioned to COMPLETED" in caplog.text

    def test_handle_workflow_started_full_level_error(
        self, stub_full_level_manager, mocker, caplog
    ):
        error = mocker.Mock(side_effect=IndexError())
        mocker.patch.object(
            stub_full_level_manager.uow.processed_batches, "save", error
        )
        with pytest.raises(WorkflowFailedError):
            stub_full_level_manager.handle_workflow_started_full_level(
                event=events.FullLevelWorkflowStarted(
                    workflow_id="1", library="foo", collection="bar", record_type="baz"
                )
            )
        assert "Workflow 1 transitioned to PROCESSING" in caplog.text
        assert "Workflow 1 transitioned to MATCHING" in caplog.text
        assert "Workflow 1 transitioned to UPDATING" in caplog.text
        assert "Workflow 1 transitioned to FAILED" in caplog.text
        assert len(caplog.messages) == 11
        assert caplog.messages[0] == "Workflow 1 transitioned to PROCESSING"
        assert caplog.messages[1] == "Handling command: ParseFullLevelFiles"
        assert caplog.messages[2] == "Publishing event: FullLevelFilesParsed"
        assert caplog.messages[3] == "Workflow 1 transitioned to MATCHING"
        assert caplog.messages[4] == "Handling command: MatchFullLevelRecords"
        assert caplog.messages[5] == "Publishing event: FullLevelRecordsMatched"
        assert caplog.messages[6] == "Workflow 1 transitioned to UPDATING"
        assert caplog.messages[7] == "Handling command: OutputFullLevelRecords"
        assert caplog.messages[8] == "Workflow 1 failed during OutputFullLevelRecords"
        assert caplog.messages[9] == "Publishing event: WorkflowFailed"
        assert caplog.messages[10] == "Workflow 1 transitioned to FAILED"


class TestWorkflowManagerErrors:
    def test_handle_workflow_started_order_level_error(
        self, stub_order_level_manager, manager_no_workflows, caplog
    ):
        bus = stub_order_level_manager.bus
        bus.send(
            commands.StartOrderLevelRecordsWorkflow(
                workflow_id="1",
                vendor="Foo",
                template_data={"format": "a", "vendor": "UNKNOWN"},
                matchpoints={"primary_matchpoint": "isbn"},
                library="foo",
                collection="bar",
                record_type="baz",
            )
        )
        assert "Cannot update state: Workflow 1 not found." in caplog.text

    def test_handle_files_parsed_order_level_error(
        self, stub_order_level_manager, manager_no_workflows, caplog
    ):
        bus = stub_order_level_manager.bus
        bus.send(
            commands.ParseOrderLevelFiles(
                workflow_id="1",
                vendor="Foo",
                library="foo",
                collection="bar",
                record_type="baz",
            )
        )
        assert "Cannot update state: Workflow 1 not found." in caplog.text

    def test_handle_records_matched_order_level_error(
        self, stub_order_level_manager, manager_no_workflows, caplog
    ):
        bus = stub_order_level_manager.bus
        bus.send(
            commands.MatchOrderLevelRecords(
                workflow_id="1",
                matchpoints={"primary_matchpoint": "isbn"},
                library="foo",
            )
        )

        assert "Cannot update state: Workflow 1 not found." in caplog.text

    def test_handle_workflow_ended_order_level_error(
        self, stub_order_level_manager, manager_no_workflows, caplog
    ):
        bus = stub_order_level_manager.bus
        bus.send(
            commands.OutputOrderLevelRecords(
                workflow_id="1",
                template_data={"format": "a", "vendor": "UNKNOWN"},
                library="foo",
                collection="bar",
                record_type="baz",
            )
        )
        assert "Cannot update state: Workflow 1 not found." in caplog.text

    def test_handle_workflow_started_full_level_error(
        self, stub_full_level_manager, manager_no_workflows, caplog
    ):
        bus = stub_full_level_manager.bus
        bus.send(
            commands.StartFullLevelRecordsWorkflow(
                workflow_id="1", library="foo", collection="bar", record_type="baz"
            )
        )
        assert "Cannot update state: Workflow 1 not found." in caplog.text

    def test_handle_files_parsed_full_level_error(
        self, stub_full_level_manager, manager_no_workflows, caplog
    ):
        bus = stub_full_level_manager.bus
        bus.send(
            commands.ParseFullLevelFiles(
                workflow_id="1", library="foo", collection="bar", record_type="baz"
            )
        )
        assert "Cannot update state: Workflow 1 not found." in caplog.text

    def test_handle_records_matched_full_level_error(
        self, stub_full_level_manager, manager_no_workflows, caplog
    ):
        bus = stub_full_level_manager.bus
        bus.send(commands.MatchFullLevelRecords(workflow_id="1", library="foo"))
        assert "Cannot update state: Workflow 1 not found." in caplog.text

    def test_handle_workflow_ended_full_level_error(
        self, stub_full_level_manager, manager_no_workflows, caplog
    ):
        bus = stub_full_level_manager.bus
        bus.send(
            commands.OutputFullLevelRecords(
                workflow_id="1", library="foo", collection="bar", record_type="baz"
            )
        )
        assert "Cannot update state: Workflow 1 not found." in caplog.text
