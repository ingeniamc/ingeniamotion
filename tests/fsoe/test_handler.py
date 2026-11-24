import logging
import random
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from ingenialink.dictionary import DictionarySafetyModule
from ingenialink.ethercat.network import EthercatNetwork

from ingeniamotion.enums import FSoEState
from ingeniamotion.fsoe import FSOE_MASTER_INSTALLED, FSoEError, FSoEMaster
from tests.conftest import refresh_registers_for_test_rollback
from tests.fsoe.conftest import MockNetwork, MockServo
from tests.fsoe.utils.fsoe_emulation import FSoENetwork, FSoESlave

if FSOE_MASTER_INSTALLED:
    from ingeniamotion.fsoe_master.fsoe import FSoEApplicationParameter
    from ingeniamotion.fsoe_master.handler import FSoEMasterHandler
    from ingeniamotion.fsoe_master.safety_functions import SS1Function

if TYPE_CHECKING:
    from ingenialink.ethercat.servo import EthercatServo
    from pytest_mock import MockerFixture
    from summit_testing_framework.pytest_helpers.pytest_output_handler import PytestOutputHandler

    from ingeniamotion.motion_controller import MotionController


@pytest.mark.fsoe
@pytest.mark.parametrize("use_sra", [False, True])
def test_create_fsoe_master_handler_use_sra(mc: "MotionController", use_sra: bool) -> None:
    master = FSoEMaster(mc)
    handler = master.create_fsoe_master_handler(use_sra=use_sra)
    safety_module = handler._FSoEMasterHandler__get_safety_module()

    assert safety_module.uses_sra is use_sra
    if not use_sra:
        assert handler._sra_fsoe_application_parameter is None
    else:
        assert isinstance(handler._sra_fsoe_application_parameter, FSoEApplicationParameter)

    assert len(safety_module.application_parameters) > 1
    assert len(handler.safety_parameters) == len(safety_module.application_parameters)

    # If SRA is not used, all safety parameters are passed
    if not use_sra:
        assert len(handler._master_handler.master.application_parameters) == len(
            safety_module.application_parameters
        )
    # If SRA is used, a single parameter with the CRC value of all application parameters is passed
    else:
        assert len(handler._master_handler.master.application_parameters) == 1

    master._delete_master_handler()


@pytest.mark.fsoe
def test_set_configured_module_ident_1(
    servo: "EthercatServo",
    mocker: "MockerFixture",
    mc_with_fsoe_with_sra: tuple["MotionController", "FSoEMasterHandler"],
    caplog: "pytest.LogCaptureFixture",
) -> None:
    _, handler = mc_with_fsoe_with_sra
    with refresh_registers_for_test_rollback(servo, ["MDP_CONFIGURED_MODULE_1"]):

        def create_mock_safety_module(
            module_ident: int, uses_sra: bool = True, has_project_crc: bool = False
        ) -> DictionarySafetyModule:
            if has_project_crc:
                params = [
                    DictionarySafetyModule.ApplicationParameter(
                        uid=handler._FSoEMasterHandler__FSOE_SAFETY_PROJECT_CRC
                    )
                ]
            else:
                params = [DictionarySafetyModule.ApplicationParameter(uid="DUMMY_PARAM")]

            return DictionarySafetyModule(
                module_ident=module_ident,
                uses_sra=uses_sra,
                application_parameters=params,
            )

        # Do not write mocked values to the servo
        mocker.patch.object(handler._FSoEMasterHandler__servo, "write")
        mock_safety_modules = {
            1: create_mock_safety_module(module_ident=1, uses_sra=True, has_project_crc=True)
        }
        mocker.patch.object(
            handler._FSoEMasterHandler__servo.dictionary,
            "safety_modules",
            mock_safety_modules,
        )

        caplog.set_level(logging.WARNING)
        with pytest.raises(
            RuntimeError,
            match="Module ident value to write could not be retrieved.",
        ):
            handler._FSoEMasterHandler__set_configured_module_ident_1()
        expected_warning = (
            f"Safety module has the application parameter "
            f"{handler._FSoEMasterHandler__FSOE_SAFETY_PROJECT_CRC}, skipping it."
        )
        assert expected_warning in caplog.text

        # Use a proper safety module
        mock_safety_modules = {
            2: create_mock_safety_module(module_ident=2, uses_sra=True, has_project_crc=False)
        }
        mocker.patch.object(
            handler._FSoEMasterHandler__servo.dictionary,
            "safety_modules",
            mock_safety_modules,
        )
        result = handler._FSoEMasterHandler__set_configured_module_ident_1()
        assert result == mock_safety_modules[2]


@pytest.mark.fsoe
def test_fsoe_master_get_safety_parameters(
    mc_with_fsoe: tuple["MotionController", "FSoEMasterHandler"],
) -> None:
    _, handler = mc_with_fsoe

    assert len(handler.safety_parameters) != 0


@pytest.mark.fsoe
def test_create_fsoe_handler_from_invalid_pdo_maps(
    caplog: "pytest.LogCaptureFixture",
    fsoe_error_monitor: Callable[[FSoEError], None],
    sample_safe_ph2_xdfv3_dictionary: str,
) -> None:
    mock_servo = MockServo(sample_safe_ph2_xdfv3_dictionary)
    mock_servo.write("ETG_COMMS_RPDO_MAP256_6", 0x123456)  # Invalid pdo map value

    caplog.set_level(logging.ERROR)
    try:
        handler = FSoEMasterHandler(
            servo=mock_servo,
            net=MockNetwork(),
            use_sra=True,
            report_error_callback=fsoe_error_monitor,
        )

        # An error has been logged
        logger_error = caplog.records[-1]
        assert logger_error.levelno == logging.ERROR
        assert (
            logger_error.message
            == "Error creating FSoE Process Image from RPDO and TPDO on the drive. "
            "Falling back to a default map."
        )

        # And the default minimal map is used
        assert len(handler.process_image.inputs) == 1
        assert len(handler.process_image.outputs) == 1
        assert handler.process_image.outputs[0].item.name == "FSOE_STO"
    finally:
        handler.delete()


@pytest.mark.fsoe
def test_ss1_activate_deactivate_with_two_ss1_instances(
    sample_safe_ph2_xdfv3_two_instances_dictionary: str,
) -> None:
    """Check that two SS1 instances are detected and can be activated and deactivated."""
    mock_servo = MockServo(sample_safe_ph2_xdfv3_two_instances_dictionary)
    handler = FSoEMasterHandler(
        servo=mock_servo,
        net=MockNetwork(),
        use_sra=False,
        report_error_callback=lambda _: None,
    )
    try:
        ss1_functions = handler.safety_functions_by_type()[SS1Function]
        assert [func.n_instance for func in ss1_functions] == [1, 2]

        handler.ss1_activate()
        handler.ss1_deactivate()
    finally:
        handler.delete()


@pytest.mark.fsoe
def test_ss1_function_returns_selected_instance(
    sample_safe_ph2_xdfv3_two_instances_dictionary: str,
) -> None:
    """Check that ss1_function returns the requested SS1 instance."""
    mock_servo = MockServo(sample_safe_ph2_xdfv3_two_instances_dictionary)
    handler = FSoEMasterHandler(
        servo=mock_servo,
        net=MockNetwork(),
        use_sra=False,
        report_error_callback=lambda _: None,
    )
    try:
        ss1_1, ss1_2 = handler.get_function_instances(SS1Function)

        assert handler.ss1_function() is ss1_1
        assert handler.ss1_function(instance=1) is ss1_1
        assert handler.ss1_function(instance=2) is ss1_2

        with pytest.raises(IndexError):
            handler.ss1_function(instance=3)
        with pytest.raises(IndexError):
            handler.ss1_function(instance=0)
    finally:
        handler.delete()


@pytest.mark.fsoe
def test_ss1_activate_deactivate_targets_selected_instance(
    sample_safe_ph2_xdfv3_two_instances_dictionary: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Check that the instance argument of ss1_activate/ss1_deactivate targets one instance.

    The command values written to the drive are recorded instead of read back, since
    writes to the command items are only applied during an active FSoE cycle.
    """

    class CommandRecorder:
        def __init__(self, written: list[bool]) -> None:
            self._written = written

        def set(self, value: bool) -> None:
            self._written.append(value)

    mock_servo = MockServo(sample_safe_ph2_xdfv3_two_instances_dictionary)
    handler = FSoEMasterHandler(
        servo=mock_servo,
        net=MockNetwork(),
        use_sra=False,
        report_error_callback=lambda _: None,
    )
    try:
        ss1_1, ss1_2 = handler.get_function_instances(SS1Function)
        written_1: list[bool] = []
        written_2: list[bool] = []
        monkeypatch.setattr(ss1_1, "command", CommandRecorder(written_1))
        monkeypatch.setattr(ss1_2, "command", CommandRecorder(written_2))

        # Command True means deactivated.
        handler.ss1_deactivate(instance=1)
        assert written_1 == [True]
        assert written_2 == []

        handler.ss1_activate(instance=2)
        assert written_1 == [True]
        assert written_2 == [False]

        handler.ss1_deactivate(instance=2)
        assert written_1 == [True]
        assert written_2 == [False, True]

        handler.ss1_activate(instance=1)
        assert written_1 == [True, False]
        assert written_2 == [False, True]
    finally:
        handler.delete()


@pytest.mark.fsoe
def test_ss1_deactivate_missing_instance_does_not_touch_fail_safe(
    sample_safe_ph2_xdfv3_two_instances_dictionary: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Check that ss1_deactivate raises for a missing instance before changing fail-safe."""
    mock_servo = MockServo(sample_safe_ph2_xdfv3_two_instances_dictionary)
    handler = FSoEMasterHandler(
        servo=mock_servo,
        net=MockNetwork(),
        use_sra=False,
        report_error_callback=lambda _: None,
    )
    try:
        calls: list[bool] = []
        monkeypatch.setattr(handler, "set_fail_safe", lambda value: calls.append(value))

        with pytest.raises(IndexError):
            handler.ss1_deactivate(instance=3)
        assert calls == []
    finally:
        handler.delete()


@pytest.mark.fsoe
def test_activation_checks_with_two_instances(
    sample_safe_ph2_xdfv3_two_instances_dictionary: str,
) -> None:
    """Check that activation and active state queries work on every safety function."""
    mock_servo = MockServo(sample_safe_ph2_xdfv3_two_instances_dictionary)
    handler = FSoEMasterHandler(
        servo=mock_servo,
        net=MockNetwork(),
        use_sra=False,
        report_error_callback=lambda _: None,
    )
    try:
        for safety_function in handler.safety_functions:
            # No assertions on the results: the test only checks that the calls do not raise.
            safety_function.activated_by()
            safety_function.is_active()
    finally:
        handler.delete()


@pytest.mark.fsoe
def test_constructor_set_slave_address(
    fsoe_error_monitor: Callable[[FSoEError], None], sample_safe_ph1_xdfv3_dictionary: str
) -> None:
    mock_servo = MockServo(sample_safe_ph1_xdfv3_dictionary)
    try:
        handler = FSoEMasterHandler(
            servo=mock_servo,
            net=MockNetwork(),
            use_sra=True,
            slave_address=0x7412,
            report_error_callback=fsoe_error_monitor,
        )

        assert mock_servo.read(FSoEMasterHandler.FSOE_MANUF_SAFETY_ADDRESS) == 0x7412
        assert handler._master_handler.get_slave_address() == 0x7412
    finally:
        handler.delete()


@pytest.mark.fsoe
def test_constructor_inherit_slave_address(
    fsoe_error_monitor: Callable[[FSoEError], None], sample_safe_ph1_xdfv3_dictionary: str
) -> None:
    mock_servo = MockServo(sample_safe_ph1_xdfv3_dictionary)
    try:
        # Set the slave address in the servo
        mock_servo.write(FSoEMasterHandler.FSOE_MANUF_SAFETY_ADDRESS, 0x4986)

        handler = FSoEMasterHandler(
            servo=mock_servo,
            net=MockNetwork(),
            use_sra=True,
            report_error_callback=fsoe_error_monitor,
        )

        assert mock_servo.read(FSoEMasterHandler.FSOE_MANUF_SAFETY_ADDRESS) == 0x4986
    finally:
        handler.delete()


@pytest.mark.fsoe
def test_constructor_set_connection_id(
    fsoe_error_monitor: Callable[[FSoEError], None], sample_safe_ph1_xdfv3_dictionary: str
) -> None:
    mock_servo = MockServo(sample_safe_ph1_xdfv3_dictionary)
    try:
        handler = FSoEMasterHandler(
            servo=mock_servo,
            net=MockNetwork(),
            use_sra=True,
            connection_id=0x3742,
            report_error_callback=fsoe_error_monitor,
        )
        assert handler._master_handler.master.session.connection_id.value == 0x3742
    finally:
        handler.delete()


@pytest.mark.fsoe
def test_constructor_random_connection_id(
    fsoe_error_monitor: Callable[[FSoEError], None], sample_safe_ph1_xdfv3_dictionary: str
) -> None:
    mock_servo = MockServo(sample_safe_ph1_xdfv3_dictionary)

    random.seed(0x1234)
    try:
        handler = FSoEMasterHandler(
            servo=mock_servo,
            net=MockNetwork(),
            use_sra=True,
            report_error_callback=fsoe_error_monitor,
        )
        assert handler._master_handler.master.session.connection_id.value == 0xED9A
    finally:
        handler.delete()


@pytest.mark.fsoe
def test_pass_through_states(
    mc_state_data: "MotionController",  # ruff: ignore[unused-function-argument]
    fsoe_states: list["FSoEState"],
) -> None:
    assert fsoe_states == [
        FSoEState.SESSION,
        FSoEState.CONNECTION,
        FSoEState.PARAMETER,
        FSoEState.DATA,
    ]


@pytest.mark.fsoe
def test_pass_through_states_sra(
    mc_state_data_with_sra: "MotionController",  # ruff: ignore[unused-function-argument]
    fsoe_states: list["FSoEState"],
) -> None:
    assert fsoe_states == [
        FSoEState.SESSION,
        FSoEState.CONNECTION,
        FSoEState.PARAMETER,
        FSoEState.DATA,
    ]


@pytest.mark.fsoe
def test_handler_is_stopped_if_error_in_pdo_thread(
    mc_with_fsoe_with_sra: tuple["MotionController", "FSoEMasterHandler"],
    timeout_for_data_sra: float,
    fsoe_states: list["FSoEState"],
    mocker: "MockerFixture",
) -> None:
    def mock_send_receive_processdata(*args, **kwargs):
        raise RuntimeError("Test error in PDO thread")

    mc, handler = mc_with_fsoe_with_sra

    mc.fsoe.configure_pdos(start_pdos=True, start_master=True)

    # Wait for the master to reach the Data state
    mc.fsoe.wait_for_state_data(timeout=timeout_for_data_sra)
    assert fsoe_states[-1] == FSoEState.DATA
    assert handler.running is True

    # Force an error in data state and verify that the handler is stopped
    mocker.patch.object(
        EthercatNetwork,
        "send_receive_processdata",
        side_effect=mock_send_receive_processdata,
    )
    time.sleep(1.0)
    assert handler.running is False
    assert fsoe_states[-1] == FSoEState.RESET


@pytest.mark.fsoe
def test_mock_slave_drives_real_handshake_to_data_state(
    sample_safe_ph1_xdfv3_dictionary: str,
) -> None:
    errors: list[tuple[str, str]] = []
    mock_servo = MockServo(sample_safe_ph1_xdfv3_dictionary)
    handler = FSoEMasterHandler(
        servo=mock_servo,
        net=MockNetwork(),
        use_sra=True,
        report_error_callback=lambda name, err: errors.append((name, err)),
    )
    try:
        handler.start()
        FSoENetwork(handler, FSoESlave()).exchange_to_data()

        assert handler.state == FSoEState.DATA
        assert errors == []
    finally:
        handler.delete()


@pytest.fixture
def fsoe_trace_path(test_output_handler: "PytestOutputHandler") -> Path:
    """Location of the FSoE exchange trace inside the test output directory.

    Returns:
        Path to the exchange trace log file.
    """
    return test_output_handler.tests_output_dir / "fsoe_startup_sequence.log"


@pytest.mark.fsoe
def test_master_ignores_stale_reply_after_master_replacement(
    fsoe_trace_path: Path,
    sample_safe_ph1_xdfv3_dictionary: str,
) -> None:
    # One physical slave, one master instance connecting to it after another -
    # e.g. Motionlab switching between two FSoE master configurations against
    # the same drive - not two independent slaves.
    mock_servo = MockServo(sample_safe_ph1_xdfv3_dictionary)
    mock_network = MockNetwork()

    errors_a: list[tuple[str, str]] = []

    def report_error_a(name: str, error: str) -> None:
        errors_a.append((name, error))
        network.trace("HANDLER_A_ERROR", f"{name}: {error}")

    handler_a = FSoEMasterHandler(
        servo=mock_servo,
        net=mock_network,
        use_sra=True,
        report_error_callback=report_error_a,
    )
    network = FSoENetwork(handler_a, FSoESlave(), trace_path=fsoe_trace_path)
    network.trace("TEST", "handler_a startup")
    try:
        # handler_a completes a real startup and exchanges one live DATA
        # packet, leaving that packet in the physical slave's PDO buffer.
        handler_a.start()
        network.exchange_to_data()
        assert handler_a.state == FSoEState.DATA
        network.exchange_one_round()  # DATA -> last live data reply
        network.trace(
            "STOP",
            f"request_before_stop={handler_a.safety_master_pdu_map.get_item_bytes().hex(' ')}, "
            f"state={handler_a.state.name}",
        )
        handler_a.stop()
        network.trace(
            "STOP",
            f"request_after_stop={handler_a.safety_master_pdu_map.get_item_bytes().hex(' ')}, "
            f"state={handler_a.state.name}",
        )
        assert errors_a == []
    finally:
        handler_a.stop()
        handler_a.delete()

    # handler_a has fully disconnected from the slave. A second, independent
    # master instance now takes over the SAME slave (never power-cycled),
    # which still has handler_a's last DATA reply as its last output.
    errors_b: list[tuple[str, str]] = []

    def report_error_b(name: str, error: str) -> None:
        errors_b.append((name, error))
        network.trace("HANDLER_B_ERROR", f"{name}: {error}")

    handler_b = FSoEMasterHandler(
        servo=mock_servo,
        net=mock_network,
        use_sra=True,
        report_error_callback=report_error_b,
    )
    try:
        network.replace_master(handler_b)
        network.trace("TEST", "handler_b startup on the same slave")
        handler_b.start()
        # The stale incoming DATA packet is delivered before B processes its
        # Reset, while the outgoing master request is independently replaced
        # with a fresh Reset on the next cycle.
        network.exchange_one_round()  # Reset -> stale DATA reply
        assert handler_b.state == FSoEState.RESET
        assert errors_b == []

        network.exchange_one_round()  # Reset -> fresh Reset reply
        assert handler_b.state == FSoEState.SESSION

        # The stale incoming DATA packet is delivered again while the master
        # is in SESSION. The master still reacts to it internally (it isn't
        # withheld), but the resulting error is recognized as caused by a
        # repeated slave reply and is not reported to the user.
        network.exchange_one_round()  # Session -> stale DATA reply
        assert errors_b == []
        assert handler_b.state == FSoEState.RESET
    finally:
        handler_b.delete()
        network.close()


@pytest.mark.fsoe
def test_safety_pdo_map_subscription(
    mc_with_fsoe_with_sra: tuple["MotionController", "FSoEMasterHandler"],
    timeout_for_data_sra: float,
    servo: "EthercatServo",
) -> None:
    mc, handler = mc_with_fsoe_with_sra

    # Handler not subscribed if PDO maps are not set and no PDO map is mapped
    assert not handler._FSoEMasterHandler__is_subscribed_to_process_data_events
    assert servo._rpdo_maps == {}
    assert servo._tpdo_maps == {}

    # Handler is subscribed after configuring the PDO maps
    # PDO maps are set but not yet started
    mc.fsoe.configure_pdos(start_pdos=False)
    assert handler._FSoEMasterHandler__is_subscribed_to_process_data_events
    assert servo._rpdo_maps == {
        handler.safety_master_pdu_map.map_register_index: handler.safety_master_pdu_map
    }
    assert servo._tpdo_maps == {
        handler.safety_slave_pdu_map.map_register_index: handler.safety_slave_pdu_map
    }

    mc.fsoe.start_master()
    mc.capture.pdo.start_pdos()
    mc.fsoe.wait_for_state_data(timeout=timeout_for_data_sra)

    # Handler remains subscribed while in Data state
    assert handler._FSoEMasterHandler__is_subscribed_to_process_data_events

    # Stop the master, handler unsubscribes but the PDO maps remain
    mc.fsoe.stop_master(stop_pdos=False)
    assert not handler._FSoEMasterHandler__is_subscribed_to_process_data_events
    assert servo._rpdo_maps == {
        handler.safety_master_pdu_map.map_register_index: handler.safety_master_pdu_map
    }
    assert servo._tpdo_maps == {
        handler.safety_slave_pdu_map.map_register_index: handler.safety_slave_pdu_map
    }

    mc.capture.pdo.stop_pdos()
