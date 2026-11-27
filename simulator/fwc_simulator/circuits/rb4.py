"""FWC-RB4: four-channel 12 V relay driver board.

This is a reference design defined by FixWithClicks for simulation. It is not a
commercial product. Pinouts of the standard parts used (ULN2003A DIP-16, 74HC08 DIP-14,
LM7805 TO-220) follow their manufacturers' standard packages; see
``backend/app/components/data`` for the sourced component records.
"""

from __future__ import annotations

from fwc_simulator.circuits.board import BoardDefinition, ComponentDef, PinDef


def _two_pin(designator: str, part: str, description: str, net1: str, net2: str,
             names: tuple[str, str] = ("1", "2"), part_number: str | None = None) -> ComponentDef:
    return ComponentDef(
        designator=designator,
        part=part,
        description=description,
        part_number=part_number,
        pins=(PinDef("1", names[0], net1), PinDef("2", names[1], net2)),
    )


def _relay(n: int) -> ComponentDef:
    return ComponentDef(
        designator=f"K{n}",
        part="12 V DC relay, SPDT",
        part_number="SRD-12VDC-SL-C",
        description=f"Channel {n} relay. Coil A1 to +12 V rail, coil A2 to OUT{n}.",
        pins=(
            PinDef("A1", "coil +", "V12"),
            PinDef("A2", "coil -", f"OUT{n}"),
            PinDef("COM", "common contact", f"K{n}_COM"),
            PinDef("NO", "normally open contact", f"K{n}_NO"),
            PinDef("NC", "normally closed contact", f"K{n}_NC"),
        ),
    )


_ULN_PINS = (
    PinDef("1", "1B (input 1)", "DRV1"),
    PinDef("2", "2B (input 2)", "DRV2"),
    PinDef("3", "3B (input 3)", "DRV3"),
    PinDef("4", "4B (input 4)", "DRV4"),
    PinDef("5", "5B (unused input)", "GND"),
    PinDef("6", "6B (unused input)", "GND"),
    PinDef("7", "7B (unused input)", "GND"),
    PinDef("8", "E (ground)", "GND"),
    PinDef("9", "COM (clamp diode common)", "V12"),
    PinDef("10", "7C (unused output)", "U1_NC10"),
    PinDef("11", "6C (unused output)", "U1_NC11"),
    PinDef("12", "5C (unused output)", "U1_NC12"),
    PinDef("13", "4C (output 4)", "OUT4"),
    PinDef("14", "3C (output 3)", "OUT3"),
    PinDef("15", "2C (output 2)", "OUT2"),
    PinDef("16", "1C (output 1)", "OUT1"),
)

_HC08_PINS = (
    PinDef("1", "1A", "CTRL1"),
    PinDef("2", "1B", "EN"),
    PinDef("3", "1Y", "DRV1"),
    PinDef("4", "2A", "CTRL2"),
    PinDef("5", "2B", "EN"),
    PinDef("6", "2Y", "DRV2"),
    PinDef("7", "GND", "GND"),
    PinDef("8", "3Y", "DRV3"),
    PinDef("9", "3A", "CTRL3"),
    PinDef("10", "3B", "EN"),
    PinDef("11", "4Y", "DRV4"),
    PinDef("12", "4A", "CTRL4"),
    PinDef("13", "4B", "EN"),
    PinDef("14", "VCC", "V5"),
)

#: Output pin of U1 (ULN2003A) for each channel.
ULN_OUTPUT_PIN = {1: "16", 2: "15", 3: "14", 4: "13"}
#: Output pin of U3 (74HC08) for each channel.
GATE_OUTPUT_PIN = {1: "3", 2: "6", 3: "8", 4: "11"}

RB4_BOARD = BoardDefinition(
    board_id="FWC-RB4",
    name="FWC-RB4 four-channel 12 V relay driver board",
    summary=(
        "12 V relay driver: external 5 V logic control inputs gated by a 74HC08 AND gate, "
        "driving a ULN2003A Darlington array that sinks the 12 V relay coils."
    ),
    functional_description=(
        "Power: 12 V DC enters on J1 (pin 1 = +12 V, pin 2 = GND), passes fuse F1 (1 A) "
        "onto the +12 V rail (test point TP2). R9 (4.7 kOhm) bleeds the +12 V rail.",
        "U2 (LM7805) regulates the +5 V logic rail (test point TP3) from the +12 V rail. "
        "C1 and C2 are the input and output capacitors. TP1 is ground.",
        "Control: J2 pins 1-4 carry CTRL1-CTRL4 from the external controller (5 V logic, "
        "active high, 10 kOhm pull-downs R1-R4). J2 pin 5 is EN, pulled up to +5 V by R5; "
        "J2 pin 6 is GND.",
        "Logic: U3 (74HC08) produces DRVn = CTRLn AND EN for each channel.",
        "Driver: U1 (ULN2003A) inputs pins 1-4 = DRV1-DRV4; outputs pin 16 = OUT1, "
        "pin 15 = OUT2, pin 14 = OUT3, pin 13 = OUT4; pin 8 = GND; pin 9 (COM) = +12 V.",
        "Relays: K1-K4 coils connect between the +12 V rail (A1) and OUTn (A2). "
        "When a channel is driven, U1 sinks the coil current and the relay energises.",
        "C7-C10 (100 nF) are EMI capacitors from OUT1-OUT4 to GND.",
    ),
    components=(
        _two_pin("J1", "2-pin terminal block", "12 V DC power input", "VIN", "GND",
                 ("+12 V in", "GND")),
        _two_pin("F1", "Fuse 1 A fast-acting, 5x20 mm", "Input fuse", "VIN", "V12",
                 ("supply side", "rail side")),
        _two_pin("C1", "Electrolytic 100 uF 25 V", "+12 V rail bulk capacitor", "V12", "GND",
                 ("+", "-")),
        _two_pin("R9", "Resistor 4.7 kOhm 0.25 W", "+12 V rail bleeder", "V12", "GND"),
        ComponentDef(
            designator="U2",
            part="LM7805 5 V linear regulator, TO-220",
            part_number="LM7805",
            description="+5 V logic regulator",
            pins=(
                PinDef("1", "INPUT", "V12"),
                PinDef("2", "GND", "GND"),
                PinDef("3", "OUTPUT", "V5"),
            ),
        ),
        _two_pin("C2", "Electrolytic 10 uF 16 V", "+5 V rail output capacitor", "V5", "GND",
                 ("+", "-")),
        _two_pin("C3", "Ceramic 100 nF", "U3 decoupling", "V5", "GND"),
        ComponentDef(
            designator="J2",
            part="6-pin 2.54 mm header",
            description="Control input from external controller",
            pins=(
                PinDef("1", "CTRL1", "CTRL1"),
                PinDef("2", "CTRL2", "CTRL2"),
                PinDef("3", "CTRL3", "CTRL3"),
                PinDef("4", "CTRL4", "CTRL4"),
                PinDef("5", "EN", "EN"),
                PinDef("6", "GND", "GND"),
            ),
        ),
        *(
            _two_pin(f"R{n}", "Resistor 10 kOhm 0.125 W", f"CTRL{n} pull-down",
                     f"CTRL{n}", "GND")
            for n in range(1, 5)
        ),
        _two_pin("R5", "Resistor 10 kOhm 0.125 W", "EN pull-up", "V5", "EN"),
        ComponentDef(
            designator="U3",
            part="74HC08 quad 2-input AND gate, DIP-14",
            part_number="SN74HC08N",
            description="Control gating: DRVn = CTRLn AND EN",
            pins=_HC08_PINS,
        ),
        ComponentDef(
            designator="U1",
            part="ULN2003A Darlington transistor array, DIP-16",
            part_number="ULN2003AN",
            description="Relay coil low-side driver",
            pins=_ULN_PINS,
        ),
        *(_relay(n) for n in range(1, 5)),
        *(
            _two_pin(f"C{n + 6}", "Ceramic 100 nF 50 V", f"OUT{n} EMI capacitor",
                     f"OUT{n}", "GND")
            for n in range(1, 5)
        ),
        ComponentDef("TP1", "Test point", "Ground", (PinDef("1", "GND", "GND"),)),
        ComponentDef("TP2", "Test point", "+12 V rail", (PinDef("1", "+12 V", "V12"),)),
        ComponentDef("TP3", "Test point", "+5 V rail", (PinDef("1", "+5 V", "V5"),)),
    ),
    net_descriptions={
        "GND": "Ground",
        "VIN": "Supply side of fuse F1",
        "V12": "+12 V rail after F1",
        "V5": "+5 V logic rail (U2 output)",
        "EN": "Enable, pulled up to +5 V",
        **{f"CTRL{n}": f"Control input {n} from J2" for n in range(1, 5)},
        **{f"DRV{n}": f"74HC08 output / ULN2003A input {n}" for n in range(1, 5)},
        **{f"OUT{n}": f"ULN2003A output {n} / relay K{n} coil A2" for n in range(1, 5)},
    },
    disclaimer=(
        "FWC-RB4 is a FixWithClicks reference design used by the simulator. "
        "Readings from it are simulated, not measured."
    ),
)
