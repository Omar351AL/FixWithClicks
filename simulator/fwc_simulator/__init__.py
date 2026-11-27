"""FixWithClicks simulator.

Provides simulated boards, fault scenarios and a simulated multimeter that implements
the same :class:`fwc_instruments.Instrument` contract as future physical drivers.

Every reading produced here carries ``SourceType.SIMULATED``. Scenario fault definitions
are hidden from AI models: only :meth:`Scenario.public_view` may be sent to a model.
"""

from fwc_simulator.circuits.board import BoardDefinition
from fwc_simulator.circuits.rb4 import RB4_BOARD
from fwc_simulator.instruments.simulated_multimeter import SimulatedMultimeter
from fwc_simulator.scenarios.catalog import SCENARIOS, get_scenario, list_scenarios
from fwc_simulator.scenarios.model import FaultSpec, Scenario
from fwc_simulator.state import PhysicalAction, PhysicalState

__all__ = [
    "RB4_BOARD",
    "SCENARIOS",
    "BoardDefinition",
    "FaultSpec",
    "PhysicalAction",
    "PhysicalState",
    "Scenario",
    "SimulatedMultimeter",
    "get_scenario",
    "list_scenarios",
]
