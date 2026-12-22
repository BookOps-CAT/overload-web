"""Adapter module defining classes used to fetch bib records from Sierra.

Includes wrappers for session object in `bookops_bpl_solr` and `bookops_nypl_platform`
libraries and a class that uses these sessions to fetch bib records from Sierra.

Protocols:

`SierraSessionProtocol`
    Abstracts methods required for a Sierra-compatible session and defines interface
    for concrete implementations (e.g., `BPLSolrSession`, `NYPLPlatformSession`).

Classes:

`BPLSolrSession`
    concrete implementation of `SierraSessionProtocol` for `bookops_bpl_solr`
`FetcherFactory`
    factory class to create `SierraBibFetcher` objects based on library system
    (i.e. `bpl` or `nypl`).
`NYPLPlatformSession`
    concrete implementation of `SierraSessionProtocol` for `bookops_nypl_platform`
`SierraBibFetcher`
    fetches bib records from Sierra and converts them into `BaseSierraResponse` objects
    to be used in determining best match for a `DomainBib` object.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Protocol, runtime_checkable

import requests
from bookops_bpl_solr import BookopsSolrError, SolrSession
from bookops_nypl_platform import BookopsPlatformError, PlatformSession, PlatformToken

from overload_web.domain.pvf import ports
from overload_web.domain.shared.exceptions import SierraClientError

from .. import __title__, __version__

logger = logging.getLogger(__name__)

AGENT = f"{__title__}/{__version__}"


class FetcherFactory:
    """Create a `SierraBibFetcher` object."""

    @staticmethod
    def make(library: str) -> SierraBibFetcher:
        """Create a SierraBibFetcher with an appropriate SierraSession object."""
        client: SierraSessionProtocol
        if library not in ["bpl", "nypl"]:
            raise SierraClientError(
                f"Invalid library: {library}. Must be 'bpl' or 'nypl'"
            )
        elif library == "bpl":
            client = BPLSolrSession()
        else:
            try:
                client = NYPLPlatformSession()
            except BookopsPlatformError as exc:
                raise SierraClientError(f"Trouble connecting: {exc}") from exc
        return SierraBibFetcher(client)


class SierraBibFetcher(ports.BibFetcher):
    """Fetch bibliographic records from Sierra and parse them into dictionaries.

    This class is a concrete implementation of the `BibFetcher` protocol.
    """

    def __init__(self, session: SierraSessionProtocol) -> None:
        """Initialize a `SierraBibFetcher` with a Sierra-compatible session.

        Args:
            session: a `SierraSessionProtocol` instance to be used to query Sierra.

        """
        self.session = session

    def get_bibs_by_id(self, value: str | int | None, key: str) -> list[dict[str, Any]]:
        """Retrieve bib records by a specific matchpoint (e.g., isbn, control_number).

        Args:
            value:
                identifier to search by.
            key:
                name of identifier ('isbn', 'bib_id', 'control_number', 'issn' or 'upc')

        Returns:
            a list of dictionaries representing parsed responses from Sierra.

        """
        match_methods = {
            "bib_id": self.session._get_bibs_by_bib_id,
            "control_number": self.session._get_bibs_by_control_number,
            "isbn": self.session._get_bibs_by_isbn,
            "issn": self.session._get_bibs_by_issn,
            "upc": self.session._get_bibs_by_upc,
        }

        if key not in match_methods:
            logger.error("Unsupported query matchpoint: '%s'", key)
            raise SierraClientError(
                f"Invalid matchpoint: '{key}'. Available matchpoints are: "
                f"{sorted(match_methods.keys())}"
            )
        bibs = []
        if value is None:
            logger.debug("Skipping Sierra query on %s with missing value.", key)
            return bibs
        try:
            logger.debug(
                "Querying Sierra with %s on %s with value: %s.",
                self.session.__class__.__name__,
                key,
                value,
            )
            response = match_methods[key](value)
        except (BookopsPlatformError, BookopsSolrError) as exc:
            raise SierraClientError(
                f"{exc.__class__.__name__} while running Sierra queries."
            ) from exc
        bibs.extend(self.session._parse_response(response))
        return bibs


@runtime_checkable
class SierraSessionProtocol(Protocol):  # pragma: no branch
    """Protocol for Sierra-compatible sessions.

    Ensures expected search and response methods are implemented by
    all concrete sessions.
    """

    def _get_credentials(self) -> str | PlatformToken: ...
    def _get_bibs_by_bib_id(self, value: str | int) -> requests.Response: ...
    def _get_bibs_by_isbn(self, value: str | int) -> requests.Response: ...
    def _get_bibs_by_issn(self, value: str | int) -> requests.Response: ...
    def _get_bibs_by_control_number(self, value: str | int) -> requests.Response: ...
    def _get_bibs_by_upc(self, value: str | int) -> requests.Response: ...
    def _parse_response(self, response: requests.Response) -> list[dict[str, Any]]: ...


class BPLSolrSession(SolrSession):
    """Adapter for querying BPL's bibliographic data via `bookops_bpl_solr`.

    Provides methods for searching by various identifiers and parsing solr responses.
    Inherits from `bookops_bpl_solr.SolrSession`.
    """

    def __init__(self) -> None:
        """Initialize a `BPLSolrSession` instance."""
        super().__init__(
            authorization=self._get_credentials(),
            endpoint=os.environ["BPL_SOLR_TARGET"],
            agent=AGENT,
        )

    def _get_credentials(self) -> str:
        return os.environ["BPL_SOLR_CLIENT_KEY"]

    def _parse_response(self, response: requests.Response) -> list[dict[str, Any]]:
        """Parse solr response into list of `BPLSolrResponse` objects."""
        logger.info("Sierra Session response code: %s.", response.status_code)
        json_response = response.json()
        return json_response["response"]["docs"]

    def _prep_sierra_number(self, bid: str | int) -> str:
        """Format Sierra ID numbers.

        Overrides method in parent class that raises errors when the number
        doesn't look like a Sierra ID.

        Args:
            bid: Sierra bib, item, or order number as string or int

        Returns:
            Sierra id number as a string.

        """
        id = str(bid).strip(".")
        if id.casefold()[0] in ["b", "i", "o"]:
            id = id[1:]
        if len(id) == 9:
            id = id[:8]
        return id

    def _get_bibs_by_bib_id(self, value: str | int) -> requests.Response:
        """Search BPL Solr by bib ID."""
        return self.search_bibNo(str(value), default_response_fields=False)

    def _get_bibs_by_isbn(self, value: str | int) -> requests.Response:
        """Search BPL Solr by isbn."""
        return self.search_isbns([str(value)], default_response_fields=False)

    def _get_bibs_by_issn(self, value: str | int) -> requests.Response:
        """Search BPL Solr by issn. *Currently not implemented*."""
        raise NotImplementedError("Search by ISSN not implemented in BPL Solr")

    def _get_bibs_by_control_number(self, value: str | int) -> requests.Response:
        """Search BPL Solr by control_number."""
        return self.search_controlNo(str(value), default_response_fields=False)

    def _get_bibs_by_upc(self, value: str | int) -> requests.Response:
        """Search BPL Solr by upc number."""
        return self.search_upcs([str(value)], default_response_fields=False)


class NYPLPlatformSession(PlatformSession):
    """Adapter for querying NYPL's bibliographic data via `bookops_nypl_platform`.

    Implements credential handling, identifier-based searches, and response parsing.
    Inherits from `bookops_nypl_platform.PlatformSession`.
    """

    def __init__(self) -> None:
        """Initialize a `NYPLPlatformSession` instance."""
        super().__init__(
            authorization=self._get_credentials(),
            target=os.environ["NYPL_PLATFORM_TARGET"],
            agent=AGENT,
        )

    def _get_credentials(self) -> PlatformToken:
        return PlatformToken(
            os.environ["NYPL_PLATFORM_CLIENT_KEY"],
            os.environ["NYPL_PLATFORM_SECRET"],
            os.environ["NYPL_PLATFORM_OAUTH"],
        )

    def _parse_response(self, response: requests.Response) -> list[dict[str, Any]]:
        """Parse platform response into list of `NYPLPlatformResponse` objects."""
        logger.info("Sierra Session response code: %s.", response.status_code)
        json_response = response.json()
        return json_response.get("data", [])

    def _prep_sierra_number(self, sid: str | int) -> str:
        """Format Sierra ID numbers.

        Overrides method in parent class that unnecessarily raises
        errors when the number doesn't look like a Sierra ID.

        Args:
            sid: Sierra bib, item, or order number as string or int

        Returns:
            Sierra id number as a string.

        """
        id = str(sid).strip(".")
        if id.casefold()[0] in ["b", "i", "o"]:
            id = id[1:]
        if len(id) == 9:
            id = id[:8]
        return id

    def _get_bibs_by_bib_id(self, value: str | int) -> requests.Response:
        """Search NYPL Platform by bib ID."""
        return self.search_bibNos(str(value))

    def _get_bibs_by_isbn(self, value: str | int) -> requests.Response:
        """Search NYPL Platform by isbn."""
        return self.search_standardNos(str(value))

    def _get_bibs_by_issn(self, value: str | int) -> requests.Response:
        """Search NYPL Platform by issn. *Currently not implemented*."""
        raise NotImplementedError("Search by ISSN not implemented in NYPL Platform")

    def _get_bibs_by_control_number(self, value: str | int) -> requests.Response:
        """Search NYPL Platform by control_number."""
        return self.search_controlNos(str(value))

    def _get_bibs_by_upc(self, value: str | int) -> requests.Response:
        """Search NYPL Platform by upc number."""
        return self.search_standardNos(str(value))
