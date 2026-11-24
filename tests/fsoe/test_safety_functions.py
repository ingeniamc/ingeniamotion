from typing import TYPE_CHECKING

import pytest

from ingeniamotion.fsoe import FSOE_MASTER_INSTALLED
from tests.dictionaries import (
    SAMPLE_SAFE_PH2_MODULE_IDENT_NO_SRA_MODULE_IDENT,
)

if TYPE_CHECKING:
    from ingeniamotion.motion_controller import MotionController

    if FSOE_MASTER_INSTALLED:
        from ingeniamotion.fsoe_master.handler import FSoEMasterHandler

if FSOE_MASTER_INSTALLED:
    from ingeniamotion.fsoe_master import (
        ProcessImage,
        SafeHomingFunction,
        SafeInputsFunction,
        SafetyFunction,
        SDIFunction,
        SLIFunction,
        SLPFunction,
        SLSFunction,
        SOSFunction,
        SOutFunction,
        SPFunction,
        SS1Function,
        SS2Function,
        SSRFunction,
        STOFunction,
        SVFunction,
    )
    from ingeniamotion.fsoe_master.fsoe import (
        FSoEDictionaryItemInput,
        FSoEDictionaryItemInputOutput,
    )
    from tests.fsoe.conftest import MockHandler


@pytest.mark.fsoe
def test_detect_safety_functions_ph1(sample_safe_ph1_xdfv3_dictionary: str) -> None:
    handler = MockHandler(sample_safe_ph1_xdfv3_dictionary, 0x3800000)

    sf = list(SafetyFunction.for_handler(handler))
    sf_types = [type(sf) for sf in sf]

    assert sf_types == [STOFunction, SS1Function, SafeInputsFunction]

    # STO
    sto = sf[0]
    assert isinstance(sto, STOFunction)
    assert sto.n_instance is None
    assert sto.name == "Safe Torque Off"
    assert isinstance(sto.command, FSoEDictionaryItemInputOutput)
    assert sto.parameters == {}
    assert len(sto.ios) == 1
    for metadata, io in sto.ios.items():
        assert io == sto.command
        assert metadata.display_name == "Command"
        assert metadata.uid == "FSOE_STO"

    # SS1
    ss1 = sf[1]
    assert isinstance(ss1, SS1Function)
    assert ss1.n_instance == 1
    assert ss1.name == "Safe Stop 1 instance 1"
    assert isinstance(ss1.command, FSoEDictionaryItemInputOutput)
    assert len(ss1.parameters) == 1
    for metadata, parameter in ss1.parameters.items():
        assert parameter == ss1.time_to_sto
        assert metadata.display_name == "Time to STO"
        assert metadata.uid == "FSOE_SS1_TIME_TO_STO_1"
    assert len(ss1.ios) == 1
    for metadata, io in ss1.ios.items():
        assert io == ss1.command
        assert metadata.display_name == "Command"
        assert metadata.uid == "FSOE_SS1_1"

    # Safe inputs
    si = sf[2]
    assert isinstance(si, SafeInputsFunction)
    assert si.n_instance is None
    assert si.name == "Safe Inputs"
    assert isinstance(si.value, FSoEDictionaryItemInput)
    assert len(si.parameters) == 1
    for metadata, parameter in si.parameters.items():
        assert parameter == si.map
        assert metadata.display_name == "Map"
        assert metadata.uid == "FSOE_SAFE_INPUTS_MAP"
    assert len(si.ios) == 1
    for metadata, io in si.ios.items():
        assert io == si.value
        assert metadata.display_name == "Value"
        assert metadata.uid == "FSOE_SAFE_INPUTS_VALUE"


@pytest.mark.fsoe
def test_detect_safety_functions_ph2(sample_safe_ph2_xdfv3_dictionary: str) -> None:
    handler = MockHandler(
        sample_safe_ph2_xdfv3_dictionary, SAMPLE_SAFE_PH2_MODULE_IDENT_NO_SRA_MODULE_IDENT
    )

    sf_types = [type(sf) for sf in SafetyFunction.for_handler(handler)]

    assert sf_types == [
        STOFunction,
        SS1Function,
        SafeInputsFunction,
        SOSFunction,
        SS2Function,
        SOutFunction,
        SPFunction,
        SVFunction,
        SafeHomingFunction,
        # SLS
        SLSFunction,
        SLSFunction,
        SLSFunction,
        SLSFunction,
        SLSFunction,
        SLSFunction,
        SLSFunction,
        SLSFunction,
        # SSR
        SSRFunction,
        SSRFunction,
        SSRFunction,
        SSRFunction,
        SSRFunction,
        SSRFunction,
        SSRFunction,
        SSRFunction,
        # SLP
        SLPFunction,
        SLPFunction,
        SLPFunction,
        SLPFunction,
        SLPFunction,
        SLPFunction,
        SLPFunction,
        SLPFunction,
        SDIFunction,
        SLIFunction,
    ]


@pytest.mark.fsoe
def test_mandatory_safety_functions(
    mc_with_fsoe: tuple["MotionController", "FSoEMasterHandler"],
) -> None:
    _, handler = mc_with_fsoe

    safety_functions_by_types = handler.safety_functions_by_type()

    sto_instances = safety_functions_by_types[STOFunction]
    assert len(sto_instances) == 1

    ss1_instances = safety_functions_by_types[SS1Function]
    assert len(ss1_instances) >= 1

    si_instances = safety_functions_by_types[SafeInputsFunction]
    assert len(si_instances) == 1


@pytest.mark.fsoe
def test_getter_of_safety_functions(
    mc_with_fsoe: tuple["MotionController", "FSoEMasterHandler"],
) -> None:
    _, handler = mc_with_fsoe

    sto_function = STOFunction(
        n_instance=None,
        name="Dummy",
        command=None,
        activate_sout=None,
        ios=None,
        parameters=None,
        handler=handler,
    )
    ss1_function_1 = SS1Function(
        n_instance=None,
        name="Dummy",
        ios=None,
        parameters=None,
        command=None,
        time_to_sto=None,
        velocity_zero_window=None,
        time_for_velocity_zero=None,
        time_delay_for_deceleration=None,
        deceleration_limit=None,
        activate_sout=None,
        handler=handler,
    )
    ss1_function_2 = SS1Function(
        n_instance=None,
        name="Dummy",
        ios=None,
        parameters=None,
        command=None,
        time_to_sto=None,
        velocity_zero_window=None,
        time_for_velocity_zero=None,
        time_delay_for_deceleration=None,
        deceleration_limit=None,
        activate_sout=None,
        handler=handler,
    )

    handler.safety_functions = (sto_function, ss1_function_1, ss1_function_2)
    handler.get_function_instance.cache_clear()

    # Single instance of STOFunction
    assert handler.get_function_instance(STOFunction) is sto_function
    assert handler.get_function_instance(STOFunction, instance=1) is sto_function

    # Multiple instances of SS1Function
    with pytest.raises(ValueError) as error:
        # Must specify the instance
        handler.get_function_instance(SS1Function)
    assert (
        error.value.args[0]
        == "Multiple SS1Function instances found (2). Specify the instance number."
    )

    with pytest.raises(IndexError) as error:
        # Instance 0 does not exist
        handler.get_function_instance(SS1Function, instance=0)
    assert error.value.args[0] == "Master handler does not contain SS1Function instance 0"
    assert handler.get_function_instance(SS1Function, instance=1) is ss1_function_1
    assert handler.get_function_instance(SS1Function, instance=2) is ss1_function_2
    with pytest.raises(IndexError) as error:
        # Instance 3 does not exist
        handler.get_function_instance(SS1Function, instance=3)
    assert error.value.args[0] == "Master handler does not contain SS1Function instance 3"


@pytest.mark.fsoe_phase2
def test_sto_is_motion(sample_safe_ph2_xdfv3_dictionary: str):
    """Test is_motion of STOFunction."""
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    sto_instance = handler.sto_function()
    # STOFunction is not a motion function
    assert not sto_instance.is_motion()


@pytest.mark.fsoe_phase2
def test_ss2_activated_by(sample_safe_ph2_xdfv3_dictionary: str):
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    ss2_instance = handler.get_function_instance(SS2Function)
    si_instance = handler.safe_inputs_function()
    si_instance.map.set(3)
    assert si_instance in ss2_instance.activated_by()
    si_instance.map.set(0)
    assert ss2_instance.activated_by() == []
    for slp_func in handler.safety_functions_by_type()[SLPFunction]:
        process_image.insert_safety_function(slp_func)
        slp_func.error_reaction.set(0x66700101)
        assert slp_func in ss2_instance.activated_by()
        slp_func.error_reaction.set(0)
        assert ss2_instance.activated_by() == []


@pytest.mark.fsoe_phase2
def test_ss2_is_motion(sample_safe_ph2_xdfv3_dictionary: str):
    """Test is_motion of SS2Function."""
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    ss2_instance = handler.get_function_instance(SS2Function)
    # SS2Function is a motion function
    assert ss2_instance.is_motion()


@pytest.mark.fsoe_phase2
def test_sos_activated_by(sample_safe_ph2_xdfv3_dictionary: str):
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    sos_instance = handler.get_function_instance(SOSFunction)
    ss2_instance = handler.get_function_instance(SS2Function)
    assert sos_instance.activated_by() == []
    process_image.insert_safety_function(ss2_instance)
    assert ss2_instance in sos_instance.activated_by()


@pytest.mark.fsoe_phase2
def test_sout_activated_by(sample_safe_ph2_xdfv3_dictionary: str):
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    sout_instance = handler.get_function_instance(SOutFunction)
    sto_instance = handler.sto_function()
    ss1_instance = handler.ss1_function()
    si_instance = handler.safe_inputs_function()
    si_instance.map.set(0)
    sto_instance.activate_sout.set(0)
    assert sout_instance.activated_by() == []
    sto_instance.activate_sout.set(1717567489)
    assert sto_instance in sout_instance.activated_by()
    sto_instance.activate_sout.set(0)
    assert sout_instance.activated_by() == []
    si_instance.map.set(4)
    assert si_instance in sout_instance.activated_by()
    si_instance.map.set(0)
    assert sout_instance.activated_by() == []
    ss1_instance.activate_sout.set(1717567489)
    process_image.insert_safety_function(ss1_instance)
    assert ss1_instance in sout_instance.activated_by()
    ss1_instance.activate_sout.set(0)
    assert sout_instance.activated_by() == []


@pytest.mark.fsoe_phase2
def test_sout_activated_by_error_reaction(sample_safe_ph2_xdfv3_dictionary: str):
    """Test SOUT activated_by using the ErrorReactionParameter API.

    The activate SOUT parameters of STO and SS1 are set and cleared with
    ``set_safety_instance``, and it is checked that ``get_safety_instance`` returns
    the SOUT instance and that the SOUT is activated only while it is referenced.
    """
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    sout_instance = handler.get_function_instance(SOutFunction)
    sto_instance = handler.sto_function()
    ss1_instance = handler.ss1_function()
    si_instance = handler.safe_inputs_function()
    si_instance.map.set(0)
    sto_instance.activate_sout.set_safety_instance(None)
    assert sto_instance.activate_sout.get_safety_instance(handler) is None
    assert sout_instance.activated_by() == []
    sto_instance.activate_sout.set_safety_instance(sout_instance)
    assert sto_instance.activate_sout.get_safety_instance(handler) == sout_instance
    assert sto_instance in sout_instance.activated_by()
    sto_instance.activate_sout.set_safety_instance(None)
    assert sout_instance.activated_by() == []
    ss1_instance.activate_sout.set_safety_instance(sout_instance)
    assert ss1_instance.activate_sout.get_safety_instance(handler) == sout_instance
    process_image.insert_safety_function(ss1_instance)
    assert ss1_instance in sout_instance.activated_by()
    ss1_instance.activate_sout.set_safety_instance(None)
    assert sout_instance.activated_by() == []


@pytest.mark.fsoe_phase2
def test_sout_is_motion(sample_safe_ph2_xdfv3_dictionary: str):
    """Test is_motion of SOutFunction."""
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    sout_instance = handler.get_function_instance(SOutFunction)
    # SOutFunction is not a motion function
    assert not sout_instance.is_motion()


@pytest.mark.fsoe_phase2
def test_ss1_activated_by(sample_safe_ph2_xdfv3_dictionary: str):
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    ss1_instance = handler.ss1_function()
    si_instance = handler.safe_inputs_function()
    si_instance.map.set(2)
    assert si_instance in ss1_instance.activated_by()
    si_instance.map.set(0)
    assert ss1_instance.activated_by() == []
    activate_value = 0x66500101
    all_sfs = [
        *handler.safety_functions_by_type()[SLPFunction],
        *handler.safety_functions_by_type()[SSRFunction],
        *handler.safety_functions_by_type()[SLSFunction],
        *handler.safety_functions_by_type()[SLIFunction],
    ]
    for sf in all_sfs:
        process_image.insert_safety_function(sf)
        sf.error_reaction.set(activate_value)
        assert sf in ss1_instance.activated_by()
        sf.error_reaction.set(0)
        assert ss1_instance.activated_by() == []


@pytest.mark.fsoe_phase2
def test_ss1_activated_by_multiple(sample_safe_ph2_xdfv3_dictionary: str):
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    ss1_instance = handler.ss1_function()
    si_instance = handler.safe_inputs_function()
    si_instance.map.set(2)
    assert si_instance in ss1_instance.activated_by()
    si_instance.map.set(0)
    assert ss1_instance.activated_by() == []
    activate_value = 0x66500101
    slp_1 = handler.safety_functions_by_type()[SLPFunction][0]
    process_image.insert_safety_function(slp_1)
    slp_1.error_reaction.set(activate_value)
    ssr_3 = handler.safety_functions_by_type()[SSRFunction][2]
    process_image.insert_safety_function(ssr_3)
    ssr_3.error_reaction.set(activate_value)
    list_activated_by = ss1_instance.activated_by()
    assert len(list_activated_by) == 2
    assert slp_1 in list_activated_by
    assert ssr_3 in list_activated_by
    sls_8 = handler.safety_functions_by_type()[SLSFunction][7]
    process_image.insert_safety_function(sls_8)
    sls_8.error_reaction.set(activate_value)
    list_activated_by = ss1_instance.activated_by()
    assert len(list_activated_by) == 3
    assert slp_1 in list_activated_by
    assert ssr_3 in list_activated_by
    assert sls_8 in list_activated_by


@pytest.mark.fsoe_phase2
def test_ss1_activated_by_ignores_other_instances(
    sample_safe_ph2_xdfv3_two_instances_dictionary: str,
):
    """Check that SS1 instance 1 is only activated by SLP reactions targeting SS1 instance 1."""
    handler = MockHandler(sample_safe_ph2_xdfv3_two_instances_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    ss1_1_instance = handler.get_function_instance(SS1Function, instance=1)
    ss1_2_instance = handler.get_function_instance(SS1Function, instance=2)
    sto_instance = handler.get_function_instance(STOFunction)
    si_instance = handler.safe_inputs_function()
    si_instance.map.set(0)
    slp_1 = handler.safety_functions_by_type()[SLPFunction][0]
    process_image.insert_safety_function(slp_1)

    # Reactions targeting another SS1 instance must not activate SS1 instance 1
    slp_1.error_reaction.set_safety_instance(ss1_2_instance)
    assert ss1_1_instance.activated_by() == []
    # Reactions of another safety function type must not activate SS1
    slp_1.error_reaction.set_safety_instance(sto_instance)
    assert ss1_1_instance.activated_by() == []
    # Reaction targeting SS1 instance 1 activates it
    slp_1.error_reaction.set_safety_instance(ss1_1_instance)
    assert ss1_1_instance.activated_by() == [slp_1]


@pytest.mark.fsoe_phase2
def test_ss1_activated_by_matches_its_instance_number(
    sample_safe_ph2_xdfv3_two_instances_dictionary: str,
):
    """Check each SS1 instance is activated only by the reaction whose instance number matches."""
    handler = MockHandler(sample_safe_ph2_xdfv3_two_instances_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    ss1_1, ss1_2 = handler.safety_functions_by_type()[SS1Function]
    si_instance = handler.safe_inputs_function()
    si_instance.map.set(0)
    slp_1 = handler.safety_functions_by_type()[SLPFunction][0]
    process_image.insert_safety_function(slp_1)

    # Reaction targeting SS1 instance 2 activates only SS1 instance 2
    slp_1.error_reaction.set_safety_instance(ss1_2)
    assert ss1_2.activated_by() == [slp_1]
    assert ss1_1.activated_by() == []

    # Reaction targeting SS1 instance 1 activates only SS1 instance 1
    slp_1.error_reaction.set_safety_instance(ss1_1)
    assert ss1_1.activated_by() == [slp_1]
    assert ss1_2.activated_by() == []


@pytest.mark.fsoe_phase2
def test_ss2_activated_by_matches_its_instance_number(
    sample_safe_ph2_xdfv3_two_instances_dictionary: str,
):
    """Check each SS2 instance is activated only by the reaction whose instance number matches."""
    handler = MockHandler(sample_safe_ph2_xdfv3_two_instances_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    ss2_1, ss2_2 = handler.safety_functions_by_type()[SS2Function]
    si_instance = handler.safe_inputs_function()
    si_instance.map.set(0)
    slp_1 = handler.safety_functions_by_type()[SLPFunction][0]
    process_image.insert_safety_function(slp_1)

    # Reaction targeting SS2 instance 2 activates only SS2 instance 2
    slp_1.error_reaction.set_safety_instance(ss2_2)
    assert ss2_2.activated_by() == [slp_1]
    assert ss2_1.activated_by() == []

    # Reaction targeting SS2 instance 1 activates only SS2 instance 1
    slp_1.error_reaction.set_safety_instance(ss2_1)
    assert ss2_1.activated_by() == [slp_1]
    assert ss2_2.activated_by() == []


@pytest.mark.fsoe_phase2
def test_safe_inputs_map_activates_only_its_instance(
    sample_safe_ph2_xdfv3_two_instances_dictionary: str,
):
    """Check Safe Inputs map SSX_N activates only SS{X} instance N."""
    handler = MockHandler(sample_safe_ph2_xdfv3_two_instances_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    ss1_1, ss1_2 = handler.safety_functions_by_type()[SS1Function]
    ss2_1, ss2_2 = handler.safety_functions_by_type()[SS2Function]
    si_instance = handler.safe_inputs_function()

    si_instance.map.set(si_instance.SafeInputMap.SS1_2)
    assert ss1_2.activated_by() == [si_instance]
    assert ss1_1.activated_by() == []
    assert ss2_1.activated_by() == []
    assert ss2_2.activated_by() == []

    si_instance.map.set(si_instance.SafeInputMap.SS2_2)
    assert ss2_2.activated_by() == [si_instance]
    assert ss2_1.activated_by() == []
    assert ss1_1.activated_by() == []
    assert ss1_2.activated_by() == []

    si_instance.map.set(si_instance.SafeInputMap.SS1_1)
    assert ss1_1.activated_by() == [si_instance]
    assert ss1_2.activated_by() == []
    assert ss2_2.activated_by() == []

    si_instance.map.set(si_instance.SafeInputMap.SS2_1)
    assert ss2_1.activated_by() == [si_instance]
    assert ss2_2.activated_by() == []
    assert ss1_1.activated_by() == []


@pytest.mark.fsoe_phase2
def test_ss1_is_motion(sample_safe_ph2_xdfv3_dictionary: str):
    """Test is_motion and follows_custom_motion_rules of SS1Function."""
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    ss1_instance = handler.ss1_function()
    # SS1 follows custom motion rules, so its motion status depends on the parameters
    assert ss1_instance.follows_custom_motion_rules()
    # If deceleration limit is set to = 0, it is NOT a motion function
    assert not ss1_instance.is_motion()
    # If deceleration limit is set to != 0, it is a motion function
    ss1_instance.deceleration_limit.set(1000)
    assert ss1_instance.is_motion()


@pytest.mark.fsoe
def test_is_active_sos(sample_safe_ph2_xdfv3_dictionary: str) -> None:
    """Test is_active method of SOSFunction.

    The SOSFunction can be activated mapping itself or the SS2Function.
    """
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    sos_instance = handler.get_function_instance(SOSFunction)
    ss2_instance = handler.get_function_instance(SS2Function)
    # Initially not active
    assert not sos_instance.is_active()
    # Activated by SS2
    process_image.insert_safety_function(ss2_instance)
    assert sos_instance.is_active()
    # Unmap SS2, not active anymore
    process_image.unmap_safety_function(ss2_instance)
    assert not sos_instance.is_active()
    # Activated by itself
    process_image.insert_safety_function(sos_instance)
    assert sos_instance.is_active()


@pytest.mark.fsoe_phase2
def test_sos_is_motion(sample_safe_ph2_xdfv3_dictionary: str):
    """Test is_motion of SOSFunction."""
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    sos_instance = handler.get_function_instance(SOSFunction)
    # SOSFunction is a motion function
    assert sos_instance.is_motion()


@pytest.mark.fsoe
def test_is_active_sp(sample_safe_ph2_xdfv3_dictionary: str) -> None:
    """Test is_active method of SPFunction.

    The SPFunction can be activated via the feedback scenario parameter or mapping itself.
    """
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    sp_instance = handler.get_function_instance(SPFunction)
    feedback_scenario_param = handler.safety_parameters[sp_instance.FEEDBACK_SCENARIO_UID]
    # Initially not active
    feedback_scenario_param.set(0)
    assert not sp_instance.is_active()
    # Activated via feedback scenario
    feedback_scenario_param.set(1)
    assert sp_instance.is_active()
    # Unset feedback scenario, not active anymore
    feedback_scenario_param.set(0)
    assert not sp_instance.is_active()
    # Activated by itself
    process_image.insert_safety_function(sp_instance)
    assert sp_instance.is_active()


@pytest.mark.fsoe_phase2
def test_spf_is_motion(sample_safe_ph2_xdfv3_dictionary: str):
    """Test is_motion of SPFunction."""
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    sp_instance = handler.get_function_instance(SPFunction)
    # SPFunction is a motion function
    assert sp_instance.is_motion()


@pytest.mark.fsoe_phase2
def test_sh_is_motion(sample_safe_ph2_xdfv3_dictionary: str):
    """Test is_motion of SafeHomingFunction."""
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    sh_instance = handler.get_function_instance(SafeHomingFunction)
    # SafeHomingFunction is a motion function
    assert sh_instance.is_motion()


@pytest.mark.fsoe
def test_is_active_si(sample_safe_ph2_xdfv3_dictionary: str) -> None:
    """Test is_active method of SafeInputsFunction.

    The SafeInputsFunction can be activated setting map parameter or mapping itself.
    """
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    si_instance = handler.get_function_instance(SafeInputsFunction)
    # Initially not active
    si_instance.map.set(si_instance.SafeInputMap.NONE)
    assert not si_instance.is_active()
    # Activated via map parameter
    si_instance.map.set(si_instance.SafeInputMap.SS1)
    assert si_instance.is_active()
    # Unset map parameter, not active anymore
    si_instance.map.set(si_instance.SafeInputMap.NONE)
    assert not si_instance.is_active()
    # Activated by itself
    process_image.insert_safety_function(si_instance)
    assert si_instance.is_active()


@pytest.mark.fsoe_phase2
def test_si_is_motion(sample_safe_ph2_xdfv3_dictionary: str):
    """Test is_motion of SafeInputsFunction."""
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    si_instance = handler.get_function_instance(SafeInputsFunction)
    # SafeInputsFunction is not a motion function
    assert not si_instance.is_motion()


@pytest.mark.fsoe_phase2
def test_sv_is_motion(sample_safe_ph2_xdfv3_dictionary: str):
    """Test is_motion of SVFunction."""
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    sv_instance = handler.get_function_instance(SVFunction)
    # SVFunction is a motion function
    assert sv_instance.is_motion()


@pytest.mark.fsoe_phase2
def test_sls_is_motion(sample_safe_ph2_xdfv3_dictionary: str):
    """Test is_motion of SLSFunction."""
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    sls_instance = handler.get_function_instance(SLSFunction, instance=1)
    # SLSFunction is a motion function
    assert sls_instance.is_motion()


@pytest.mark.fsoe_phase2
def test_ssr_is_motion(sample_safe_ph2_xdfv3_dictionary: str):
    """Test is_motion of SSRFunction."""
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    ssr_instance = handler.get_function_instance(SSRFunction, instance=1)
    # SSRFunction is a motion function
    assert ssr_instance.is_motion()


@pytest.mark.fsoe_phase2
def test_slp_is_motion(sample_safe_ph2_xdfv3_dictionary: str):
    """Test is_motion of SLPFunction."""
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    slp_instance = handler.get_function_instance(SLPFunction, instance=1)
    # SLPFunction is a motion function
    assert slp_instance.is_motion()


@pytest.mark.fsoe_phase2
def test_sdi_is_motion(sample_safe_ph2_xdfv3_dictionary: str):
    """Test is_motion of SDIFunction."""
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    sdi_instance = handler.get_function_instance(SDIFunction, instance=1)
    # SDIFunction is a motion function
    assert sdi_instance.is_motion()


@pytest.mark.fsoe_phase2
def test_sli_is_motion(sample_safe_ph2_xdfv3_dictionary: str):
    """Test is_motion of SLIFunction."""
    handler = MockHandler(sample_safe_ph2_xdfv3_dictionary, 0x3B00003)
    process_image = ProcessImage.empty(handler.dictionary)
    handler.set_process_image(process_image)
    sli_instance = handler.get_function_instance(SLIFunction, instance=1)
    # SLIFunction is a motion function
    assert sli_instance.is_motion()


@pytest.mark.fsoe
def test_no_safety_function_instances(
    mc_with_fsoe: tuple["MotionController", "FSoEMasterHandler"],
) -> None:
    _, handler = mc_with_fsoe

    handler.safety_functions = ()
    handler.get_function_instance.cache_clear()

    with pytest.raises(
        ValueError, match="Master handler does not contain any STOFunction instance"
    ):
        handler.get_function_instance(STOFunction)
