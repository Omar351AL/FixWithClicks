# app/authentication

Users and refresh tokens (`models.py`), login with rate limiting and timing-safe failure, refresh rotation with reuse detection, logout, password change (`service.py`), request authentication and permission dependencies (`dependencies.py`), endpoints (`router.py`: `/setup/status`, `/auth/*`). Tested in `tests/integration/test_auth_and_admin_api.py`.
