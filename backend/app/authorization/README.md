# app/authorization

Roles (administrator, technician) and permissions (`roles.py`). Every endpoint declares a permission through `require_permission`; technicians only see their own sessions.
