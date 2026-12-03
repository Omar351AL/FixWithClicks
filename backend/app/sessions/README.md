# app/sessions

Session aggregate (`models.py`: sessions with optimistic version column, events, provider-neutral messages, tool invocations), the deterministic `state_machine.py`, timeline recording and publishing (`timeline.py`), lifecycle services (create, start, pause, resume, cancel, notes, restart recovery) and the session API (`router.py`, including requests, events, measurements, invocations and reports).
