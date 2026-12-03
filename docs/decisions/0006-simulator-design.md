# ADR 0006: Netlist-based behavioural simulator with hidden faults

- Status: Accepted
- Date: 2026-11-27

## Context

The full workflow must be testable without hardware, with physically consistent readings, and without leaking answers to the model.

## Alternatives considered

SPICE (heavy dependency, slow, hard to explain); lookup tables of canned readings (inconsistent across probe combinations).

## Decision

A documented reference board (FWC-RB4) with a netlist; behavioural energised voltages; nodal analysis for resistance; junction-based diode readings; seeded noise; physical state changed only by technician actions. Faults live in `FaultSpec`, exposed nowhere except tests. The simulated multimeter implements the same `Instrument` contract as future drivers.

## Consequences

Readings are explainable and reproducible; simplifications are documented. Adding boards requires writing a model per board.
