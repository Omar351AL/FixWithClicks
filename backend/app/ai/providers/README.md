# app/ai/providers

`base.py` provider-neutral types and `AIProvider`; `gemini.py` official google-genai integration (conversion, thought-signature round trip, error normalisation, model discovery, metadata-only connection test); `mock.py` deterministic FWC-RB4 procedure for tests (not an AI model); `registry.py` provider descriptors (planned providers are listed as not implemented) and factory. Tests: `tests/unit/test_gemini_provider.py`; opt-in live test in `tests/live/`.
