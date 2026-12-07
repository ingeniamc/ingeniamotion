import time
from typing import TYPE_CHECKING, Optional

import numpy as np
import pytest
from ingenialink.dictionary import Interface
from ingenialink.exceptions import ILError, ILRegisterNotFoundError
from ingenialogger import get_logger

from ingeniamotion.capture import MotionNodeCapture
from ingeniamotion.enums import (
    MonitoringProcessStage,
    MonitoringSoCConfig,
    MonitoringSoCType,
    MonitoringVersion,
    OperationMode,
)
from ingeniamotion.exceptions import (
    IMMonitoringError,
    IMRegisterNotExistError,
    IMStatusWordError,
)

if TYPE_CHECKING:
    from pytest_mock import MockerFixture

    from ingeniamotion.motion_node import MotionNode

logger = get_logger(__name__)

# Maximum time to wait for a monitoring trigger before failing instead of hanging.
MONITORING_READ_TIMEOUT_S = 60


def reset_monitoring_cache(motion_node: "MotionNode") -> None:
    """Remove the cached capture object from a motion node."""
    motion_node.__dict__.pop("capture", None)


def patch_monitoring_version(
    mocker: "MockerFixture",
    motion_node: "MotionNode",
    version: Optional[MonitoringVersion],
) -> None:
    """Reset capture state and make higher monitoring versions unavailable."""
    reset_monitoring_cache(motion_node)
    detection_registers = (
        "_MONITORING_VERSION_REGISTER",
        "_MONITORING_CURRENT_NUMBER_BYTES_REGISTER",
        "_MONITORING_STATUS_REGISTER",
    )
    available_register_index = {
        MonitoringVersion.MONITORING_V3: 0,
        MonitoringVersion.MONITORING_V2: 1,
        MonitoringVersion.MONITORING_V1: 2,
        None: 3,
    }
    for register in detection_registers[: available_register_index[version]]:
        mocker.patch.object(MotionNodeCapture, register, "NON_EXISTING_UID")


def __compare_signals(expected_signal, received_signal, fft_tol=0.05):
    fft_received = np.abs(np.fft.fft(received_signal))
    fft_expected = np.abs(np.fft.fft(expected_signal))

    # Normalization
    fft_received = fft_received / np.amax(fft_received)
    fft_expected = fft_expected / np.amax(fft_expected)

    return np.allclose(fft_received, fft_expected, rtol=0, atol=fft_tol)


@pytest.mark.ethernet
@pytest.mark.soem
@pytest.mark.canopen
def test_create_poller(mc, alias):
    registers = [{"name": "CL_CUR_Q_SET_POINT", "axis": 1}]
    sampling_time = 0.125
    mc.motion.set_current_quadrature(0, servo=alias)
    poller = mc.capture.create_poller(registers, alias, sampling_time, buffer_size=64)
    period = 1
    expected_signal = [0.0] * int(period / sampling_time)
    for i in range(7):
        time.sleep(period + sampling_time / 10.0)
        mc.motion.set_current_quadrature(0.2 * (i + 1), servo=alias)
        expected_signal.extend([0.2 * (i + 1)] * int(period / sampling_time))
    time.sleep(3 * period)
    timestamp, test_data, _ = poller.data
    poller.stop()
    assert np.allclose(np.diff(timestamp), sampling_time, rtol=0.5, atol=0)

    received_signal = test_data[0]
    assert len(received_signal) == len(expected_signal)
    assert __compare_signals(expected_signal, received_signal)


@pytest.mark.ethernet
@pytest.mark.soem
@pytest.mark.canopen
@pytest.mark.usefixtures("disable_monitoring_disturbance")
@pytest.mark.not_valid_for_product(
    part_number="EVE-*",
    interfaces=[Interface.ECAT, Interface.CAN],
    skip_reason="Monitoring and disturbance are not supported",
)
def test_create_monitoring_no_trigger(mc, alias):
    registers = [{"name": "CL_POS_REF_VALUE", "axis": 1}]

    mc.motion.set_operation_mode(OperationMode.VELOCITY, alias)
    max_frequency = mc.configuration.get_position_and_velocity_loop_rate(alias)
    divider = 40
    samples = 2000
    quarter_num_samples = samples // 4
    freq = max_frequency / divider
    total_time = samples / freq
    quarter_total_time = total_time / 4
    mc.motion.move_to_position(0, alias)
    mc.motion.motor_enable(alias)
    monitoring = mc.capture.create_monitoring(registers, divider, total_time, servo=alias)
    mc.capture.enable_monitoring_disturbance(servo=alias)
    # Dummy reading
    monitoring.read_monitoring_data()
    monitoring.rearm_monitoring()
    init = time.time()
    expected_signal = [0] * quarter_num_samples
    for i in range(1, 4):
        while init + i * quarter_total_time > time.time():
            pass
        mc.motion.move_to_position(quarter_num_samples * i, alias)
        expected_signal.extend([i * quarter_num_samples] * quarter_num_samples)
    data = monitoring.read_monitoring_data()
    assert len(data[0]) == len(expected_signal)
    assert __compare_signals(expected_signal, data[0])


@pytest.mark.ethernet
@pytest.mark.soem
@pytest.mark.canopen
@pytest.mark.not_valid_for_product(
    part_number="EVE-*",
    interfaces=[Interface.ECAT, Interface.CAN],
    skip_reason="Monitoring and disturbance are not supported",
)
@pytest.mark.usefixtures("disable_monitoring_disturbance")
@pytest.mark.parametrize(
    "trigger_mode, trigger_config, values_list",
    [
        (
            MonitoringSoCType.TRIGGER_EVENT_EDGE,
            MonitoringSoCConfig.TRIGGER_CONFIG_RISING,
            [0, 0.25, 0.5, 0.75],
        ),
        (
            MonitoringSoCType.TRIGGER_EVENT_EDGE,
            MonitoringSoCConfig.TRIGGER_CONFIG_FALLING,
            [0.75, 0.5, 0.25, 0],
        ),
    ],
)
def test_create_monitoring_edge_trigger(
    mc,
    alias,
    trigger_mode,
    trigger_config,
    values_list,
):
    register = {"name": "CL_POS_REF_VALUE", "axis": 1}
    mc.motion.set_operation_mode(OperationMode.VELOCITY, alias)
    max_frequency = mc.configuration.get_position_and_velocity_loop_rate(alias)
    divider = 40
    samples = 2000
    quarter_num_samples = samples // 4
    trigger_value = ((values_list[1] + values_list[2]) / 2) * samples
    freq = max_frequency / divider
    total_time = samples / freq
    monitoring = mc.capture.create_monitoring(
        [register],
        divider,
        total_time,
        trigger_delay=0,
        trigger_mode=trigger_mode,
        trigger_config=trigger_config,
        trigger_signal=register,
        trigger_value=trigger_value,
        servo=alias,
    )
    logger.info(
        "Monitoring configured: mode=%s, config=%s, trigger_value=%s, total_time=%.3f s",
        trigger_mode.name,
        trigger_config.name,
        trigger_value,
        total_time,
    )
    mc.motion.move_to_position(int(values_list[0] * samples), alias)
    mc.motion.motor_enable(alias)
    mc.capture.enable_monitoring_disturbance(servo=alias)
    time.sleep(1)
    init = time.time()
    quarter_total_time = total_time / 4
    expected_signal = np.zeros(samples)
    expected_signal[:quarter_num_samples] = int(values_list[0] * samples)
    for i in range(1, 4):
        while init + i * quarter_total_time > time.time():
            pass
        value = int(values_list[i] * samples)
        logger.info("Moving to position %d (step %d of 3)", value, i)
        mc.motion.move_to_position(value, alias)
        expected_signal[i * quarter_num_samples : (i + 1) * quarter_num_samples] = value

    logger.info("Reading monitoring data (timeout=%s s)", MONITORING_READ_TIMEOUT_S)
    data = monitoring.read_monitoring_data(timeout=MONITORING_READ_TIMEOUT_S)
    logger.info("Read %d samples", len(data[0]))
    assert len(data[0]) == len(expected_signal), (
        f"Monitoring trigger was not reached within {MONITORING_READ_TIMEOUT_S} s"
    )
    assert __compare_signals(expected_signal, data[0])


@pytest.mark.ethernet
@pytest.mark.soem
@pytest.mark.canopen
@pytest.mark.parametrize("trigger_delay_rate", [-1 / 4, 1 / 4])
@pytest.mark.not_valid_for_product(
    part_number="EVE-*",
    interfaces=[Interface.ECAT, Interface.CAN],
    skip_reason="Monitoring and disturbance are not supported",
)
def test_create_monitoring_trigger_delay(
    mc,
    alias,
    trigger_delay_rate,
):
    trigger_mode = MonitoringSoCType.TRIGGER_EVENT_EDGE
    trigger_config = MonitoringSoCConfig.TRIGGER_CONFIG_RISING
    values_list = [0, 0.25, 0.5, 0.75]
    register = {"name": "CL_POS_REF_VALUE", "axis": 1}
    mc.motion.set_operation_mode(OperationMode.VELOCITY, alias)
    max_frequency = mc.configuration.get_position_and_velocity_loop_rate(alias)
    divider = 40
    samples = 2000
    quarter_num_samples = samples // 4
    trigger_value = ((values_list[1] + values_list[2]) / 2) * samples
    freq = max_frequency / divider
    total_time = samples / freq
    trigger_delay = total_time * trigger_delay_rate
    trigger_delay_samples = int(samples * trigger_delay_rate) + 1
    monitoring = mc.capture.create_monitoring(
        [register],
        divider,
        total_time,
        trigger_delay=trigger_delay,
        trigger_mode=trigger_mode,
        trigger_config=trigger_config,
        trigger_signal=register,
        trigger_value=trigger_value,
        servo=alias,
    )
    mc.motion.move_to_position(int(values_list[0] * samples), alias)
    mc.motion.motor_enable(alias)
    mc.capture.enable_monitoring_disturbance(servo=alias)
    time.sleep(1)
    init = time.time()
    quarter_total_time = total_time / 4
    expected_signal = np.zeros(samples)
    expected_signal[:quarter_num_samples] = int(values_list[0] * samples)
    for i in range(1, 4):
        while init + i * quarter_total_time > time.time():
            pass
        value = int(values_list[i] * samples)
        mc.motion.move_to_position(value, alias)
        expected_signal[i * quarter_num_samples : (i + 1) * quarter_num_samples] = value

    expected_signal = np.roll(expected_signal, -trigger_delay_samples)
    if trigger_delay_samples < 0:
        expected_signal[:-trigger_delay_samples] = 0
    else:
        expected_signal[-trigger_delay_samples:] = value
    data = monitoring.read_monitoring_data(timeout=MONITORING_READ_TIMEOUT_S)
    assert len(data[0]) == len(expected_signal), (
        f"Monitoring trigger was not reached within {MONITORING_READ_TIMEOUT_S} s"
    )
    assert __compare_signals(expected_signal, data[0])


@pytest.mark.ethernet
@pytest.mark.soem
@pytest.mark.canopen
@pytest.mark.not_valid_for_product(
    part_number="EVE-*",
    interfaces=[Interface.ECAT, Interface.CAN],
    skip_reason="Monitoring and disturbance are not supported",
)
@pytest.mark.usefixtures("disable_monitoring_disturbance")
def test_create_disturbance(mc, alias):
    target_register = "CL_POS_SET_POINT_VALUE"
    max_frequency = mc.configuration.get_position_and_velocity_loop_rate(alias)
    divider = 40
    samples = 2000
    freq = max_frequency / divider
    period = 1 / freq
    data = []
    data_subrange = samples // 4
    for i in range(samples // data_subrange):
        data += [i * data_subrange] * data_subrange
    mc.capture.create_disturbance(target_register, data, divider, servo=alias)
    init_time = time.time()
    mc.capture.enable_disturbance(servo=alias)
    read_data = []
    dist_timestamp = np.arange(samples) * period
    read_timestamp = []
    while time.time() < init_time + samples * period:
        read_timestamp.append(time.time() - init_time)
        current_value = mc.communication.get_register(target_register, alias)
        read_data.append(current_value)
        time.sleep(period)

    read_data = np.interp(dist_timestamp, read_timestamp, read_data)
    assert len(data) == len(read_data)
    assert __compare_signals(data, read_data)


@pytest.mark.virtual
def test_mcb_synchronization(mocker, mc, alias):
    enable_mon = mocker.patch("ingenialink.servo.Servo.monitoring_enable")
    disable_mon = mocker.patch("ingenialink.servo.Servo.monitoring_disable")
    mc.capture.mcb_synchronization(servo=alias)
    enable_mon.assert_called_once()
    disable_mon.assert_called_once()


@pytest.mark.ethernet
@pytest.mark.soem
@pytest.mark.canopen
def test_mcb_synchronization_fail(mc, alias):
    mc.motion.motor_enable(servo=alias)
    with pytest.raises(IMStatusWordError):
        mc.capture.mcb_synchronization(servo=alias)


@pytest.mark.virtual
@pytest.mark.not_valid_for_product(
    part_number="EVE-*",
    interfaces=[Interface.ECAT, Interface.CAN],
    skip_reason="Monitoring and disturbance are not supported",
)
def test_disturbance_max_sample_size(mc, alias):
    target_register = mc.capture.DISTURBANCE_MAXIMUM_SAMPLE_SIZE_REGISTER
    axis = 0
    max_sample_size = mc.capture.disturbance_max_sample_size(servo=alias)
    drive = mc.servos[alias]
    value = drive.read(target_register, subnode=axis)
    assert max_sample_size == value


@pytest.mark.virtual
@pytest.mark.not_valid_for_product(
    part_number="EVE-*",
    interfaces=[Interface.ECAT, Interface.CAN],
    skip_reason="Monitoring and disturbance are not supported",
)
def test_monitoring_max_sample_size(mc, alias):
    target_register = mc.capture.MONITORING_MAXIMUM_SAMPLE_SIZE_REGISTER
    axis = 0
    max_sample_size = mc.capture.monitoring_max_sample_size(servo=alias)
    drive = mc.servos[alias]
    value = drive.read(target_register, subnode=axis)
    assert max_sample_size == value


@pytest.mark.ethernet
@pytest.mark.soem
@pytest.mark.canopen
@pytest.mark.usefixtures("disable_monitoring_disturbance")
@pytest.mark.not_valid_for_product(
    part_number="EVE-*",
    interfaces=[Interface.ECAT, Interface.CAN],
    skip_reason="Monitoring and disturbance are not supported",
)
def test_get_frequency(mc, alias):
    registers = [{"name": "CL_POS_REF_VALUE", "axis": 1}]
    max_frequency = mc.configuration.get_position_and_velocity_loop_rate(alias)
    divider = 40
    samples = 2000
    freq = max_frequency / divider
    total_time = samples / freq
    monitoring = mc.capture.create_monitoring(registers, divider, total_time, servo=alias)
    assert mc.capture.get_frequency(servo=alias) == freq
    new_divider = 2
    monitoring.set_frequency(new_divider)
    assert mc.capture.get_frequency(servo=alias) == max_frequency / new_divider


@pytest.mark.parametrize(
    "name, axis",
    [("CL_CUR_Q_SET_POINT", "1"), (1, 1)],
)
@pytest.mark.virtual
def test_create_poller_exceptions(mc, alias, name, axis):
    sampling_time = 0.0625
    registers = [{"name": name, "axis": axis}]
    with pytest.raises(TypeError):
        mc.capture.create_poller(registers, alias, sampling_time)


@pytest.mark.virtual
def test_create_empty_monitoring_exception(mocker, mc, alias):
    mocker.patch.object(mc.capture, "_check_version", return_value=MonitoringVersion.MONITORING_V2)
    with pytest.raises(NotImplementedError):
        mc.capture.create_empty_monitoring(servo=alias)


@pytest.mark.virtual
def test_check_monitoring_version_v3(mc, alias):
    version = mc.capture._check_version(servo=alias)
    assert version == MonitoringVersion.MONITORING_V3


@pytest.mark.virtual
def test_motion_node_capture_version_is_cached(mocker, motion_node):
    """Test that version detection reads the registers only once."""
    reset_monitoring_cache(motion_node)
    read = mocker.spy(motion_node.servo, "read")

    first_version = motion_node.capture.version
    second_version = motion_node.capture.version

    assert first_version == MonitoringVersion.MONITORING_V3
    assert second_version == MonitoringVersion.MONITORING_V3
    detection_registers = {
        MotionNodeCapture._MONITORING_VERSION_REGISTER,
        MotionNodeCapture._MONITORING_CURRENT_NUMBER_BYTES_REGISTER,
        MotionNodeCapture._MONITORING_STATUS_REGISTER,
    }
    detection_reads = [
        call.args[0] for call in read.call_args_list if call.args[0] in detection_registers
    ]
    assert detection_reads == [MotionNodeCapture._MONITORING_VERSION_REGISTER]
    detection_calls = [call for call in read.call_args_list if call.args[0] in detection_registers]
    assert all(call.kwargs == {"subnode": 0} for call in detection_calls)


@pytest.mark.virtual
def test_motion_node_capture_unsupported_version_is_cached(mocker, motion_node):
    """Test that unsupported monitoring detection is not repeated."""
    patch_monitoring_version(mocker, motion_node, None)
    detection_registers = {
        MotionNodeCapture._MONITORING_VERSION_REGISTER,
        MotionNodeCapture._MONITORING_CURRENT_NUMBER_BYTES_REGISTER,
        MotionNodeCapture._MONITORING_STATUS_REGISTER,
    }
    original_read = motion_node.servo.read

    def read(register, *args, **kwargs):
        if register in detection_registers:
            raise ILRegisterNotFoundError
        return original_read(register, *args, **kwargs)

    read_mock = mocker.patch.object(motion_node.servo, "read", side_effect=read)

    with pytest.raises(NotImplementedError) as first_error:
        motion_node.capture.version
    with pytest.raises(NotImplementedError) as second_error:
        motion_node.capture.version

    assert first_error.value is not second_error.value
    detection_reads = [call.args[0] for call in read_mock.call_args_list]
    assert detection_reads == [
        MotionNodeCapture._MONITORING_VERSION_REGISTER,
        MotionNodeCapture._MONITORING_CURRENT_NUMBER_BYTES_REGISTER,
        MotionNodeCapture._MONITORING_STATUS_REGISTER,
    ]
    assert all(call.kwargs == {"subnode": 0} for call in read_mock.call_args_list)


@pytest.mark.virtual
def test_motion_node_capture_raises_ingenialink_register_error(mocker, motion_node):
    """Test that the motion node capture raises the ingenialink register error."""
    mocker.patch.object(MotionNodeCapture, "_MONITORING_STATUS_REGISTER", "NON_EXISTING_UID")
    with pytest.raises(ILRegisterNotFoundError):
        motion_node.capture.get_monitoring_status()


@pytest.mark.virtual
def test_capture_raises_ingeniamotion_register_error(mocker, mc, alias):
    """Test that the facade keeps raising the ingeniamotion register error."""
    mocker.patch.object(MotionNodeCapture, "_MONITORING_STATUS_REGISTER", "NON_EXISTING_UID")
    with pytest.raises(IMRegisterNotExistError):
        mc.capture.get_monitoring_status(servo=alias)


@pytest.mark.virtual
def test_check_monitoring_version_v2(mocker, mc, alias, motion_node):
    patch_monitoring_version(mocker, motion_node, MonitoringVersion.MONITORING_V2)
    version = mc.capture._check_version(servo=alias)
    assert version == MonitoringVersion.MONITORING_V2


@pytest.mark.virtual
def test_check_monitoring_version_v1(mocker, mc, alias, motion_node):
    patch_monitoring_version(mocker, motion_node, MonitoringVersion.MONITORING_V1)
    version = mc.capture._check_version(servo=alias)
    assert version == MonitoringVersion.MONITORING_V1


@pytest.mark.virtual
def test_check_monitoring_version_not_available(mocker, mc, alias, motion_node):
    patch_monitoring_version(mocker, motion_node, None)
    detection_registers = [
        MotionNodeCapture._MONITORING_VERSION_REGISTER,
        MotionNodeCapture._MONITORING_CURRENT_NUMBER_BYTES_REGISTER,
        MotionNodeCapture._MONITORING_STATUS_REGISTER,
    ]
    servo = mc.servos[alias]
    original_read = servo.read

    def read(register, *args, **kwargs):
        if register in detection_registers:
            raise ILRegisterNotFoundError
        return original_read(register, *args, **kwargs)

    read_mock = mocker.patch.object(servo, "read", side_effect=read)
    with pytest.raises(NotImplementedError):
        mc.capture._check_version(servo=alias)
    detection_calls = [
        call for call in read_mock.call_args_list if call.args[0] in detection_registers
    ]
    assert [call.args[0] for call in detection_calls] == detection_registers
    assert all(call.kwargs == {"subnode": 0} for call in detection_calls)


@pytest.mark.virtual
def test_motion_node_capture_version_is_not_cached_after_communication_error(mocker, motion_node):
    """Test that a version detected after a communication error is detected again."""
    reset_monitoring_cache(motion_node)
    original_read = motion_node.servo.read
    failed = False

    def read(register, *args, **kwargs):
        nonlocal failed
        if register == MotionNodeCapture._MONITORING_VERSION_REGISTER and not failed:
            failed = True
            raise ILError
        return original_read(register, *args, **kwargs)

    mocker.patch.object(motion_node.servo, "read", side_effect=read)

    assert motion_node.capture.version == MonitoringVersion.MONITORING_V2
    assert motion_node.capture.version == MonitoringVersion.MONITORING_V3


@pytest.mark.virtual
def test_capture_explicit_version_bypasses_detection(mocker, mc, alias):
    """Test that an explicit facade version does not probe detection registers."""
    read = mocker.spy(mc.servos[alias], "read")

    mc.capture.disable_disturbance(servo=alias, version=MonitoringVersion.MONITORING_V3)

    detection_registers = {
        MotionNodeCapture._MONITORING_VERSION_REGISTER,
        MotionNodeCapture._MONITORING_CURRENT_NUMBER_BYTES_REGISTER,
        MotionNodeCapture._MONITORING_STATUS_REGISTER,
    }
    detection_reads = [
        call.args[0] for call in read.call_args_list if call.args[0] in detection_registers
    ]
    assert not detection_reads


@pytest.mark.virtual
def test_enable_monitoring_exception(mocker, mc, alias):
    mc.capture.create_monitoring(
        [{"axis": 1, "name": "CL_POS_FBK_VALUE"}],
        prescaler=10,
        sample_time=0.1,
        servo=alias,
    )
    mocker.patch.object(mc.servos[alias], "read", return_value=0)
    with pytest.raises(IMMonitoringError):
        mc.capture.enable_monitoring(servo=alias)


@pytest.mark.virtual
def test_enable_disturbance_exception(mocker, mc, alias):
    monitoring = mc.capture.create_empty_monitoring(alias)
    monitoring.map_registers([{"axis": 1, "name": "CL_POS_FBK_VALUE"}])
    mocker.patch.object(mc.servos[alias], "read", return_value=0)
    with pytest.raises(IMMonitoringError):
        mc.capture.enable_disturbance(servo=alias)


@pytest.mark.parametrize(
    "function",
    ["get_monitoring_disturbance_status", "get_monitoring_status", "get_disturbance_status"],
)
@pytest.mark.virtual
def test_get_monitoring_disturbance_status_exception(mocker, mc, alias, function):
    mocker.patch.object(mc.servos[alias], "read", return_value="invalid_value")
    with pytest.raises(TypeError):
        getattr(mc.capture, function)(servo=alias)


@pytest.mark.parametrize(
    "monitor_status, expected_stage",
    [
        (0x00, MonitoringProcessStage.INIT_STAGE),
        (0x02, MonitoringProcessStage.FILLING_DELAY_DATA),
        (0x04, MonitoringProcessStage.WAITING_FOR_TRIGGER),
        (0x06, MonitoringProcessStage.DATA_ACQUISITION),
        (0x08, MonitoringProcessStage.END_STAGE),
    ],
)
@pytest.mark.virtual
def test_get_monitoring_process_stage_v3(mocker, mc, alias, monitor_status, expected_stage):
    mocker.patch.object(mc.capture, "get_monitoring_status", return_value=monitor_status)
    assert mc.capture.get_monitoring_process_stage(servo=alias) == expected_stage


@pytest.mark.parametrize(
    "monitoring_status, expected_stage",
    [
        (0x00, MonitoringProcessStage.INIT_STAGE),
        (0x02, MonitoringProcessStage.FILLING_DELAY_DATA),
        (0x04, MonitoringProcessStage.WAITING_FOR_TRIGGER),
        (0x06, MonitoringProcessStage.DATA_ACQUISITION),
    ],
)
@pytest.mark.virtual
def test_get_monitoring_process_stage_v1_v2(mocker, mc, alias, monitoring_status, expected_stage):
    mocker.patch.object(mc.capture, "get_monitoring_status", return_value=monitoring_status)
    assert (
        mc.capture.get_monitoring_process_stage(
            servo=alias, version=MonitoringVersion.MONITORING_V2
        )
        == expected_stage
    )


@pytest.mark.parametrize(
    "monitoring_status, monitoring_version",
    [
        (0x800, MonitoringVersion.MONITORING_V1),
        (0x800, MonitoringVersion.MONITORING_V2),
        (0x10, MonitoringVersion.MONITORING_V3),
    ],
)
@pytest.mark.virtual
def test_is_frame_available(mocker, mc, alias, monitoring_status, monitoring_version):
    mocker.patch.object(mc.capture, "get_monitoring_status", return_value=monitoring_status)
    assert mc.capture.is_frame_available(servo=alias, version=monitoring_version)


@pytest.mark.parametrize(
    "function",
    ["disturbance_max_sample_size", "monitoring_max_sample_size"],
)
@pytest.mark.virtual
def test_monitoring_disturbance_max_sample_size_exception(mocker, mc, alias, function):
    mocker.patch.object(mc.communication, "get_register", return_value="invalid_value")
    with pytest.raises(TypeError):
        getattr(mc.capture, function)(servo=alias)


@pytest.mark.virtual
def test_get_frequency_exception(mocker, mc, alias):
    mocker.patch.object(mc.communication, "get_register", return_value="invalid_value")
    with pytest.raises(TypeError):
        mc.capture.get_frequency(servo=alias)
