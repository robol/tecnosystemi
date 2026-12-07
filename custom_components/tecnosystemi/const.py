"""Constants for the Tecnosystemi integration."""

from datetime import timedelta

DOMAIN = "tecnosystemi"

# Keep the last complete poll available briefly during network outages.
MAX_STALE_AGE = timedelta(minutes=5)
