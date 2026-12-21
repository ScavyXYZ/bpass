# Architecture

> [Чинна інструкція](uk/development.md) · [Current guide](en/development.md) · [Index](README.md)

## Components and data flow

FastAPI lifespan owns one Runtime and shared model instance. Each camera has an independent capture thread and single-slot latest-frame buffer. A cyclic AsyncIO scheduler handles explicit sessions. Separate per-camera tasks run automatic identification. Both use recent frames. CPU/model work and JPEG encoding run off the API loop. SQL operations use short-lived SQLite connections, foreign keys, WAL, parameterized statements and transactions. No generic repository abstraction or per-camera AI model is created.

```mermaid
flowchart LR
  UI[Native bpass console / optional React app] --> API[FastAPI REST]
  UI <--> WS[WebSocket gateway]
  API --> DB[(SQLite + versioned migrations)]
  API --> CM[Camera Manager]
  CM --> CW[Independent Camera Workers]
  CW --> FB[One-slot Frame Buffers]
  FB --> IS[Fair Inference Scheduler]
  IS --> CV[Shared Vision Engine]
  API --> VS[Verification Session Manager]
  CV --> VS
  VS --> AC[Access Controller]
  AC --> HW[Hardware Router: mock / ESP32 serial]
  VS --> EM[Event Manager + audit]
  EM --> DB
  EM --> WS
  CW --> SS[Shared JPEG encoder / Stream Server]
  SS --> UI
  MON[Monitoring Service] --> WS
  MON --> CM
```

The vision module has no FastAPI, frontend or actuator imports. The access module evaluates rights independently of identity verification. Enrollment produces no unlock command. Hardware selection is persisted per point; a broken serial device never falls back silently to mock authorization.

## Multi-camera pipeline

```mermaid
flowchart LR
  C1[USB / camera 1] --> W1[Worker 1] --> B1[Latest frame 1]
  C2[RTSP / camera 2] --> W2[Worker 2] --> B2[Latest frame 2]
  CN[File / synthetic / N] --> WN[Worker N] --> BN[Latest frame N]
  B1 --> S[Round-robin active sessions]
  B2 --> S
  BN --> S
  S --> E[One shared detector + embedding session]
  S --> D[Skip stale frames; never accumulate a queue]
  E --> R[Per-session result]
```

Capture and inference rates are distinct. Priority adjusts eligibility cadence while cyclic service gives each active camera an opportunity. SFace and both MiniFASNet sessions support CUDA or CPU. The default auto mode permits CPU fallback during initialization. YuNet uses OpenCV on CPU with a 320×320 letterbox. Automatic lanes continue watching their cameras between explicit sessions.

Preview grids use self-paced JPEG snapshots, one outstanding request per tile. A per-camera JPEG cache shares encoded bytes across viewers. MJPEG is available for dedicated clients; avoid opening 16 persistent HTTP/1.1 streams from one origin. WebSocket queues are bounded to 64 messages with a maximum of 32 subscribers. Clients refresh REST state after reconnect.

## Automatic identification in the prototype

`Runtime.sync_lanes` maintains one task per enabled USB, RTSP or HTTP camera assigned to an active mock terminal. A shared gallery refreshes on database revision changes. Each task independently checks quality, liveness and the best candidate against the similarity and margin thresholds. After consecutive matches, the verification manager checks access rights. A successful grant with an image links the access event to an encrypted JPEG and an inferred direction (alternating per person across all terminals, starting with entry) plus the terminal and camera names in `passages`.

The operator monitor polls `/api/cameras/{id}/terminal` for each camera and `/api/passages?point=ID` for the last grant. The single-camera screen uses the same JPEG and status headers. Neither view measures a physical crossing.

## Claimed-identity verification via API

```mermaid
sequenceDiagram
  participant U as User / operator
  participant A as API
  participant S as Session manager
  participant V as Vision engine
  participant P as Policy controller
  participant H as Hardware
  U->>A: Claimed identifier + selected camera
  A->>S: Check active user, consent, template, camera
  S->>V: Latest frame for this claimed identity
  V->>V: Detect exactly one face, assess quality, align
  V->>V: Assess liveness; compare one template
  V-->>S: Match / mismatch / unknown / spoof
  S->>P: Verified identity + current access point
  P->>P: Active profile, grant, group, expiry, UTC schedule
  alt Verified and permitted
    P->>H: Authenticated unlock with command ID
    H-->>S: Valid ACK or error
  else Failed or uncertain
    S-->>U: Deny; offer PIN / supervised access
  end
  S-->>U: Persisted event + WebSocket notification
```

## Database ER diagram

```mermaid
erDiagram
  roles ||--o{ users : assigns
  users ||--o{ user_group_members : joins
  user_groups ||--o{ user_group_members : includes
  access_zones ||--o{ access_points : contains
  access_points ||--o{ cameras : observes
  users ||--o{ permissions : receives
  user_groups ||--o{ permissions : receives
  access_points ||--o{ permissions : grants
  access_schedules ||--o{ permissions : constrains
  users ||--o{ consent_records : records
  users ||--o| biometric_templates : enrolls
  users ||--o{ verification_sessions : initiates
  cameras ||--o{ verification_sessions : serves
  access_points ||--o{ verification_sessions : targets
  verification_sessions ||--o{ access_events : produces
  users ||--o{ access_events : subject
  cameras ||--o{ access_events : source
  access_points ||--o{ access_events : decides
  users ||--o{ system_events : audits
  users ||--o{ auth_sessions : authenticates
  access_points ||--o| hardware_devices : controls
  settings { string key PK
    string value
  }
  schema_migrations { string version PK }
```

IDs are UUIDs except deterministic demo/bootstrap records. Timestamps are UTC ISO 8601. Templates have one encrypted row per user; consent has a separate history. Permissions refer to exactly one user or group. Camera deletion preserves access-point history while setting historical camera references to NULL. Explicit personal-data deletion also removes attributable historical rows.

## Claimed-identity access decision

```mermaid
flowchart TD
  I[Claimed identity] --> M{Face or PIN?}
  M -->|Face| C{Consent + correct template?}
  C -->|No| D[Deny and audit]
  C -->|Yes| V{Quality + LIVE + 1:1 match?}
  M -->|PIN| N{Valid salted PIN hash?}
  V -->|No / unknown| D
  N -->|No| D
  V -->|Yes| P{Active user and point?}
  N -->|Yes| P
  P -->|No| D
  P -->|Yes| G{Grant + group + schedule + expiry valid?}
  G -->|No| D
  G -->|Yes| H{Actuator command acknowledged?}
  H -->|No| D
  H -->|Yes| O[Grant and audit; timed auto-lock]
```

## Hardware communication

```mermaid
sequenceDiagram
  participant B as Backend serial adapter
  participant E as ESP32
  B->>E: HMAC(HELLO | random challenge)
  E-->>B: Signed ACK: challenge, boot nonce, sequence, sensor
  B->>E: HMAC(OPEN | boot | sequence+1 | UUID | duration)
  E->>E: Validate MAC, boot, increasing sequence, duration
  E->>E: Servo open; LED; buzzer; start bounded timer
  E-->>B: Signed ACK with command UUID + sequence
  Note over E: Exact duplicate ACKs without re-actuation; older sequence rejects
  E->>E: Timer expires → servo closes independently of backend
  B->>E: Periodic authenticated HELLO heartbeat
  E-->>B: Door sensor + actuator state
```

## Engineering decisions

SQLite's standard-library driver replaces unavailable SQLAlchemy/Alembic in this environment; migrations live in `backend/app/database/migrations/`. The schema tracker and DDL run in a transaction. Production migration changes require adding a new numbered SQL file, not editing applied migrations.

The React console uses TanStack Query, Recharts, Lucide and strict TypeScript; shared CSS provides an equivalent small component styling system instead of shadcn/Tailwind. The primary Ukrainian console in `frontend/offline/` uses native browser modules and does not require an npm build.
