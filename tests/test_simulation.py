from core.simulation import SimulationContextGenerator


def test_simulation_generates_context():
    sim = SimulationContextGenerator(seed=1)
    ctx = sim.next_context()
    assert ctx.process_name
    assert ctx.app_name
    assert ctx.timestamp is not None
