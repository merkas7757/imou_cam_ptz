# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

`imou_cam_ptz` is a HACS-style Home Assistant custom integration focused on **PTZ
(Pan-Tilt-Zoom)** control of Imou cameras. It is a focused remake of the original
[`imou_life`](https://github.com/user2684/imou_life) integration and bundles an enhanced
copy of the [`imouapi`](https://github.com/user2684/imouapi) library under
`custom_components/imou_cam_ptz/imouapi/`.

- **Domain**: `imou_cam_ptz`
- **Platforms**: `button`, `select`, `sensor` (defined in `const.py` `PLATFORMS`)
- **IoT class**: `cloud_polling` — talks to the Imou OpenAPI (`https://openapi.easy4ip.com/openapi`, `DEFAULT_API_URL` in `const.py`)
- **Config flow**: yes — login (App ID + App Secret) → discover registered devices → pick a channel
- **Dependencies**: none beyond HA core (`aiohttp`, `voluptuous`) + stdlib. `manifest.json` `requirements: []` is correct. Do **not** add the bundled `imouapi` to requirements — it ships inside the integration.

## Architecture (how the pieces fit)

- `config_flow.py` — `ImouFlowHandler`: `async_step_user → async_step_login → async_step_discover`. Validates credentials via `ImouAPIClient.async_connect()`, discovers channels via `ImouDiscoverService.async_discover_channels()`, then creates a config entry keyed by `"{device_id}-{channel_id}"`.
- `__init__.py` — `async_setup_entry`: builds an `ImouAPIClient` + `ImouCamChannel`, calls `channel.async_initialize()` to discover sensors, disables all sensors (enabled individually later), creates an `ImouDataUpdateCoordinator`, forces a refresh, then forwards setup to the platforms in `PLATFORMS`.
- `coordinator.py` — `ImouDataUpdateCoordinator`: polls the channel on `OPTION_SCAN_INTERVAL` (default 900s).
- `entity.py` — base entity + `ImouEntity` pattern shared by platforms.
- `button.py` / `select.py` / `sensor.py` — platform entities created from the channel's discovered sensors (e.g. `restartDevice` button, `turnCollection` select for PTZ favorites/presets, `status` sensor).
- `imouapi/` — the device/API library: `api.py` (`ImouAPIClient`), `channel.py` (`ImouCamChannel`, `ImouDiscoverService`), `channel_entity.py` (sensor factory), `exceptions.py` (`ImouException` with `to_string()`/`get_title()`), `const.py`.

Config entry data keys (`const.py`): `api_url`, `app_id`, `app_secret`, `device_id`, `channel_id`, `channel_name`.
Options keys: `api_timeout`, `api_url`, `camera_wait_before_download`, `wait_after_wakeup`, `scan_interval`.

## Running it on the local dev instance

The HA dev instance lives at `core/` (config dir `core/config`, served on http://localhost:8123).
This integration is wired in via a **symlink** (so source edits propagate without copying):

```
core/config/custom_components/imou_cam_ptz -> <this repo>/custom_components/imou_cam_ptz
```

After code changes, restart HA to pick them up (custom-component code is not hot-reloaded):
```bash
cd core && source .venv/bin/activate && hass -c config   # (restart the running instance)
```
Then **Settings → Devices & services → + Add Integration → "Imou Camera PTZ"**.

The discovery step hits the **live Imou OpenAPI**, so completing the flow requires real Imou
App ID/Secret (from the Imou Console) and at least one registered Imou device. There is no
offline/mock mode.

## Review findings (open issues to fix)

Tracked from the initial review. None block loading; all are quality/UX:

1. **`__init__.py:94` — wrong exception on init failure.** On
   `channel.async_initialize()` failure it does `raise ImouException() from exception`.
   A bare `ImouException` makes setup fail hard with no retry. Use
   `raise ConfigEntryNotReady(...) from exception` instead — `ConfigEntryNotReady` is
   already imported but unused for this path. This matters for a cloud-polled device that
   may be unreachable at setup time (HA retries `ConfigEntryNotReady` automatically).

2. **Translation key mismatch in `translations/en.json`.** The schema keys in
   `config_flow.py` are `api_url`, `app_id`, `app_secret` (login) and
   `discovered_channel`, `channel_name` (discover) — all defined in `const.py`. But
   `en.json` defines `login.data.enable_discover` (not in the schema) and
   `discover.data.device_name` (schema uses `channel_name`). Mismatched keys won't get
   friendly labels in the UI (raw key names shown). Align the `en.json` `data` keys with
   the `const.py` keys: rename `device_name` → `channel_name`, drop `enable_discover`
   (or add it to the schema if intended).

3. **`config_flow.py:1` — docstring typo** "Xonfig flow for Imou PTZ." → "Config flow for Imou PTZ." (cosmetic).

4. **Runtime-only behavior to confirm with real devices.** The discover step calls
   `channel.get_device_id()`, `channel.get_channel_id()`, `channel.get_name()` on the
   objects returned by `ImouDiscoverService.async_discover_channels()`. These import fine
   but are only exercised against real Imou devices — verify the returned objects expose
   those methods when first testing with real hardware.

## Dev environment facts (cross-references)

- Top-level workspace guide: `../CLAUDE.md` (core + frontend + docs layout).
- Core dev guide: `../core/CLAUDE.md` (Python 3.14, `uv run pytest`, translations regen,
  PR/commit rules).
- Helper to install an integration's pip deps (none needed here, but for future deps):
  `cd core && source .venv/bin/activate && python -m script.install_integration_requirements imou_cam_ptz`