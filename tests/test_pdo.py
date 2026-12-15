import random
import re
import threading
import time
from collections import defaultdict
from functools import partial
from typing import TYPE_CHECKING

import pytest
from ingenialink.ethercat.network import EthercatNetwork
from ingenialink.ethercat.servo import EthercatServo
from ingenialink.ethercat.slave_group import EthercatSlaveGroup
from ingenialink.exceptions import ILWrongWorkingCountError
from ingenialink.network import Network
from ingenialink.pdo import RPDOMap, RPDOMapItem, TPDOMap, TPDOMapItem
from ingenialink.pdo_network_manager import PDONetworkManager as ILPDONetworkManager
from packaging import version
from summit_testing_framework.setups.descriptors import EthercatMultiSlaveSetup

from ingeniamotion.enums import CommunicationType, OperationMode
from ingeniamotion.exceptions import IMError
from ingeniamotion.metaclass import DEFAULT_AXIS
from ingeniamotion.motion_controller import MotionController
from ingeniamotion.pdo import PDONetworksTracker
from tests.conftest import refresh_registers_for_test_rollback
from tests.fsoe.conftest import MockServo

if TYPE_CHECKING:
    from ingenialink import Servo


@pytest.mark.soem
def test_create_rpdo_item(mc: "MotionController", alias: str) -> None:
    position_set_point_initial_value = 100
    position_set_point = mc.capture.pdo.create_pdo_item(
        "CL_POS_SET_POINT_VALUE",
        servo=alias,
        value=position_set_point_initial_value,
        axis=DEFAULT_AXIS,
    )
    assert isinstance(position_set_point, RPDOMapItem)
    assert position_set_point.value == position_set_point_initial_value


@pytest.mark.soem
def test_create_tpdo_item(mc: "MotionController", alias: str) -> None:
    actual_position = mc.capture.pdo.create_pdo_item(
        "CL_POS_FBK_VALUE", servo=alias, axis=DEFAULT_AXIS
    )
    assert isinstance(actual_position, TPDOMapItem)


@pytest.mark.soem
def test_create_rpdo_item_no_initial_value(mc: "MotionController", alias: str) -> None:
    with pytest.raises(AttributeError):
        mc.capture.pdo.create_pdo_item("CL_POS_SET_POINT_VALUE", servo=alias, axis=DEFAULT_AXIS)


@pytest.mark.soem
def test_create_empty_rpdo_map(mc: "MotionController") -> None:
    rpdo_map = mc.capture.pdo.create_empty_rpdo_map()
    assert isinstance(rpdo_map, RPDOMap)
    assert len(rpdo_map.items) == 0


@pytest.mark.soem
def test_create_empty_tpdo_map(mc: "MotionController") -> None:
    tpdo_map = mc.capture.pdo.create_empty_tpdo_map()
    assert isinstance(tpdo_map, TPDOMap)
    assert len(tpdo_map.items) == 0


@pytest.mark.soem
def test_create_pdo_maps_single_item(mc: "MotionController", alias: str) -> None:
    position_set_point = mc.capture.pdo.create_pdo_item(
        "CL_POS_SET_POINT_VALUE", servo=alias, value=0, axis=DEFAULT_AXIS
    )
    actual_position = mc.capture.pdo.create_pdo_item(
        "CL_POS_FBK_VALUE", servo=alias, axis=DEFAULT_AXIS
    )
    rpdo_map, tpdo_map = mc.capture.pdo.create_pdo_maps(position_set_point, actual_position)
    assert isinstance(rpdo_map, RPDOMap)
    assert len(rpdo_map.items) == 1
    assert position_set_point in rpdo_map.items
    assert isinstance(tpdo_map, TPDOMap)
    assert len(tpdo_map.items) == 1
    assert actual_position in tpdo_map.items


@pytest.mark.soem
def test_create_pdo_maps_list_items(mc: "MotionController", alias: str) -> None:
    rpdo_regs = ["CL_POS_SET_POINT_VALUE", "CL_VEL_SET_POINT_VALUE"]
    tpdo_regs = ["CL_POS_FBK_VALUE", "CL_VEL_FBK_VALUE"]
    rpdo_items = [
        mc.capture.pdo.create_pdo_item(rpdo_reg, servo=alias, value=0, axis=DEFAULT_AXIS)
        for rpdo_reg in rpdo_regs
    ]
    tpdo_items = [
        mc.capture.pdo.create_pdo_item(tpdo_reg, servo=alias, axis=DEFAULT_AXIS)
        for tpdo_reg in tpdo_regs
    ]
    rpdo_map, tpdo_map = mc.capture.pdo.create_pdo_maps(rpdo_items, tpdo_items)
    assert isinstance(rpdo_map, RPDOMap)
    assert len(rpdo_map.items) == len(rpdo_items)
    assert isinstance(tpdo_map, TPDOMap)
    assert len(tpdo_map.items) == len(tpdo_items)


@pytest.mark.soem
@pytest.mark.parametrize(
    "rpdo_maps, tpdo_maps",
    [
        [["rpdo", "rpdo"], ["rpdo", "tpdo"]],
        [["rpdo", "tpdo"], ["tpdo", "tpdo"]],
    ],
)
def test_set_pdo_maps_to_slave_exception(
    mc: "MotionController", alias: str, rpdo_maps: list[str], tpdo_maps: list[str]
) -> None:
    rx_maps = []
    tx_maps = []
    for map_type in rpdo_maps:
        pdo_map = (
            mc.capture.pdo.create_empty_rpdo_map()
            if map_type == "rpdo"
            else mc.capture.pdo.create_empty_tpdo_map()
        )
        rx_maps.append(pdo_map)
    for map_type in tpdo_maps:
        pdo_map = (
            mc.capture.pdo.create_empty_rpdo_map()
            if map_type == "rpdo"
            else mc.capture.pdo.create_empty_tpdo_map()
        )
        tx_maps.append(pdo_map)
    with pytest.raises(ValueError):
        mc.capture.pdo.set_pdo_maps_to_slave(rx_maps, tx_maps, servo=alias)


@pytest.mark.soem
def test_pdos_min_refresh_rate(mc: "MotionController", alias: str) -> None:
    refresh_rate = 0.0001
    with pytest.raises(ValueError, match="The minimum PDO refresh rate is 0.001 seconds"):
        mc.capture.pdo.start_pdos(refresh_rate=refresh_rate, servo=alias)


@pytest.mark.soem
def test_pdos_watchdog_exception_auto(mc: "MotionController", alias: str) -> None:
    exceptions = []

    def exception_callback(exc):
        exceptions.append(exc)

    refresh_rate = 3.5
    mc.capture.pdo.subscribe_to_exceptions(exception_callback, servo=alias)
    mc.capture.pdo.start_pdos(refresh_rate=refresh_rate, servo=alias)
    time.sleep(1)
    mc.capture.pdo.unsubscribe_to_exceptions(exception_callback, servo=alias)
    assert len(exceptions) > 0
    exception = exceptions[0]
    assert str(exception) == "The sampling time is too high. The max sampling time is 3.27675 s."


@pytest.mark.soem
def test_pdos_watchdog_exception_manual(mc: "MotionController", alias: str) -> None:
    exceptions = []

    def exception_callback(exc):
        exceptions.append(exc)

    watchdog_timeout = 7
    mc.capture.pdo.subscribe_to_exceptions(exception_callback, servo=alias)
    mc.capture.pdo.start_pdos(watchdog_timeout=watchdog_timeout, servo=alias)
    time.sleep(1)
    mc.capture.pdo.unsubscribe_to_exceptions(exception_callback, servo=alias)
    assert len(exceptions) == 1
    assert (
        str(exceptions[0])
        == "The watchdog timeout is too high. The max watchdog timeout is 6.5535 s."
    )


@pytest.mark.soem_multislave
def test_start_pdos(  # ruff: ignore[complex-structure]
    mc: "MotionController", alias: list[str]
) -> None:
    rpdo_values = {}
    tpdo_values = {}
    pdo_map_items = {}
    initial_operation_modes = {}
    for a in alias:
        rpdo_map = mc.capture.pdo.create_empty_rpdo_map()
        tpdo_map = mc.capture.pdo.create_empty_tpdo_map()
        initial_operation_mode = mc.motion.get_operation_mode(servo=a)
        operation_mode = mc.capture.pdo.create_pdo_item(
            "DRV_OP_CMD", servo=a, value=initial_operation_mode.value, axis=DEFAULT_AXIS
        )
        actual_position = mc.capture.pdo.create_pdo_item(
            "CL_POS_FBK_VALUE", servo=a, axis=DEFAULT_AXIS
        )
        rpdo_map.add_item(operation_mode)
        tpdo_map.add_item(actual_position)
        mc.capture.pdo.set_pdo_maps_to_slave(rpdo_map, tpdo_map, servo=a)
        pdo_map_items[a] = (operation_mode, actual_position)
        random_op_mode = random.choice([
            op_mode for op_mode in OperationMode if op_mode != initial_operation_mode
        ])
        initial_operation_modes[a] = initial_operation_mode
        rpdo_values[a] = random_op_mode

    def send_callback():
        for a in alias:
            rpdo_map_item, _ = pdo_map_items[a]
            rpdo_map_item.value = rpdo_values[a].value

    def receive_callback():
        for a in alias:
            _, tpdo_map_item = pdo_map_items[a]
            tpdo_values[a] = tpdo_map_item.value

    exceptions: dict[str, list[Exception]] = defaultdict(list)

    def exception_callback(servo, exc):
        nonlocal exceptions
        exceptions[servo].append(exc)

    # Activate the PDOs
    refresh_rate = 0.5
    for idx, a in enumerate(alias):
        mc.capture.pdo.subscribe_to_send_process_data(send_callback, servo=a)
        mc.capture.pdo.subscribe_to_receive_process_data(receive_callback, servo=a)
        mc.capture.pdo.subscribe_to_exceptions(partial(exception_callback, servo=a), servo=a)
        # It will start the PDOs for the first servo, they share the same configuration so the
        # second time it will just log a warning
        if idx == 0:
            assert not mc.capture.pdo.is_active(servo=a)
        else:
            assert mc.capture.pdo.is_active(servo=a)
        mc.capture.pdo.start_pdos(refresh_rate=refresh_rate, servo=a)
        assert mc.capture.pdo.is_active(servo=a)

    # Stop the PDOs
    time.sleep(2 * refresh_rate)
    mc.capture.pdo.stop_pdos(servo=alias[0])
    for a in alias:
        assert not mc.capture.pdo.is_active(servo=a)
    # PDOs can only be stopped one time, if it is attempted a second time, it will raise an error
    # since both servos are in the same network
    net_alias = mc.servo_net[alias[1]]
    expected_msg = f"PDOs are not active yet for network '{re.escape(net_alias)}'."
    with pytest.raises(IMError, match=expected_msg):
        mc.capture.pdo.stop_pdos(servo=alias[1])
    for a in alias:
        assert not mc.capture.pdo.is_active(servo=a)
        assert len(exceptions[a]) == 0  # Deactivate without exceptions

        # Check that RPDO are being sent
        assert rpdo_values[a] == mc.motion.get_operation_mode(servo=a)
        # Check that TPDO are being received
        assert pytest.approx(tpdo_values[a], abs=2) == mc.motion.get_actual_position(servo=a)
        # Restore the initial operation mode
        mc.motion.set_operation_mode(initial_operation_modes[a], servo=a)
        mc.capture.pdo.clear_pdo_mapping(a)


@pytest.mark.soem_multislave
def test_start_pdos_selected_servo_on_multislave_rack(
    mc: "MotionController",
    net: EthercatNetwork,
    servo: list,
    alias: list[str],
    setup_descriptor: "EthercatMultiSlaveSetup",
) -> None:
    """Test starting PDOs for a selected servo on a multi-slave EtherCAT rack."""
    if not isinstance(setup_descriptor, EthercatMultiSlaveSetup):
        pytest.skip("Requires an EthercatMultiSlaveSetup instance.")

    selector_alias = alias[1]
    selected_alias = alias[0]
    selected_servo, unselected_servo = servo[0], servo[1]
    unselected_slave_state = unselected_servo.slave.state
    initial_operation_mode = selected_servo.read("DRV_OP_CMD")
    target_operation_mode = random.choice([
        mode for mode in [0x00, 0x02, 0x03, 0x04] if mode != initial_operation_mode
    ])
    rpdo_map = mc.capture.pdo.create_empty_rpdo_map()
    tpdo_map = mc.capture.pdo.create_empty_tpdo_map()
    operation_mode_item = mc.capture.pdo.create_pdo_item(
        "DRV_OP_CMD", servo=selected_alias, value=target_operation_mode
    )
    actual_position_item = mc.capture.pdo.create_pdo_item("CL_POS_FBK_VALUE", servo=selected_alias)
    rpdo_map.add_item(operation_mode_item)
    tpdo_map.add_item(actual_position_item)
    mc.capture.pdo.set_pdo_maps_to_slave(rpdo_map, tpdo_map, servo=selected_alias)

    network_alias = mc.servo_net[selected_alias]
    try:
        mc.capture.pdo.start_pdos(servo=selector_alias, servos={selected_alias}, refresh_rate=0.5)
        time.sleep(2 * 0.5)

        assert mc.capture.pdo.is_active(servo=selected_alias)
        assert mc.capture.pdo.is_active(servo=selector_alias)
        assert selected_servo.read("DRV_OP_CMD") == target_operation_mode
        assert pytest.approx(actual_position_item.value, abs=2) == selected_servo.read(
            "CL_POS_FBK_VALUE"
        )
        net._ecat_master.read_state()
        assert selected_servo.slave.group == 1
        assert unselected_servo.slave.group == 0
        assert unselected_servo.slave.state == unselected_slave_state
        assert net._ecat_master.get_expected_wkc(group=1) > 0
    finally:
        if mc.capture.pdo.is_active(net_alias=network_alias):
            mc.capture.pdo.stop_pdos(servo=selector_alias)
        mc.capture.pdo.clear_pdo_mapping(selected_alias)


@pytest.mark.soem
def test_stop_pdos_exception(mc: "MotionController", alias: str) -> None:
    net_alias = mc.servo_net[alias]
    with pytest.raises(
        IMError, match=f"PDOs are not active yet for network '{re.escape(net_alias)}'."
    ):
        mc.capture.pdo.stop_pdos(servo=alias)


@pytest.mark.soem
def test_start_pdos_not_implemented_exception(mc: "MotionController") -> None:
    with pytest.raises(NotImplementedError):
        mc.capture.pdo.start_pdos(CommunicationType.Canopen)


@pytest.mark.virtual
def test_start_pdos_no_network() -> None:
    mc = MotionController()
    with pytest.raises(
        ValueError, match="No network created. Please create a network before starting PDOs."
    ):
        mc.capture.pdo.start_pdos()


@pytest.mark.virtual
def test_start_pdos_wrong_network_type_exception(mc: "MotionController", alias: str) -> None:
    """Error is raised if the servo to start the PDOs is not connected to an EtherCAT network."""
    with pytest.raises(ValueError):
        mc.capture.pdo.start_pdos(servo=alias)


@pytest.mark.soem
def test_start_pdos_for_multiple_networks(
    mocker, mc: "MotionController", sample_safe_ph1_xdfv3_dictionary: str
) -> None:
    mc.register_network(alias="ifname1", network=EthercatNetwork("ifname1"))
    mc.register_network(alias="ifname2", network=EthercatNetwork("ifname2"))
    mc.create_motion_node(
        alias="servo1",
        servo=MockServo(dictionary_path=sample_safe_ph1_xdfv3_dictionary),
        network=mc.net["ifname1"],
    )
    mc.create_motion_node(
        alias="servo2",
        servo=MockServo(dictionary_path=sample_safe_ph1_xdfv3_dictionary),
        network=mc.net["ifname2"],
    )
    mocker.patch.object(EthercatNetwork, "activate_pdos")

    nets_tracker = mc.capture.pdo._PDONetworkManager__net_tracker

    assert not len(nets_tracker._PDONetworksTracker__networks)
    mc.capture.pdo.start_pdos(servo="servo1")
    assert len(nets_tracker._PDONetworksTracker__networks) == 1
    assert "ifname1" in nets_tracker._PDONetworksTracker__networks

    mc.capture.pdo.start_pdos(servo="servo2")
    assert len(nets_tracker._PDONetworksTracker__networks) == 2
    assert "ifname2" in nets_tracker._PDONetworksTracker__networks


@pytest.mark.soem
def test_start_pdos_for_multiple_servos_in_same_network(
    mocker, mc: "MotionController", caplog, sample_safe_ph1_xdfv3_dictionary: str
) -> None:
    def _get_log_warnings():
        return [record for record in caplog.records if record.levelname == "WARNING"]

    mc.register_network(
        alias="ifname1",
        network=EthercatNetwork("ifname1"),
    )
    mc.create_motion_node(
        alias="servo1",
        servo=MockServo(dictionary_path=sample_safe_ph1_xdfv3_dictionary),
        network=mc.net["ifname1"],
    )
    mc.create_motion_node(
        alias="servo2",
        servo=MockServo(dictionary_path=sample_safe_ph1_xdfv3_dictionary),
        network=mc.net["ifname1"],
    )

    mocker.patch.object(EthercatNetwork, "activate_pdos")

    nets_tracker = mc.capture.pdo._PDONetworkManager__net_tracker
    assert not len(nets_tracker._PDONetworksTracker__networks)
    mc.capture.pdo.start_pdos(servo="servo1")
    assert len(nets_tracker._PDONetworksTracker__networks) == 1
    assert "ifname1" in nets_tracker._PDONetworksTracker__networks
    assert len(_get_log_warnings()) == 0

    mc.capture.pdo.start_pdos(servo="servo2")
    assert len(nets_tracker._PDONetworksTracker__networks) == 1
    warnings = _get_log_warnings()
    assert len(warnings) == 1
    assert "PDOs are already active for this network." in warnings[0].message


@pytest.mark.virtual
def test_start_pdos_selects_aliases_and_subscribes_selected_callbacks(
    mocker,
) -> None:
    """Test that start_pdos selects the correct aliases and subscribes the selected callbacks."""
    mc = MotionController()
    network = mocker.MagicMock(spec=EthercatNetwork)
    mc.register_network(alias="ifname1", network=network)

    selector_servo = mocker.MagicMock(spec=EthercatServo)
    selector_servo.disconnect_event = mocker.Mock()
    selected_servo = mocker.MagicMock(spec=EthercatServo)
    selected_servo.disconnect_event = mocker.Mock()
    selector_servo.slave_id = 1
    selected_servo.slave_id = 2
    mc.create_motion_node("selector", selector_servo, network)
    mc.create_motion_node("selected", selected_servo, network)

    activate_mock = mocker.patch.object(network, "activate_pdos")
    send_subscription_mock = mocker.patch.object(
        network.pdo_manager, "subscribe_to_send_process_data"
    )
    receive_subscription_mock = mocker.patch.object(
        network.pdo_manager, "subscribe_to_receive_process_data"
    )
    exception_subscription_mock = mocker.patch.object(
        network.pdo_manager, "subscribe_to_exceptions"
    )
    selector_callback = mocker.Mock()
    selected_callback = mocker.Mock()
    selected_receive_callback = mocker.Mock()
    selected_exception_callback = mocker.Mock()
    mc.capture.pdo.subscribe_to_send_process_data(selector_callback, servo="selector")
    mc.capture.pdo.subscribe_to_send_process_data(selected_callback, servo="selected")
    mc.capture.pdo.subscribe_to_receive_process_data(selected_receive_callback, servo="selected")
    mc.capture.pdo.subscribe_to_exceptions(selected_exception_callback, servo="selected")

    mc.capture.pdo.start_pdos(servo="selector", servos={"selected"}, refresh_rate=0.5)

    activate_mock.assert_called_once_with(
        refresh_rate=0.5,
        watchdog_timeout=None,
        group=EthercatSlaveGroup([selected_servo]),
    )
    send_subscription_mock.assert_called_once_with(selected_callback)
    receive_subscription_mock.assert_called_once_with(selected_receive_callback)
    exception_subscription_mock.assert_called_once_with(selected_exception_callback)
    with pytest.raises(IMError, match="Inconsistent PDO thread configuration"):
        mc.capture.pdo.start_pdos(servo="selector", servos={"selector"}, refresh_rate=0.5)
    activate_mock.assert_called_once()


@pytest.mark.virtual
def test_start_pdos_defaults_to_all_aliases_on_selected_network(mocker) -> None:
    """Test that starting PDOs defaults to all aliases on the selected network."""
    mc = MotionController()
    network = mocker.MagicMock(spec=EthercatNetwork)
    other_network = mocker.MagicMock(spec=EthercatNetwork)
    mc.register_network(alias="ifname1", network=network)
    mc.register_network(alias="ifname2", network=other_network)
    for alias, selected_network, slave_id in (
        ("selector", network, 1),
        ("peer", network, 2),
        ("other", other_network, 1),
    ):
        drive = mocker.MagicMock(spec=EthercatServo)
        drive.disconnect_event = mocker.Mock()
        drive.slave_id = slave_id
        mc.create_motion_node(alias, drive, selected_network)

    activate_mock = mocker.patch.object(network, "activate_pdos")
    send_subscription_mock = mocker.patch.object(
        network.pdo_manager, "subscribe_to_send_process_data"
    )
    callbacks = {alias: mocker.Mock() for alias in ("selector", "peer", "other")}
    for alias, callback in callbacks.items():
        mc.capture.pdo.subscribe_to_send_process_data(callback, servo=alias)

    mc.capture.pdo.start_pdos(servo="selector")

    activate_mock.assert_called_once_with(refresh_rate=None, watchdog_timeout=None, group=None)
    send_subscription_mock.assert_has_calls(
        [mocker.call(callbacks["selector"]), mocker.call(callbacks["peer"])],
        any_order=True,
    )
    assert send_subscription_mock.call_count == 2


@pytest.mark.virtual
@pytest.mark.parametrize(
    ("servos", "error_message"),
    [
        ({"missing"}, "Selected servo aliases are not connected"),
        ({"other_network_servo"}, "must belong to network"),
    ],
)
def test_start_pdos_rejects_invalid_selected_aliases_before_activation(
    mocker, servos: set[str], error_message: str
) -> None:
    mc = MotionController()
    network = mocker.MagicMock(spec=EthercatNetwork)
    other_network = mocker.MagicMock(spec=EthercatNetwork)
    mc.register_network(alias="ifname1", network=network)
    mc.register_network(alias="ifname2", network=other_network)

    for alias, selected_network in (
        ("selector", network),
        ("other_network_servo", other_network),
    ):
        drive = mocker.MagicMock(spec=EthercatServo)
        drive.disconnect_event = mocker.Mock()
        drive.slave_id = 1
        mc.create_motion_node(alias, drive, selected_network)

    activate_mock = mocker.patch.object(network, "activate_pdos")

    with pytest.raises(ValueError, match=error_message):
        mc.capture.pdo.start_pdos(servo="selector", servos=servos)

    activate_mock.assert_not_called()
    assert not mc.capture.pdo._PDONetworkManager__net_tracker.is_network_tracked("ifname1")


@pytest.mark.virtual
def test_start_pdos_rejects_selected_alias_without_discovered_slave(mocker) -> None:
    mc = MotionController()
    network = mocker.MagicMock(spec=EthercatNetwork)
    network.validate_slave_group.side_effect = ValueError(
        "Selected slave IDs were not discovered: [2]"
    )
    mc.register_network(alias="ifname1", network=network)
    for alias, slave_id in (("selector", 1), ("missing_slave", 2)):
        drive = mocker.MagicMock(spec=EthercatServo)
        drive.disconnect_event = mocker.Mock()
        drive.slave_id = slave_id
        mc.create_motion_node(alias, drive, network)
    activate_mock = mocker.patch.object(network, "activate_pdos")

    missing_slave = mc._get_drive(servo="missing_slave")
    group = EthercatSlaveGroup([missing_slave])
    with pytest.raises(ValueError, match="Selected slave IDs were not discovered"):
        mc.capture.pdo.start_pdos(servo="selector", servos={"missing_slave"})

    network.validate_slave_group.assert_called_once_with(group)
    activate_mock.assert_not_called()


def skip_if_pdo_padding_is_not_available(mc: "MotionController", alias: str) -> None:
    # Check if monitoring is available (To discard EVE-XCR-E)
    try:
        mc.capture._check_version(alias)
    except NotImplementedError:
        is_monitoring_available = False
    else:
        is_monitoring_available = True
    pdo_poller_fw_version = "2.5.0"
    firmware_version = mc.configuration.get_fw_version(alias, 1)
    if (
        version.parse(firmware_version) < version.parse(pdo_poller_fw_version)
        or not is_monitoring_available
    ):
        pytest.skip(
            f"PDO poller is available for firmware version {pdo_poller_fw_version} or higher. "
            f"Firmware version found: {firmware_version}"
        )


@pytest.mark.soem
def test_create_poller(mc: "MotionController", alias: str) -> None:
    skip_if_pdo_padding_is_not_available(mc, alias)
    registers = [{"name": "CL_POS_FBK_VALUE", "axis": 1}, {"name": "CL_VEL_FBK_VALUE", "axis": 1}]
    sampling_time = 0.25
    samples_target = 4
    sleep_time = (samples_target - 0.5) * sampling_time
    poller = mc.capture.pdo.create_poller(
        registers=registers, servo=alias, sampling_time=sampling_time
    )
    time.sleep(sleep_time)
    poller.stop()
    timestamps, data = poller.data
    channel_0_data, channel_1_data = data
    # Accept samples_target or samples_target+1: the OP state transition in
    # start_pdos() may fire an extra callback non-deterministically.
    # See INGK-1264 for the root cause in ingenialink.
    assert samples_target <= len(channel_0_data) <= samples_target + 1
    assert samples_target <= len(channel_1_data) <= samples_target + 1
    assert len(data) == len(registers)
    assert len(timestamps) == len(channel_0_data)


@pytest.mark.soem
def test_subscribe_exceptions(servo: "Servo", mc: "MotionController", alias: str, mocker) -> None:
    with refresh_registers_for_test_rollback(servo, ["COMMU_ANGLE_OFFSET"]):
        error_msg = "Test error"

        def start_pdos(*_args, **_kwargs):
            raise ILWrongWorkingCountError(error_msg)

        mocker.patch("ingenialink.ethercat.network.EthercatNetwork.stop_pdos")
        mocker.patch(
            "ingenialink.ethercat.network.EthercatNetwork.start_pdos",
            new=start_pdos,
        )
        patch_callback = mocker.patch(
            "ingenialink.pdo_network_manager.PDONetworkManager._notify_exceptions"
        )

        mc.capture.pdo.subscribe_to_exceptions(patch_callback, servo=alias)
        mc.capture.pdo.start_pdos(servo=alias)

        t = time.time()
        timeout = 1
        net_alias = mc.servo_net[alias]
        net = mc.capture.pdo._PDONetworkManager__net_tracker.get_il_network(alias=net_alias)
        while not net.pdo_manager._pdo_thread._pd_thread_stop_event.is_set() and (
            (time.time() - t) < timeout
        ):
            pass

        assert net.pdo_manager._pdo_thread._pd_thread_stop_event.is_set()
        patch_callback.assert_called_once()
        assert (
            str(patch_callback.call_args_list[0][0][0])
            == f"PDO exchange error (wrong working count): {error_msg} "
        )
        mc.capture.pdo.stop_pdos(servo=alias)


class TestsPDONetworksTracker:
    class MockILPDONetworkManager(ILPDONetworkManager):
        def __init__(self, net):
            super().__init__(net)
            self._running = False

        def _mock_pdo_thread(self):
            while self._running:
                for cb in self._pdo_send_observers:
                    cb()
                for cb in self._pdo_receive_observers:
                    cb()
                time.sleep(0.05)

        def start_pdos(self, *args, **kwargs):
            time.sleep(1)
            self._running = True
            self._pdo_thread = threading.Thread(target=self._mock_pdo_thread, daemon=True)
            self._pdo_thread.start()

        def stop_pdos(self, *args, **kwargs):
            self._running = False
            if self._pdo_thread.is_alive():
                self._pdo_thread.join()

    class FakeNetwork(EthercatNetwork):
        def __init__(self, interface_name: str):
            Network.__init__(self)
            self.interface_name = interface_name
            self.servos = []

            self._pdo_manager = TestsPDONetworksTracker.MockILPDONetworkManager(self)
            # Name-mangled private counter read by EthercatNetwork.deactivate_pdos.
            self._EthercatNetwork__exceptions_in_thread = 0
            self._pdo_manager.subscribe_to_exceptions(self._pdo_thread_exception_handler)
            self._pdo_thread_status_observers = []

        def activate_pdos(
            self,
            refresh_rate=None,
            watchdog_timeout=None,
            group=None,
        ):
            self.pdo_manager.start_pdos(
                refresh_rate=refresh_rate,
                watchdog_timeout=watchdog_timeout,
                group=group,
            )
            self._notify_pdo_thread_status(True)

    @pytest.mark.virtual
    def test_add_network_single_time(self) -> None:
        net_tracker = PDONetworksTracker()
        net = self.FakeNetwork("ifname1")
        assert not net_tracker.is_network_tracked("ifname1")
        net_tracker.add_network(alias="ifname1", network=net, refresh_rate=0.5, watchdog_timeout=1)
        assert net_tracker.is_network_tracked("ifname1")
        assert net_tracker.is_active("ifname1") is True

    @pytest.mark.virtual
    def test_add_network_multiple_times_with_same_configuration(self, caplog) -> None:
        net_alias = "ifname1"
        net1 = self.FakeNetwork(net_alias)
        net2 = self.FakeNetwork(net_alias)

        net_tracker = PDONetworksTracker()
        net_tracker.add_network(alias=net_alias, network=net1, refresh_rate=0.5, watchdog_timeout=1)
        assert net_tracker.is_active(net_alias) is True
        net_tracker.add_network(alias=net_alias, network=net2, refresh_rate=0.5, watchdog_timeout=1)
        assert net_tracker.is_active(net_alias) is True

        warnings = [record for record in caplog.records if record.levelname == "WARNING"]
        assert len(warnings) == 1
        assert "PDOs are already active for this network." in warnings[0].message

    @pytest.mark.virtual
    def test_add_network_multiple_times_with_different_configurations(self) -> None:
        net_alias = "ifname1"
        net1 = self.FakeNetwork(net_alias)
        net2 = self.FakeNetwork(net_alias)

        net_tracker = PDONetworksTracker()
        net_tracker.add_network(alias=net_alias, network=net1, refresh_rate=0.5, watchdog_timeout=1)
        assert net_tracker.is_active(net_alias) is True
        with pytest.raises(IMError, match="Inconsistent PDO thread configuration"):
            net_tracker.add_network(
                alias=net_alias, network=net2, refresh_rate=0.5, watchdog_timeout=10
            )

    @pytest.mark.virtual
    def test_remove_network(self) -> None:
        net_alias = "ifname1"
        net = self.FakeNetwork(net_alias)

        net_tracker = PDONetworksTracker()
        net_tracker.add_network(alias=net_alias, network=net, refresh_rate=0.5, watchdog_timeout=1)
        assert net_tracker.is_active(net_alias) is True
        net_tracker.remove_network(net_alias)
        assert not net_tracker.is_network_tracked(net_alias)
        assert net_tracker.is_active(net_alias) is False

    @pytest.mark.virtual
    def test_remove_network_if_not_tracked(self) -> None:
        net_alias = "ifname1"
        net_tracker = PDONetworksTracker()
        assert net_tracker.is_active(net_alias) is False
        expected_msg = f"PDOs are not active yet for network '{re.escape(net_alias)}'."
        with pytest.raises(IMError, match=expected_msg):
            net_tracker.remove_network(net_alias)
