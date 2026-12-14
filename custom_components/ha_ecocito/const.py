"""Constants for the Ecocito integration."""

from datetime import timedelta
from zoneinfo import ZoneInfo

DOMAIN = "ha_ecocito"

CONF_SUBDOMAIN = "subdomain"

UPDATE_INTERVAL = timedelta(hours=6)
PORTAL_TIMEZONE = ZoneInfo("Europe/Paris")
# Safety stop for the history backfill, which ends at the first empty year.
MAX_HISTORY_YEARS = 20
