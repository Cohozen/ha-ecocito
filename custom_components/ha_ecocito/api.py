"""Async client for an Ecocito user portal (https://<subdomain>.ecocito.com).

The portal has no public API: the client logs in with the account form and
reads the JSON endpoints used by the portal pages. It does not depend on
Home Assistant so it can move to its own package later.
"""

from __future__ import annotations

from datetime import UTC, datetime
import json
import re
from typing import Any
from zoneinfo import ZoneInfo

import aiohttp
from yarl import URL

from .exceptions import EcocitoAuthError, EcocitoConnectionError, EcocitoError

LOGIN_PATH = "/Usager/Profil/Connexion"
ALL_MATERIALS = "-1"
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
PORTAL_TIMEZONE = ZoneInfo("Europe/Paris")
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)
_SUBDOMAIN = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?")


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
    """Return the date range the portal sends for a calendar year in France."""
    start = datetime(year, 1, 1, tzinfo=PORTAL_TIMEZONE)
    end = datetime(year, 12, 31, 23, 59, 59, tzinfo=PORTAL_TIMEZONE)
    return _portal_datetime(start), _portal_datetime(end)


def _portal_datetime(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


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

    async def async_get_statistics(self, year: int) -> dict[str, Any]:
        """Return the raw monthly statistics of every kind for a year."""
        start, end = year_bounds(year)
        return {
            key: await self._get_json(
                path,
                {
                    "dateDebut": start,
                    "dateFin": end,
                    "idMatiere": ALL_MATERIALS,
                    **extra_params,
                },
            )
            for key, (path, extra_params) in STATISTICS_ENDPOINTS.items()
        }

    async def _get_json(self, path: str, params: dict[str, str]) -> Any:
        response, body = await self._request("GET", path, params=params)
        if response.status in (301, 302, 303, 307, 308):
            location = response.headers.get("Location", "")
            if LOGIN_PATH in location:
                raise EcocitoAuthError("The portal session is not authenticated")
            raise EcocitoConnectionError(f"GET {path} redirected to {location}")
        if response.content_type != "application/json":
            raise EcocitoError(f"GET {path} returned {response.content_type}")
        try:
            return json.loads(body)
        except ValueError as err:
            raise EcocitoError(f"GET {path} returned invalid JSON") from err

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
