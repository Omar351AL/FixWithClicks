# Hardware communication protocol - draft v0

Status: draft for discussion. Not implemented. Breaking changes are expected until v1.

## Goals

Transport-independent messages between the hardware bridge and hardware nodes (ESP32 bridges, switching matrices): identification, capability discovery, configured acquisition, results with raw data, errors, safety interlocks. Every command is validated by the node itself as well as by the software.

## Framing

- JSON text messages, one per line (serial) or per frame (WebSocket/MQTT). UTF-8. Maximum 4 KiB per message.
- Every message has `v` (protocol version, integer), `type`, and `id` (sender-unique, echoed in replies).

## Messages

| type | Direction | Fields |
|---|---|---|
| `hello` | node -> host | `node_id`, `hw_rev`, `fw_version`, `capabilities` (list of functions and channels) |
| `identify` | host -> node | - |
| `configure` | host -> node | `function`, `range`, `channel` |
| `acquire` | host -> node | `request_id` (backend measurement request id), `function`, `positive`, `negative`, `timeout_ms` |
| `result` | node -> host | `request_id`, `value`, `unit`, `display`, `overload`, `raw` |
| `error` | node -> host | `code`, `message`, `request_id?` |
| `interlock` | node -> host | `state` (`safe` / `unsafe`), `reason` (e.g. supply detected on an ohms channel) |
| `cancel` | host -> node | `request_id` |

## Safety

Nodes must refuse resistance/continuity/diode acquisition when they detect voltage on the input, and must report `interlock` state. Active stimulus commands are not part of v0.

See `schema.json` for the JSON Schema of the draft.
