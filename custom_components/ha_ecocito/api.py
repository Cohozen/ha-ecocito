"""Async client for an Ecocito user portal (https://<subdomain>.ecocito.com).

The portal has no public API: the client logs in with the account form and
reads the JSON endpoints and pages used by the portal. It does not depend on
Home Assistant so it can move to its own package later.
"""

from __future__ import annotations

from datetime import datetime
import html
import json
import re
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp
from yarl import URL

from .exceptions import EcocitoAuthError, EcocitoConnectionError, EcocitoError

LOGIN_PATH = "/Usager/Profil/Connexion"
MATERIALS_PAGE_PATH = "/Usager/Collecte"
ALL_MATERIALS = -1
# Monthly statistics shown on the portal pages, with the extra query
# parameters each page sends.
STATISTICS_ENDPOINTS: dict[str, tuple[str, dict[str, str]]] = {
    "collections": ("/Usager/Json/ObtenirStatistiqueLeveesMensuel", {}),
    "drop_off_points": ("/Usager/Json/ObtenirStatistiqueApportPAVMensuel", {}),
    "recycling_centres": (
        "/Usager/Json/ObtenirStatistiqueApportsMensuel",
        {"afficherNbPassage": "1"},
    ),
}
# Event lists of the portal pages, by kind of statistics.
EVENT_GRIDS = {
    "collections": "/Usager/Collecte/GetCollecte",
    "drop_off_points": "/Usager/Collecte/GetApportPAV",
    "recycling_centres": "/Usager/Apport/GetApport",
}
EVENT_DATE_FIELD = "DATE_DONNEE"
MONTHS = (
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
)
# Local time of the dates in the portal answers.
PORTAL_TIMEZONE = ZoneInfo("Europe/Paris")
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)
_SUBDOMAIN = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")
_MATERIAL_SELECT = re.compile(
    r'<select[^>]*\bid="Filtres_IdMatiere"[^>]*>(.*?)</select>', re.DOTALL
)
_OPTION = re.compile(r'<option[^>]*\bvalue="(-?\d+)"[^>]*>([^<]*)</option>')


def normalize_subdomain(value: str) -> str:
    """Return the portal subdomain from a bare name, a host name or a portal URL.

    Raises ValueError unless the result is a single DNS label, so user input can
    never send the credentials to a host outside ecocito.com.
    """
    value = value.strip().lower()
    host = URL(value).host if "://" in value else value.split("/", 1)[0]
    subdomain = (host or "").removesuffix(".ecocito.com")
    if not _SUBDOMAIN.fullmatch(subdomain):
        raise ValueError(f"Invalid Ecocito subdomain: {value!r}")
    return subdomain


def year_bounds(year: int) -> tuple[str, str]:
    """Return the date range of a calendar year, in UTC like the portal pages.

    The portal groups the months by the UTC date: starting at midnight in
    France (23:00 UTC the day before) adds the previous December.
    """
    return f"{year}-01-01T00:00:00.000Z", f"{year}-12-31T23:59:59.000Z"


def parse_monthly_counts(data: Any) -> list[int]:
    """Return the twelve monthly counts, January first, of a statistics answer.

    The answer lists months by French name; a range that starts on
    31 December adds that month first, so only the last twelve count.
    """
    try:
        months = data[-12:]
        if [month["Mois"] for month in months] != list(MONTHS):
            raise ValueError("months are not January to December")
        return [int(month["Nombre"]) for month in months]
    except (KeyError, TypeError, ValueError) as err:
        raise EcocitoError(f"Unexpected monthly statistics: {err}") from err


def parse_events(data: Any) -> list[dict[str, Any]]:
    """Return the rows of an event list."""
    try:
        rows = data["data"]
    except (KeyError, TypeError) as err:
        raise EcocitoError(f"Unexpected event list: {err}") from err
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise EcocitoError("Unexpected event list: the rows are not a list of objects")
    return rows


def parse_last_event(rows: list[dict[str, Any]]) -> datetime | None:
    """Return the date of the first row of an event list, None without rows."""
    if not rows:
        return None
    try:
        moment = datetime.fromisoformat(rows[0][EVENT_DATE_FIELD])
    except (KeyError, TypeError, ValueError) as err:
        raise EcocitoError(f"Unexpected event list: {err}") from err
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=PORTAL_TIMEZONE)
    return moment


def parse_materials(page: str) -> dict[int, str]:
    """Return the materials of the portal filter, without the 'all' entry."""
    select = _MATERIAL_SELECT.search(page)
    if select is None:
        raise EcocitoError("The material filter is missing from the portal page")
    return {
        int(value): html.unescape(label).strip()
        for value, label in _OPTION.findall(select.group(1))
        if int(value) != ALL_MATERIALS
    }


class EcocitoClient:
    """Log in to an Ecocito portal and read the account data.

    The session cookie lives in the aiohttp session, so give each account its
    own session.
    """

    def __init__(
        self,
        session: aiohttp.ClientSession,
        subdomain: str,
        username: str,
        password: str,
    ) -> None:
        self._session = session
        self._base_url = URL.build(scheme="https", host=f"{subdomain}.ecocito.com")
        self._username = username
        self._password = password

    @property
    def portal_url(self) -> str:
        """Return the portal home URL."""
        return str(self._base_url)

    async def async_login(self) -> None:
        """Open a portal session.

        The answer to the form is not checked: a rejected login shows up as
        EcocitoAuthError on the next data request, which the portal redirects
        to the login page.
        """
        await self._request(
            "POST",
            LOGIN_PATH,
            data={
                "Identifiant": self._username,
                "MotDePasse": self._password,
                "MaintenirConnexion": "false",
                "FranceConnectActif": "False",
                "ConnexionGlobale": "False",
            },
        )

    async def async_get_materials(self) -> dict[int, str]:
        """Return the materials this portal collects, by id."""
        body = await self._read("GET", MATERIALS_PAGE_PATH, "text/html")
        return parse_materials(body.decode())

    async def async_get_monthly_counts(
        self, kind: str, year: int, material_id: int = ALL_MATERIALS
    ) -> list[int]:
        """Return the monthly counts of a kind of statistics for a year."""
        path, extra_params = STATISTICS_ENDPOINTS[kind]
        start, end = year_bounds(year)
        data = await self._get_json(
            path,
            {
                "dateDebut": start,
                "dateFin": end,
                "idMatiere": str(material_id),
                **extra_params,
            },
        )
        return parse_monthly_counts(data)

    async def async_get_last_event(
        self, kind: str, first_year: int, last_year: int
    ) -> datetime | None:
        """Return the date of the latest event of a kind between two years."""
        return parse_last_event(
            await self.async_get_latest_events(kind, first_year, last_year, 1)
        )

    async def async_get_latest_events(
        self, kind: str, first_year: int, last_year: int, count: int
    ) -> list[dict[str, Any]]:
        """Return the raw rows of the latest events of a kind, newest first."""
        path = EVENT_GRIDS[kind]
        start, _ = year_bounds(first_year)
        _, end = year_bounds(last_year)
        sort = [{"selector": EVENT_DATE_FIELD, "desc": True}]
        data = await self._get_json(
            path,
            {
                "skip": "0",
                "take": str(count),
                "requireTotalCount": "false",
                "sort": json.dumps(sort, separators=(",", ":")),
                "dateDebut": start,
                "dateFin": end,
                # The portal answers an empty list unless asked to load it.
                "charger": "true",
                "idMatiere": str(ALL_MATERIALS),
            },
        )
        return parse_events(data)

    async def _get_json(self, path: str, params: dict[str, str]) -> Any:
        body = await self._read("GET", path, "application/json", params=params)
        try:
            return json.loads(body)
        except ValueError as err:
            raise EcocitoError(f"GET {path} returned invalid JSON") from err

    async def _read(
        self, method: str, path: str, content_type: str, **kwargs: Any
    ) -> bytes:
        """Return the body of an authenticated page or data request."""
        response, body = await self._request(method, path, **kwargs)
        if response.status in (301, 302, 303, 307, 308):
            location = response.headers.get("Location", "")
            if LOGIN_PATH in location:
                raise EcocitoAuthError("The portal session is not authenticated")
            raise EcocitoConnectionError(f"{method} {path} redirected to {location}")
        if response.content_type != content_type:
            raise EcocitoError(f"{method} {path} returned {response.content_type}")
        return body

    async def _request(
        self, method: str, path: str, **kwargs: Any
    ) -> tuple[aiohttp.ClientResponse, bytes]:
        try:
            async with self._session.request(
                method,
                self._base_url.with_path(path),
                allow_redirects=False,
                timeout=REQUEST_TIMEOUT,
                **kwargs,
            ) as response:
                body = await response.read()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise EcocitoConnectionError(
                f"Cannot reach {self._base_url.host}: {err}"
            ) from err
        if response.status >= 400:
            raise EcocitoConnectionError(
                f"{method} {path} returned HTTP {response.status}"
            )
        return response, body
