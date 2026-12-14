"""Application service commands for reporting operations."""

import logging
from typing import Any

from overload_web.domain.pvf import ports

logger = logging.getLogger(__name__)


class WriteOutputReport:
    """Write processing statistics to a google sheet."""

    @staticmethod
    def execute(
        report_data: tuple[list[dict[str, Any]], list[dict[str, Any]] | None],
        writer: ports.ReportWriter,
    ) -> None:
        """Execute `WriteOutputReport` command.

        Args:
            report_data:
                Processing statistics for a workflow a tuple of dictionaries.
            writer:
                a `ports.ReportWriter` object used by the command.

        Returns:
            The report data as a dictionary.

        """
        reports = [i for i in report_data if i is not None]
        for report in reports:
            prepped_data = writer.prep_report(data=report)
            writer.write_report(prepped_data)
