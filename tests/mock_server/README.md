# Abode Mock API Server

FastAPI-based mock server for Abode API endpoints used by the Home Assistant integration.

## Running Locally

### With Docker Compose (recommended)
```bash
docker compose up mock-abode
```

### Standalone
```bash
cd tests/mock_server
uv run python main.py
```

Server starts on http://localhost:8000. Run `main.py`, not `uvicorn main:app`:
the Socket.IO mount lives on `socket_app`, so serving `app` 403s every
Socket.IO handshake.

## API Documentation

FastAPI auto-generates docs at:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

## Test Accounts

| Username | Password | Panel MAC (login response) | Fixtures (`tests/fixtures/`) |
|---|---|---|---|
| `test@example.com` | `testpassword` | `00:11:22:33:44:55` | `login`, `panel`, `devices`, `oauth_claims` |
| `test2@example.com` | `testpassword2` | `66:77:88:99:AA:BB` | `login_account2`, `panel_account2`, `devices_account2`, `oauth_claims_account2` |

Each account has its own panel mode, devices, timeline and CMS settings.
Account 2's devices keep account 1's ids (`SR:PIR`, `ZB:db5b1a`, ...) with
their own uuids, the cross-account id collision real Abode accounts produce.
Both accounts share `automation.json`. Only account 2's `GET /api/v1/panel`
also carries its MAC; `panel.json` has none.

The mock picks the account per request:

- Abode API endpoints read the `ABODE-API-KEY` header, which carries the
  login response's `token`. An unknown key returns 401
  `{"detail": "Invalid session"}`; a missing header means account 1.
- `/api/auth2/claims` and Socket.IO connections read the `SESSION` cookie
  set at login. A missing or unknown cookie means account 1.
- `/api/test/state` and `/api/test/emit` take `?username=`, default
  `test@example.com`.

## Key Endpoints

### Authentication
- `POST /api/auth2/login` - Login and get session
- `GET /api/auth2/claims` - Get OAuth token
- `POST /api/v1/logout` - Logout

### Panel
- `GET /api/v1/panel` - Get panel status
- `PUT /api/v1/panel/mode/{area}/{mode}` - Set alarm mode (standby/home/away)
- `POST /integrations/v1/panel/alarm` - Trigger manual alarm

### Devices
- `GET /api/v1/devices` - List all devices
- `GET /api/v1/devices/{id}` - Get specific device
- `PUT /api/v1/devices/{id}` - Update device

### Timeline
- `GET /api/v1/timeline?size=10` - Get recent events

### CMS Settings
- `GET /integrations/v1/cms/settings` - Get monitoring settings
- `POST /integrations/v1/cms/settings` - Update monitoring settings

### Test Utilities
- `POST /api/test/reset` - Reset both accounts to defaults
- `GET /api/test/state` - View one account's state: panel mode, counts, test mode
- `POST /api/test/emit` - Send an arbitrary Socket.IO frame to one account's clients
- `POST /api/test/disconnect_all` - Force-disconnect every Socket.IO client (used by reconnect tests)

#### `POST /api/test/emit`

Used by integration tests to exercise the SocketIO push path
(`EventController._on_device_update`, `_on_mode_change`,
`_on_timeline_update`, `_on_automation_update`). The hook only calls
`sio.emit` — it does **not** mutate REST-side state, so tests that need a
coherent REST/push pair (e.g. `com.goabode.device.update` tests) must PUT the
REST change first and then emit the push.

Body:
```json
{ "event": "com.goabode.device.update", "data": "RF:01430030" }
```

`data` is forwarded verbatim as the frame payload; omit it to emit a frame
without a body.

## State Management

The server maintains in-memory state per account for:
- Panel mode (standby/home/away)
- Devices (loaded from the account's devices fixture)
- Timeline events
- CMS settings

Use `POST /api/test/reset` to reset state between tests.

## Example Usage

### Login
```bash
curl -X POST http://localhost:8000/api/auth2/login \
  -H "Content-Type: application/json" \
  -d '{"id":"test@example.com","password":"testpassword"}'
```

### Set Panel Mode
```bash
curl -X PUT http://localhost:8000/api/v1/panel/mode/area_1/away
```

### Get Devices
```bash
curl http://localhost:8000/api/v1/devices
```

### Reset State
```bash
curl -X POST http://localhost:8000/api/test/reset
```
