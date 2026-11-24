from collections.abc import Callable
from typing import TYPE_CHECKING

import pytest
from ingenialink.register import Register

from ingeniamotion.fsoe import FSOE_MASTER_INSTALLED, FSoEError
from tests.dictionaries import (
    SAMPLE_SAFE_PH2_MODULE_IDENT_NO_SRA_MODULE_IDENT,
)
from tests.fsoe.conftest import MockNetwork, MockServo

if TYPE_CHECKING:
    from ingeniamotion.motion_controller import MotionController

if FSOE_MASTER_INSTALLED:
    import ingeniamotion.fsoe_master.safety_functions as safety_functions
    from ingeniamotion.fsoe_master import (
        FSoEMasterHandler,
        SafeInputsFunction,
        SOutFunction,
        STOFunction,
    )
    from ingeniamotion.fsoe_master.process_image import ProcessImage
    from ingeniamotion.fsoe_master.safety_functions import (
        SafetyFunctionWithCommand,
        SLIFunction,
        SLPFunction,
        SLSFunction,
        SS2Function,
        SSRFunction,
    )
    from tests.fsoe.conftest import MockHandler


@pytest.mark.fsoe
def test_optional_parameter_not_present(sample_safe_ph1_xdfv3_dictionary: str) -> None:
    handler = MockHandler(sample_safe_ph1_xdfv3_dictionary, 0x3800000)

    sto: STOFunction = next(STOFunction.for_handler(handler))

    assert sto.activate_sout is None
    assert sto.parameters == {}


@pytest.mark.fsoe
def test_optional_parameter_present(sample_safe_ph2_xdfv3_dictionary: str) -> None:
    handler = MockHandler(
        sample_safe_ph2_xdfv3_dictionary, SAMPLE_SAFE_PH2_MODULE_IDENT_NO_SRA_MODULE_IDENT
    )

    sto: STOFunction = next(STOFunction.for_handler(handler))

    assert sto.activate_sout is not None
    assert len(sto.parameters) == 1
    metadata, parameter = next(iter(sto.parameters.items()))
    assert metadata.uid == "FSOE_STO_ACTIVATE_SOUT"
    assert metadata.display_name == "Activate SOUT"
    assert parameter is not None


def test_get_parameters_not_related_to_safety_functions(
    sample_safe_ph2_xdfv3_dictionary: str,
) -> None:
    handler = MockHandler(
        sample_safe_ph2_xdfv3_dictionary, SAMPLE_SAFE_PH2_MODULE_IDENT_NO_SRA_MODULE_IDENT
    )
    unrelated_parameters = handler.get_parameters_not_related_to_safety_functions()
    assert {param.register.identifier for param in unrelated_parameters} == {
        *(f"ETG_COMMS_RPDO_MAP256_{i}" for i in range(1, 46)),
        "ETG_COMMS_RPDO_MAP256_TOTAL",
        *(f"ETG_COMMS_TPDO_MAP256_{i}" for i in range(1, 46)),
        "ETG_COMMS_TPDO_MAP256_TOTAL",
        "FSOE_ABS_SSI_PRIM1_BAUD",
        "FSOE_ABS_SSI_PRIM1_FSIZE",
        "FSOE_ABS_SSI_PRIM1_POL",
        "FSOE_ABS_SSI_PRIM1_POSBITS",
        "FSOE_ABS_SSI_PRIM1_STURN",
        "FSOE_ABS_SSI_PRIM1_TOUT",
        "FSOE_ABS_SSI_SECOND1_BAUD",
        "FSOE_ABS_SSI_SECOND1_FSIZE",
        "FSOE_ABS_SSI_SECOND1_POSBITS",
        "FSOE_ABS_SSI_SECOND1_POL",
        "FSOE_ABS_SSI_SECOND1_STURN",
        "FSOE_ABS_SSI_SECOND1_TOUT",
        "FSOE_FEEDBACK_RATIO_MAIN_TURNS",
        "FSOE_FEEDBACK_RATIO_REDUNDANT_TURNS",
        "FSOE_FEEDBACK_SCENARIO",
        "FSOE_HALL_POLARITY",
        "FSOE_HALL_POLEPAIRS",
        "FSOE_INCREMENTAL_ENC_POLARITY",
        "FSOE_INCREMENTAL_ENC_RESOLUTION",
        "FSOE_USER_OVER_TEMPERATURE",
    }


@pytest.mark.fsoe
def test_modify_safe_parameters(
    fsoe_error_monitor: Callable[[FSoEError], None], sample_safe_ph1_xdfv3_dictionary: str
) -> None:
    mock_servo = MockServo(sample_safe_ph1_xdfv3_dictionary)
    try:
        handler = FSoEMasterHandler(
            servo=mock_servo,
            net=MockNetwork(),
            use_sra=True,
            report_error_callback=fsoe_error_monitor,
        )

        input_map = handler.get_function_instance(SafeInputsFunction).map
        map_uid = "FSOE_SAFE_INPUTS_MAP"

        input_map.set(1)
        assert mock_servo.read(map_uid) == 1

        input_map.set_without_updating(1234)
        assert mock_servo.read(map_uid) == 1

        handler.write_safe_parameters()
        assert mock_servo.read(map_uid) == 1234

    finally:
        handler.delete()


@pytest.mark.fsoe_phase2
def test_write_safe_parameters_fail(
    fsoe_error_monitor: Callable[[FSoEError], None], sample_safe_ph2_xdfv3_dictionary: str
) -> None:
    class CustomWriteMockServo(MockServo):
        def write(self, reg, data, subnode=1) -> None:
            uid = reg.identifier if isinstance(reg, Register) else reg
            if uid == "FSOE_SAFE_INPUTS_MAP":
                raise RuntimeError("Simulated write failure")
            super().write(reg, data, subnode)

    mock_servo = CustomWriteMockServo(sample_safe_ph2_xdfv3_dictionary)
    try:
        handler = FSoEMasterHandler(
            servo=mock_servo,
            net=MockNetwork(),
            use_sra=True,
            report_error_callback=fsoe_error_monitor,
        )

        input_map = handler.get_function_instance(SafeInputsFunction).map
        map_uid = "FSOE_SAFE_INPUTS_MAP"
        sto_active = handler.get_function_instance(STOFunction).activate_sout
        sto_active_uid = "FSOE_STO_ACTIVATE_SOUT"

        sto_active.set(STOFunction.ActiveSOUT.DISABLED)
        assert mock_servo.read(sto_active_uid) == STOFunction.ActiveSOUT.DISABLED

        map_old_value = mock_servo.read(map_uid)
        input_map.set_without_updating(map_old_value + 1)
        sto_active.set_without_updating(STOFunction.ActiveSOUT.ENABLED)

        with pytest.raises(
            ExceptionGroup, match="Errors occurred while writing safety parameters"
        ) as eg:
            handler.write_safe_parameters()
        assert len(eg.value.exceptions) == 1
        assert isinstance(eg.value.exceptions[0], RuntimeError)
        assert "Simulated write failure" in str(eg.value.exceptions[0])
        assert mock_servo.read(sto_active_uid) == STOFunction.ActiveSOUT.ENABLED
        assert mock_servo.read(map_uid) == map_old_value

    finally:
        handler.delete()


@pytest.mark.fsoe_phase2
def test_write_safe_parameters(
    mc_with_fsoe: tuple["MotionController", "FSoEMasterHandler"],
) -> None:
    mc, handler = mc_with_fsoe
    expected_value = {}
    for key, param in handler.safety_parameters.items():
        old_val = mc.communication.get_register(key)

        # Remove if when SACOAPP-299 is completed
        if key == "FSOE_SSR_ERROR_REACTION_8":
            param.register._enums = {"STO": 0x66400001, "SS1": 0x66500101, "No reaction": 0x0}
        # Remove if when SACOAPP-300 is completed
        if key == "FSOE_SS2_ERROR_REACTION_1":
            param.register._enums = {"STO": 0x66400001, "No reaction": 0x0}
        if param.register.enums:
            enum_values = list(param.register.enums.values())
            enum_values.remove(old_val)
            new_val = enum_values[0]
        else:
            new_val = old_val - 1 if old_val == param.register.range[1] else old_val + 1
        param.set_without_updating(new_val)
        # Ignore RxPDO and TxPDO FSoE Map registers in write_safe_parameters
        if param.register.idx in [0x1700, 0x1B00]:
            expected_value[key] = old_val
        else:
            expected_value[key] = new_val
    handler.write_safe_parameters()
    for key, param in handler.safety_parameters.items():
        test_val = mc.communication.get_register(key)
        assert test_val == expected_value[key], f"Parameter {key} not written correctly"


@pytest.mark.fsoe_phase2
@pytest.mark.parametrize(
    ("function_type_name", "target_type_name"),
    [
        ("SS2Function", "STOFunction"),
        ("SLSFunction", "STOFunction"),
        ("SLSFunction", "SS1Function"),
        ("SSRFunction", "STOFunction"),
        ("SSRFunction", "SS1Function"),
        ("SLIFunction", "STOFunction"),
        ("SLIFunction", "SS1Function"),
        ("SLPFunction", "STOFunction"),
        ("SLPFunction", "SS1Function"),
        ("SLPFunction", "SS2Function"),
    ],
)
def test_error_reaction(
    fsoe_error_monitor: Callable[[FSoEError], None],
    sample_safe_ph2_xdfv3_dictionary: str,
    function_type_name: str,
    target_type_name: str,
) -> None:
    """Test setting and clearing the error reaction of a safety function.

    For every instance of ``function_type``, the error reaction is set to the first
    instance of ``target_type`` and it is checked that the same instance is read back.
    Then the error reaction is cleared and it is checked that no instance is returned.
    """
    function_type: type[SS2Function | SLSFunction | SSRFunction | SLIFunction | SLPFunction] = (
        getattr(safety_functions, function_type_name)
    )
    target_type: type[SafetyFunctionWithCommand] = getattr(safety_functions, target_type_name)
    mock_servo = MockServo(sample_safe_ph2_xdfv3_dictionary)
    try:
        handler = FSoEMasterHandler(
            servo=mock_servo,
            net=MockNetwork(),
            use_sra=True,
            report_error_callback=fsoe_error_monitor,
        )

        process_image = ProcessImage.empty(handler.dictionary)
        handler.set_process_image(process_image)
        target_instance = handler.get_function_instance(target_type, instance=1)
        for function_instance in handler.get_function_instances(function_type):
            error_reaction = function_instance.error_reaction
            error_reaction.set_safety_instance(target_instance)
            assert error_reaction.get_safety_instance(handler) == target_instance
            error_reaction.set_safety_instance(None)
            assert error_reaction.get_safety_instance(handler) is None

    finally:
        handler.delete()


@pytest.mark.fsoe_phase2
def test_error_reaction_rejects_invalid_safety_function(
    fsoe_error_monitor: Callable[[FSoEError], None], sample_safe_ph2_xdfv3_dictionary: str
) -> None:
    """Test that a safety function which cannot act as an error reaction is rejected.

    Assigning a Safe Output (SOUT) instance as the error reaction of an SLP instance
    must raise a ``ValueError``, and the previously configured error reaction must be
    left unchanged.
    """
    mock_servo = MockServo(sample_safe_ph2_xdfv3_dictionary)
    try:
        handler = FSoEMasterHandler(
            servo=mock_servo,
            net=MockNetwork(),
            use_sra=True,
            report_error_callback=fsoe_error_monitor,
        )

        process_image = ProcessImage.empty(handler.dictionary)
        handler.set_process_image(process_image)
        slp_instance = handler.get_function_instance(SLPFunction, instance=1)
        sout_instance = handler.get_function_instance(SOutFunction)
        previous_value = slp_instance.error_reaction.get()

        # Safe Output is not a valid error reaction target (only STO, SS1 and SS2 are)
        with pytest.raises(ValueError, match="cannot be used as error reaction"):
            slp_instance.error_reaction.set_safety_instance(sout_instance)
        assert slp_instance.error_reaction.get() == previous_value

    finally:
        handler.delete()
