# Tecnosystemi integration for Home Assistant
Home Assistant integration for [Tecnosystemi](https://www.tecnosystemi.com) zoned air conditioning systems.

This integration allows to control zoned air conditioning systems that have already been configured with
the Tecnosystemi [Android](https://play.google.com/store/apps/details?id=it.tecnosystemi.TS) or 
[iOS app](https://apps.apple.com/it/app/tecnosystemi/id6450835877). 
The integration uses the same API endpoints of the apps, and both can be used at the same time.

## How to install

Requires Home Assistant 2026.11.0 or newer.

The easiest installation method is to use [HACS](https://www.hacs.xyz/). If your Home Assistant 
instance has HACS already configured, you can add the custom repository ```robol/tecnosystemi```, 
and then you will find the integration directly in HACS.

Otherwise, you can copy the ``custom_components/tecnosystemi`` folder from 
this repository inside the ``config/custom_components/`` folder of your Home Assistant instance. 
If you do not have a ``custom_components`` folder, simply create a new one.

## How to configure a new instance
Go to Settings -> Integrations and add a new Tecnosystemi instance. It will asks for username 
and password, and a PIN. The PIN is the one that you set up using the Android (or iOS) apps, 
and the same PIN is used across all Tecnosystemi systems (if you have more than one). 

## Supported systems

 * Polaris 5X

Maybe other versions could work, but I have not tested them. Feel free to reach out in case you 
get it working. 

## Temporary network failures

The integration polls the cloud API every minute. If a connection, DNS, timeout,
or interrupted-response error occurs, it keeps the last successfully fetched data
available for up to five minutes from the last successful poll. Polling continues
normally during this grace period, and transient errors are logged at debug level.
Timeouts are retried once before falling back to the cached data.

If the next failed poll finds the data is five minutes old or older, Home Assistant
marks the entities unavailable and logs the failure once. A successful poll restores
availability and starts a new grace period. The grace period applies only after a
successful poll in the current session; there is no cached-data fallback during
initial setup or after a restart. API/login errors and failed control commands are
not hidden by this fallback.

The grace period can be adjusted using `MAX_STALE_AGE` in
`custom_components/tecnosystemi/const.py`.
