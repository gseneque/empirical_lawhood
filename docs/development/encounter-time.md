# Preserve availability and native time in an encounter

SPDX-License-Identifier: CC-BY-4.0

This guide defines the time meanings used at the Quake boundary.
It prevents a late or uncertain observation from becoming an earlier actor input.
Choose the native clock and its generation before comparing coordinates.

## Clocks and information positions

| Clock or timestamp | Meaning | Permitted use |
| --- | --- | --- |
| Native server time | The selected server's model time, with a world generation | Application expiry when the native guard supplies the actual current coordinate |
| Applied command duration | The duration actually integrated by the server | Movement accounting, separately from requested duration and elapsed host time |
| Client represented time | The time represented by authoritative, predicted or interpolated client state | Observation provenance, with the stated estimator ancestry |
| Actor arrival clock | The actor process's monotonic arrival event | Exact local availability, within that process generation |
| Host monotonic diagnostic time | Host measurement of work, transport or delay | Operational measurement, with no implicit cross-host alignment |
| UTC | Wall-clock label for collection and publication | Human inspection and independently dated status |
| Media time | Playback or capture position in a selected video | Display alignment only when an actual mapping supports it |

Keep occurrence, sampling, capture, delivery and decision cutoff separate.
Unknown native occurrence remains unknown.
An exact arrival event does not establish an exact native occurrence or media alignment.
Changing a process or world generation requires a distinct clock or coordinate-frame identity.

## Conservative interval admission

The existing owner is `empirical_lawhood.science.models.time`.
`ClockTransport.project` retains its source, target, validity domain and original transport.
`ClockProjection.bounds()` returns the exact closed target interval, including its declared tolerance.
An unavailable or out-of-domain projection returns `(None, None)`.

`assess_availability_interval` compares that availability interval against a selected `InformationCutoff` and `ClockSpec`.
Supply the actual `CausalPhase` and `OutcomeAccess`.
The function refuses incompatible units, frame, clock generation, endpoint origins and reversed intervals.

For an inclusive cutoff at t:

- An upper endpoint at or before t is certainly available.
- A lower endpoint after t is certainly late.
- An interval that straddles t remains unresolved.

For an exclusive cutoff, an upper endpoint equal to t cannot establish availability.
Missing alignment or a missing cutoff coordinate remains unresolved.
Privileged or sealed information remains ineligible regardless of time.
An earlier phase cannot authorize a later delivery.

The result is `ADMITTED`, `AFTER_CUTOFF`, `UNRESOLVED` or `INELIGIBLE`.
Only `ADMITTED` permits use under this interval contract.
The helper does not change the existing exact-only continuing-source scheduler profile.

## Retained decisions and outstanding effects

Retain the clock mapping and input cutoff used by the original request.
A later correction or improved alignment is a later record.
It cannot modify the request's original information set.

Keep intent, transport receipt, native acceptance, native application and observed consequence distinct.
A missing receipt does not prove that an effect did not occur.
An unknown effect permits read-only reconciliation, never automatic resubmission.
Recheck current world, connection, body and expiry at native application.

Retention rollover preserves the encounter, actor, dependence identity and pending-effect frontier.
An administrative epoch does not start a new scientific unit.
Actor-state restoration is separate from the service's observation cache.
An investigator archive does not grant the actor access to missing observations.

## Focused verification

```sh
uv run --no-sync pytest -q tests/kernel/test_availability_intervals.py tests/kernel/test_time_validation.py
```

These controls exercise software admission, exact decimal boundaries and preserved historical clock records.
They establish no measured native-clock alignment or sustained installation result.

## References and research

- [Time contract owner](../../src/empirical_lawhood/science/models/time.py).
- [Continuing-source contracts](../../src/empirical_lawhood/science/inquiry/continuing_source.py).
- [Continuing-source guide](continuing-sources.md).
