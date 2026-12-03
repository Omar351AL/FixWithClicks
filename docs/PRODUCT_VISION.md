# Product vision

**FixWithClicks - You probe. AI diagnoses.**

Give AI models the practical instruments and information an electronics engineer uses to diagnose hardware failures, and let the model lead the procedure while the technician performs the physical actions.

## Who it is for

- Repair technicians and service engineers who troubleshoot boards and equipment.
- Workshops that want consistent, documented diagnostic procedures.
- Engineers who want an assistant that measures before it concludes.

## What makes it different

- **Instrument-connected, tool-driven**: the model works through typed tools (measure, ask, act, record, conclude), not free text.
- **The model leads**: the technician is not asked which test to run; the model chooses, explains the purpose, and gives exact probe locations.
- **Evidence over eloquence**: every conclusion links to measurements and separates observations, confirmed facts and interpretations, with alternatives and uncertainties.
- **Deterministic and safe by construction**: a state machine owns the session; safety restrictions are code, not prompts.
- **Provider-independent**: Gemini first; the architecture supports other providers and, later, coordinated specialist agents.
- **Honest about limits**: simulated data is labelled; unknown parts are not invented; in-circuit and processor-level limitations are stated.

## Long-term scope

Boards, power supplies, analog and digital circuits, relay control, discrete parts, ICs on PCBs, microcontrollers and embedded systems; waveform and protocol analysis; datasheet and PCB image understanding; guided repair and verification; IC test clips and switching matrices. Broad coverage is the ambition; universal fault detection is not promised.
