# hooks

`useSessionLiveEvents(sessionId)`: WebSocket client for live session events with first-message authentication, replay from the last sequence, deduplication and exponential reconnect. It merges events into the cached timeline and invalidates session detail, measurements and reports. Returns `{ connected }` so callers can fall back to polling.
