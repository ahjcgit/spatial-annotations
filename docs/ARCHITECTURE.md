# Architecture

## Data flow

```mermaid
flowchart LR
    Q[Printed QR label] --> C[Android Camera2 / ZXing]
    C --> S[ScanController]
    S --> A[OkHttp client]
    A --> F[FastAPI]
    W[Browser companion] --> F
    F --> D[(SQLite)]
    S --> V[Screen-space note viewer]
```

A label contains `spatial:v1:<UUID>`. The backend stores the marker UUID separately
from the object's database ID. Different labels distinguish visually identical
objects; copying a label copies its identity.

Camera2 supplies YUV frames to the local ZXing decoder. The app selects a supported
size near 1280×960, analyzes about four frames per second, and stops on a valid
marker while keeping the recognized frame visible. ZXing feature centers are rotated
with the image and mapped with FIT_CENTER letterboxing; the highlights are not a
bounding box or world anchor. Bitmap conversion and decoding run on the camera worker.
A generation guard discards queued results after rescan/pause, and only one preview
update can be pending. Displayed bitmaps are released to GC rather than recycled while
Android RenderThread may still reference them. `ScanController` handles lookup, pagination, navigation, and cancellation
of stale requests. An unknown marker can be registered. Manual marker entry is
available for simulation and backend diagnostics.

The companion uses relative API URLs and renders user content with `textContent`.
It handles typing, object registration, note editing, group membership, and QR
printing. Clients refresh explicitly; membership changes apply on the next request.

## Storage and permissions

SQLAlchemy models cover users, sessions, groups, memberships, objects, and notes.
SQLite uses foreign keys and WAL. The schema is created on startup with `create_all`;
there is no migration system. PostgreSQL can be configured with a
`postgresql+psycopg://...` URL, but the test suite runs against SQLite.

Passwords use Argon2id. Bearer tokens are random, stored as SHA-256 digests, and
expire after `TOKEN_TTL_HOURS` (24 by default). Android stores sessions using Android
Keystore encryption; the browser keeps them in memory.

| Action | Access |
| --- | --- |
| Read object metadata | Anyone |
| Create / edit object | Signed-in user / original creator |
| Read public note | Anyone |
| Read private note | Author |
| Read group note | Current group member, including the author |
| Create note | Signed-in user; group notes require membership |
| Edit / delete note | Author, with current read access |
| Manage group membership | Group owner |

Permission filters run in SQL before pagination. Hidden notes return 404; editing
another author's visible note returns 403. Object metadata, including location, is
public. Notes contain server-generated author and timestamp fields. Request schemas
reject unknown fields and invalid coordinates. The API reference is served at
`/docs`, with its generated schema at `/openapi.json`.

## Android and RayNeo

The standard app uses native Android views and Camera2 with no vendor SDK.
`AnnotationRenderer` and `DeviceInput` are shared by the standard and optional
Mercury viewers. The latter mirrors a head-locked panel to both eyes and maps temple
gestures. Build selection and SDK installation are in [RayNeo setup](RAYNEO_SETUP.md).

QR decoding supplies identity, not pose. There is no head tracking, world-space
renderer, or persistent spatial anchor implementation. Stored spatial metadata is
an extension field. See [research references](RESEARCH.md) for earlier tracking work.

## Deployment

Compose binds `0.0.0.0:${BACKEND_PORT:-8000}` and persists SQLite in a named volume.
Check the port before starting; port 5173 is reserved for Rakazo. The Android server
URL is user-configured. Debug builds accept HTTP on private IPv4 addresses and
`127.0.0.1` for ADB reverse. Release builds require HTTPS. OkHttp rejects redirects;
normal TLS certificate validation remains enabled.

For a hostname you control, check ports 80/443, configure DNS, then run:

```bash
export SITE_ADDRESS=notes.example.org
docker compose -f docker-compose.yml -f docker-compose.https.yml up -d --build
```

The override uses Compose V2 `!reset` support to remove the direct backend port.
Caddy publishes 80/443 on all interfaces, limits request bodies to 1 MB, and stores
certificates in named volumes. Certificate issuance requires reachable DNS/ports.

Keep `.env`, credentials, and SDK binaries local. Back up SQLite through its backup
API or stop the service before copying the database and WAL files. `docker compose
down -v` deletes the data volume. The prototype has no password recovery or schema
migrations; account for those before a public deployment.

`POST /auth/login` is rate limited in memory before any password hashing: 20 attempts
per client IP per minute (`LOGIN_ATTEMPTS_PER_IP_PER_MINUTE`) and 5 failures per IP and
username per 15 minutes (`LOGIN_FAILURES_PER_ACCOUNT_PER_15_MINUTES`). A successful
login clears that username's failures. Throttled requests get 429 with `Retry-After`.
Limits reset on restart and assume one Uvicorn worker. The HTTPS override sets
`FORWARDED_ALLOW_IPS` so limits apply to real client IPs rather than Caddy's.

## Optional model-assisted identification (November 9 extension)

`Camera2 → rotated grayscale JPEG → authenticated POST /vision/detect → local NanoDet
category/box → user selects detection → GET /vision/candidates?label=cup → user confirms
registered instance → existing marker/object lookup → existing annotation permissions`.

`backend/app/vision.py` isolates optional inference dependencies and serializes CPU model
access. The model is preloaded at startup; overlapping requests queue briefly before 429
([details](DETECTOR_QUEUEING.md)). No image is stored. Owner-editable `spatial_metadata.detection_label` associates
public object records with categories; it is not an authorization grant. Native
`FramePreview` draws normalized model boxes with the same FIT_CENTER layout. The model
cannot infer unique identities for identical mugs. QR remains available. See
[setup, evidence and limits](MODEL_DETECTION.md).
