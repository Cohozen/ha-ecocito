"""Constants for the Ecocito integration."""

from datetime import timedelta

DOMAIN = "ha_ecocito"

CONF_SUBDOMAIN = "subdomain"

UPDATE_INTERVAL = timedelta(hours=6)
# Safety stop for the history backfill, which ends at the first empty year.
MAX_HISTORY_YEARS = 20
