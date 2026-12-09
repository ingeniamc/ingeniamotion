import time
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any

import pytest

from ingeniamotion.enums import FSoEState
from ingeniamotion.fsoe import FSOE_MASTER_INSTALLED, FSoEMaster
from ingeniamotion.motion_controller import MotionController
from tests.conftest import timeout_loop

if FSOE_MASTER_INSTALLED:
    from fsoe_master import fsoe_master

if TYPE_CHECKING:
    from pytest_mock import MockerFixture

    if FSOE_MASTER_INSTALLED:
        from ingeniamotion.fsoe_master.handler import FSoEMasterHandler


def test_fsoe_master_not_installed() -> None:
    try:
        import fsoe_master  # ruff: ignore[unused-import, import-outside-top-level]
    except ModuleNotFoundError:
        pass
    else:
        pytest.skip("fsoe_master is installed")

    mc = MotionController()
    with pytest.raises(NotImplementedError):
        mc.fsoe


@pytest.mark.virtual
@pytest.mark.skipif(not FSOE_MASTER_INSTALLED, reason="fsoe_master is not installed")
@pytest.mark.parametrize(
    ("start_with_configure", "start_master"),
    [(False, True), (True, True), (True, False)],
)
def test_fsoe_pdo_lifecycle_groups_handlers_by_network(
    mocker: "MockerFixture", start_with_configure: bool, start_master: bool
) -> None:
    mc = MotionController()
    fsoe = mc.fsoe
    networks = {"a": mocker.Mock(), "b": mocker.Mock(), "c": mocker.Mock()}
    for network_alias, network in (("net1", networks["a"]), ("net2", networks["c"])):
        mc.register_network(network_alias, network)
    for alias, network in (("a", networks["a"]), ("b", networks["a"]), ("c", networks["c"])):
        servo = mocker.Mock()
        servo.dictionary = mocker.Mock(subnodes=[])
        servo.disconnect_event = mocker.Mock()
        mc.create_motion_node(alias, servo, network)

    handlers = {}
    for alias in networks:
        handler = mocker.Mock()
        handler.running = True
        handler.watchdog_timeout = 0.0
        fsoe._handlers[alias] = handler
        handlers[alias] = handler

    start_pdos = mocker.patch.object(mc.capture.pdo, "start_pdos")
    stop_pdos = mocker.patch.object(mc.capture.pdo, "stop_pdos")
    if start_with_configure:
        fsoe.configure_pdos(start_pdos=True, start_master=start_master)
        for handler in handlers.values():
            handler.configure_pdo_maps.assert_called_once_with()
            handler.set_pdo_maps_to_slave.assert_called_once_with()
    else:
        fsoe.start_master(start_pdos=True)
    handlers_started = start_master or not start_with_configure

    expected_start_calls = [
        mocker.call(servo="a", servos={"a", "b"}),
        mocker.call(servo="c", servos={"c"}),
    ]
    start_pdos.assert_has_calls(expected_start_calls, any_order=True)
    assert start_pdos.call_count == 2
    for handler in handlers.values():
        if handlers_started:
            handler.start.assert_called_once_with()
        else:
            handler.start.assert_not_called()
        handler.running = handlers_started

    fsoe.stop_master(stop_pdos=True)

    expected_stop_calls = [mocker.call(servo="a"), mocker.call(servo="c")]
    stop_pdos.assert_has_calls(expected_stop_calls, any_order=True)
    assert stop_pdos.call_count == 2
    for handler in handlers.values():
        if handlers_started:
            handler.stop.assert_called_once_with()
        else:
            handler.stop.assert_not_called()


@pytest.mark.fsoe
def test_start_and_stop_multiple_times(
    mc_with_fsoe_with_sra: tuple["MotionController", "FSoEMasterHandler"],
    timeout_for_data_sra: float,
) -> None:
    mc, handler = mc_with_fsoe_with_sra

    # Any fsoe error during the start/stop process
    # will fail the test because of error_handler

    for i in range(4):
        mc.fsoe.configure_pdos(start_pdos=True, start_master=True)
        mc.fsoe.wait_for_state_data(timeout=timeout_for_data_sra)
        assert handler.state == FSoEState.DATA
        time.sleep(1)
        assert handler.state == FSoEState.DATA
        mc.fsoe.stop_master(stop_pdos=True)


@pytest.mark.fsoe
@pytest.mark.parametrize("mc_instance", ["mc_state_data", "mc_state_data_with_sra"])
def test_safe_inputs_value(request: pytest.FixtureRequest, mc_instance: str) -> None:
    mc = request.getfixturevalue(mc_instance)
    value = mc.fsoe.get_safety_inputs_value()

    # Assume safe inputs are disconnected on the setup
    assert value == 0


@pytest.mark.fsoe
def test_safety_address(
    mc_with_fsoe: tuple["MotionController", "FSoEMasterHandler"], alias: str
) -> None:
    mc, _ = mc_with_fsoe

    master_handler = mc.fsoe._handlers[alias]

    mc.fsoe.set_safety_address(0x7453)
    # Setting the safety address has effects on the master
    assert master_handler._master_handler.master.session.slave_address.value == 0x7453

    # And on the slave
    assert mc.communication.get_register("FSOE_MANUF_SAFETY_ADDRESS") == 0x7453

    # The getter also works
    assert mc.fsoe.get_safety_address() == 0x7453


def mc_state_to_fsoe_master_state(state: FSoEState) -> Any:
    return {
        FSoEState.RESET: fsoe_master.StateReset,
        FSoEState.SESSION: fsoe_master.StateSession,
        FSoEState.CONNECTION: fsoe_master.StateConnection,
        FSoEState.PARAMETER: fsoe_master.StateParameter,
        FSoEState.DATA: fsoe_master.StateData,
    }[state]


@pytest.mark.fsoe
@pytest.mark.parametrize(
    "state_enum",
    [
        FSoEState.RESET,
        FSoEState.SESSION,
        FSoEState.CONNECTION,
        FSoEState.PARAMETER,
        FSoEState.DATA,
    ],
)
def test_get_master_state(
    mocker: "MockerFixture",
    mc_with_fsoe: tuple["MotionController", "FSoEMasterHandler"],
    state_enum: FSoEState,
) -> None:
    mc, _ = mc_with_fsoe

    # Master state is obtained as function
    # and not on the parametrize
    # to avoid depending on the optionally installed module
    # on pytest collection
    fsoe_master_state = mc_state_to_fsoe_master_state(state_enum)

    mocker.patch("fsoe_master.fsoe_master.MasterHandler.state", fsoe_master_state)

    assert mc.fsoe.get_fsoe_master_state() == state_enum


@pytest.mark.fsoe
def test_motor_enable(mc_state_data_with_sra: "MotionController") -> None:
    mc = mc_state_data_with_sra

    # Deactivate the SS1
    mc.fsoe.ss1_deactivate()
    # Deactivate the STO
    mc.fsoe.sto_deactivate()
    # Wait for the STO to be deactivated
    for _ in timeout_loop(
        timeout_sec=5, other=RuntimeError("Timeout waiting for STO deactivation")
    ):
        if not mc.fsoe.check_sto_active():
            break
    # Enable the motor
    mc.motion.motor_enable()
    # Disable the motor
    mc.motion.motor_disable()
    # Activate the SS1
    mc.fsoe.ss1_activate()
    # Activate the STO
    mc.fsoe.sto_activate()


@pytest.fixture
def pdo_thread_error_tracker(mc: "MotionController") -> Iterator[list[Exception]]:
    """Tracks errors in the PDO thread.

    Args:
        mc: Motion controller.

    Yields:
        List of exceptions captured from the PDO thread.
    """
    errors = []

    def error_callback(error: Exception) -> None:
        errors.append(error)

    mc.capture.pdo.subscribe_to_exceptions(error_callback)
    yield errors
    mc.capture.pdo.unsubscribe_to_exceptions(error_callback)


@pytest.mark.fsoe
def test_configure_pdos_without_starting_master(
    mocker: "MockerFixture",
) -> None:
    """Reject starting PDOs before the configured FSoE master handler is running."""
    mc = mocker.Mock()
    fsoe = FSoEMaster(mc)
    fsoe._handlers["servo"] = mocker.Mock(running=False)
    start_pdos = mc.capture.pdo.start_pdos

    with pytest.raises(RuntimeError, match="before all FSoE master handlers are running"):
        fsoe.configure_pdos(start_pdos=True, start_master=False)

    start_pdos.assert_not_called()


@pytest.mark.fsoe
def test_configure_pdos_with_running_master(mocker: "MockerFixture") -> None:
    """Allow PDO startup when the FSoE master handler is already running."""
    mc = mocker.Mock()
    mc.servo_net = {"servo": "network"}
    fsoe = FSoEMaster(mc)
    fsoe._handlers["servo"] = mocker.Mock(running=True)
    configure_pdo_maps = mocker.patch.object(fsoe, "_configure_and_set_pdo_maps_to_slaves")
    start_pdos = mc.capture.pdo.start_pdos

    fsoe.configure_pdos(start_pdos=True, start_master=False)

    configure_pdo_maps.assert_called_once_with()
    start_pdos.assert_called_once()
    assert start_pdos.call_args.kwargs["servo"] == "servo"


@pytest.mark.fsoe
def test_configure_pdos_starting_master(
    mc_with_fsoe_with_sra: tuple["MotionController", "FSoEMasterHandler"],
    timeout_for_data_sra: float,
    pdo_thread_error_tracker: list[Exception],
) -> None:
    """If master is started and PDOs are configured, data state should be reached."""
    mc, _ = mc_with_fsoe_with_sra

    assert len(pdo_thread_error_tracker) == 0
    mc.fsoe.configure_pdos(start_pdos=True, start_master=True)
    mc.fsoe.wait_for_state_data(timeout=timeout_for_data_sra)
    assert len(pdo_thread_error_tracker) == 0

    mc.fsoe.stop_master(stop_pdos=True)


@pytest.mark.fsoe
def test_start_master_without_configuring_pdos(
    mc_with_fsoe_with_sra: tuple["MotionController", "FSoEMasterHandler"], alias: str
) -> None:
    """Starting the master without configuring the PDOs should raise an error."""
    mc, _ = mc_with_fsoe_with_sra

    exceptions = []

    def exception_callback(exc):
        exceptions.append(exc)

    mc.capture.pdo.subscribe_to_exceptions(exception_callback)

    mc.fsoe.start_master(start_pdos=False)
    assert len(exceptions) == 0
    refresh_rate: float = 0.5
    mc.capture.pdo.start_pdos(refresh_rate=refresh_rate, servo=alias)
    time.sleep(2 * refresh_rate)
    assert len(exceptions) == 1
    assert "Please, check that the PDO maps are correctly configured" in str(exceptions[0])

    mc.fsoe.stop_master(stop_pdos=True)


@pytest.mark.fsoe
def test_start_master_if_master_already_running(
    mc_with_fsoe_with_sra: tuple["MotionController", "FSoEMasterHandler"],
) -> None:
    mc, _ = mc_with_fsoe_with_sra

    mc.fsoe.configure_pdos(start_pdos=True, start_master=True)
    with pytest.raises(RuntimeError, match="FSoE Master is already running."):
        mc.fsoe.start_master(start_pdos=False)

    mc.fsoe.stop_master(stop_pdos=True)


@pytest.mark.fsoe
def test_start_stop_master(
    mc_with_fsoe_with_sra: tuple["MotionController", "FSoEMasterHandler"],
    fsoe_states: list["FSoEState"],
    timeout_for_data_sra: float,
) -> None:
    mc, handler = mc_with_fsoe_with_sra

    assert handler.running is False
    mc.fsoe.configure_pdos(start_pdos=True, start_master=True)
    assert handler.running is True

    mc.fsoe.wait_for_state_data(timeout=timeout_for_data_sra)
    assert fsoe_states[-1] is FSoEState.DATA

    # Stop the master without stopping the PDOs,
    # handler stops but the PDO maps remain even if it unsubscribes
    mc.fsoe.stop_master(stop_pdos=False)
    assert handler.running is False
    time.sleep(0.1)
    assert fsoe_states[-1] is FSoEState.RESET

    # FSoE state cycle is done again after restarting the master
    n_states = len(fsoe_states)
    mc.fsoe.start_master(start_pdos=False)
    assert handler.running is True
    mc.fsoe.wait_for_state_data(timeout=timeout_for_data_sra)
    assert fsoe_states[-1] is FSoEState.DATA
    assert fsoe_states[n_states:] == [
        FSoEState.SESSION,
        FSoEState.CONNECTION,
        FSoEState.PARAMETER,
        FSoEState.DATA,
    ]

    mc.fsoe.stop_master(stop_pdos=True)
    assert handler.running is False
