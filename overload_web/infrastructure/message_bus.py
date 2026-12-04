"""A message bus used to register and handle events and commands."""

from __future__ import annotations

import logging
from collections.abc import Callable

from overload_web.domain.pvf import commands, events, ports
from overload_web.domain.shared.exceptions import UnregisteredCommandError

logger = logging.getLogger(__name__)


class MessageBus(ports.MessageBusPort):
    """Routes commands to specific handlers and broadcasts events to listeners."""

    def __init__(self) -> None:
        """Initialize a `MessageBus` instance."""
        self.command_handlers: dict[type[commands.Command], Callable] = {}
        self.event_handlers: dict[type[events.Event], list[Callable]] = {}

    def register_command(
        self, command_type: type[commands.Command], handler: Callable
    ) -> None:
        """Register a single handler for a specific command."""
        if command_type in self.command_handlers:
            logger.warning("Overwriting handler for %s", command_type.__name__)
        self.command_handlers[command_type] = handler

    def register_event(self, event_type: type[events.Event], handler: Callable) -> None:
        """Register a listener for a specific event."""
        if event_type not in self.event_handlers:
            self.event_handlers[event_type] = []
        self.event_handlers[event_type].append(handler)

    def send(self, command: commands.Command) -> None:
        """Route a command to its exact handler."""
        cmd_type = type(command)
        logger.info("Handling command: %s", cmd_type.__name__)
        handler = self.command_handlers.get(cmd_type)
        if not handler:
            raise UnregisteredCommandError(
                f"No handler registered for command {cmd_type.__name__}."
            )
        handler(command)

    def publish(self, event: events.Event) -> None:
        """Broadcast an event to all registered listeners."""
        logger.info("Publishing event: %s", type(event).__name__)
        handlers = self.event_handlers.get(type(event), [])
        for handler in handlers:
            try:
                handler(event)
            except Exception as e:
                logger.error("Error handling event %s: %s", type(event).__name__, e)
