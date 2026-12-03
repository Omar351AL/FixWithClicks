# app/core

Cross-cutting primitives: `errors.py` (AppError hierarchy and handlers; uniform `{error: {code, message, details}}` responses), `logging.py` (JSON/plain formatters with secret redaction), `security.py` (Argon2id, password policy, JWT access tokens, refresh-token hashing), `credentials.py` (Fernet credential cipher with key rotation and masked hints), `rate_limit.py` (in-process sliding window), `time.py` (`utcnow`). Tested in `tests/unit/test_security_primitives.py`.
