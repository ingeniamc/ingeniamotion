import dataclasses
from collections.abc import Iterator
from dataclasses import dataclass
from enum import IntEnum
from typing import TYPE_CHECKING, ClassVar, Optional, TypeVar, Union, get_args, get_origin

from typing_extensions import override

from ingeniamotion.fsoe_master.fsoe import (
    FSoEDictionaryItem,
    FSoEDictionaryItemInput,
    FSoEDictionaryItemInputOutput,
)
from ingeniamotion.fsoe_master.parameters import PARAM_VALUE_TYPE, SafetyParameter

if TYPE_CHECKING:
    from ingeniamotion.fsoe_master.handler import FSoEMasterHandler

__all__ = [
    "SafeHomingFunction",
    "SafeInputsFunction",
    "SafetyFunction",
    "SLPFunction",
    "SLSFunction",
    "SOSFunction",
    "SOutFunction",
    "SPFunction",
    "SS1Function",
    "SS2Function",
    "SSRFunction",
    "STOFunction",
    "SVFunction",
    "SDIFunction",
    "SLIFunction",
]


@dataclass(frozen=True)
class SafetyFieldMetadata:
    """Metadata for safety fields.

    Can either represent a prototype for a field (with placeholders in the UID),
    or a specific instance (with concrete values in the UID).

    Attributes:
        uid: Unique identifier for the safety field.
            May include an instance index, e.g. `FSOE_SS1_{i}`.
        display_name: Name of the safety field for documentation and display.
        attr_name: Attribute name of the field in the SafetyFunction class.
    """

    uid: str
    display_name: str
    attr_name: str


def safety_field(uid: str, display_name: str):  # type: ignore[no-untyped-def]
    """Create a dataclass field with metadata for safety functions.

    Args:
        uid: Unique identifier of the register associated with the field.
            May include an instance index, e.g. `FSOE_SS1_{i}`.

        display_name: Name of the field for documentation and display.

    Returns:
        dataclass field with safety metadata
    """
    return dataclasses.field(metadata={"uid": uid, "display_name": display_name})


def is_optional(field_type: type) -> tuple[bool, type]:
    """Check if a field type is Optional and get the internal type.

    Returns:
        A tuple with a boolean indicating if the field is Optional,
        and the internal type if it is Optional, or the original type if not.
    """
    is_optional = get_origin(field_type) is Optional or (
        get_origin(field_type) is Union and type(None) in get_args(field_type)
    )

    if not is_optional:
        return False, field_type

    internal_type = next(x for x in get_args(field_type) if x is not None)
    return True, internal_type


@dataclass()
class SafetyFunction:
    """Base class for Safety Functions.

    Wraps input/output items and parameters used by the FSoE Master handler.
    """

    n_instance: Optional[int]
    """Number of instances of the safety function, if applicable."""

    name: str
    """Name of the safety function.
    In the class var it may include an instance index, e.g. `Safe Stop {i}`."""

    ios: dict[SafetyFieldMetadata, FSoEDictionaryItem]
    parameters: dict[SafetyFieldMetadata, SafetyParameter]
    handler: "FSoEMasterHandler"

    _HEX_INDEX: ClassVar[Optional[int]] = None
    """Hex index identifying the error reaction value of this function type.
    Defined by the subclasses that can be targeted by an error reaction."""
    _HEX_INDEX_MASK: ClassVar[int] = 0xFFFF0000
    _HEX_INDEX_SHIFT: ClassVar[int] = 16
    _INSTANCE_MASK: ClassVar[int] = 0xFF00
    _INSTANCE_SHIFT: ClassVar[int] = 8
    _COMMAND_SIZE_BITS: ClassVar[int] = 0x01

    @classmethod
    def _error_reaction_value(cls, instance: int) -> int:
        """Build the error reaction value targeting this function type and instance.

        Args:
            instance: Instance index of the target safety function.

        Returns:
            The error reaction value encoding the hex index, instance and sub-index.

        Raises:
            NotImplementedError: If the class does not define `_HEX_INDEX`.
        """
        if cls._HEX_INDEX is None:
            raise NotImplementedError(f"{cls.__name__} does not define _HEX_INDEX")
        return (
            (cls._HEX_INDEX << cls._HEX_INDEX_SHIFT)
            | (instance << cls._INSTANCE_SHIFT)
            | cls._COMMAND_SIZE_BITS
        )

    def activated_by(self) -> list["SafetyFunction"]:
        """Get the safety function that activates this function, if any.

        Returns:
            The safety function that activates this function, or None if not activated by any.
        """
        return []

    def _is_error_reaction_for_this_instance(self, error_reaction: PARAM_VALUE_TYPE) -> bool:
        """Check if an error reaction value targets this instance with this function's reaction.

        Returns:
            True if the error reaction targets this instance, False otherwise.
        """
        value = int(error_reaction)
        hex_index = (value & self._HEX_INDEX_MASK) >> self._HEX_INDEX_SHIFT
        instance = (value & self._INSTANCE_MASK) >> self._INSTANCE_SHIFT
        return hex_index == self._HEX_INDEX and instance == (self.n_instance or 0)

    def _custom_activate_rules(self) -> bool:
        """Custom rules to determine if the safety function is active.

        Returns:
            True if the safety function is active, False otherwise.
        """
        return False

    def is_active(self) -> bool:
        """Check if the safety function is currently active.

        Returns:
            True if the safety function is active, False otherwise.
        """
        process_image = self.handler.process_image
        if process_image.is_safety_function_mapped(self, strict=True):
            return True
        if self.activated_by():
            return True
        return self._custom_activate_rules()

    def is_mapped(self) -> bool:
        """Check if the safety function is mapped in the process image.

        Returns:
            True if the safety function is mapped, False otherwise.
        """
        process_image = self.handler.process_image
        return process_image.is_safety_function_mapped(self, strict=False)

    def is_motion(self) -> bool:
        """Check if the safety function is a motion-related function.

        To be overridden by motion-related safety functions, e.g. Safe Stop or SafeLimitedPosition.

        Returns:
            True if the safety function is a motion-related function, False otherwise.
        """
        return False

    def follows_custom_motion_rules(self) -> bool:
        """Defines if is_motion follows custom motion-related rules.

        This base implementation does not apply any custom rules and always returns ``False``.
        Subclasses may override this method to indicate that a safety function will be
        treated as motion-related according to application-specific criteria.

        Returns:
            ``True`` if, according to custom rules in an override, ``False`` otherwise.
            Default implementation returns ``False``.
        """
        return False

    @classmethod
    def for_handler(cls, handler: "FSoEMasterHandler") -> Iterator["SafetyFunction"]:
        """Get the safety function instances for a given FSoE master handler.

        Yields:
            All safety function instances available for the handler.
        """
        yield from STOFunction._explore_instances(handler)
        yield from SS1Function._explore_instances(handler)
        yield from SafeInputsFunction._explore_instances(handler)
        yield from SOSFunction._explore_instances(handler)
        yield from SS2Function._explore_instances(handler)
        yield from SOutFunction._explore_instances(handler)
        yield from SPFunction._explore_instances(handler)
        yield from SVFunction._explore_instances(handler)
        yield from SafeHomingFunction._explore_instances(handler)
        yield from SLSFunction._explore_instances(handler)
        yield from SSRFunction._explore_instances(handler)
        yield from SLPFunction._explore_instances(handler)
        yield from SDIFunction._explore_instances(handler)
        yield from SLIFunction._explore_instances(handler)

    @classmethod
    def _create_instance(
        cls, handler: "FSoEMasterHandler", n_instance: Optional[int] = None
    ) -> Iterator["SafetyFunction"]:
        """Create an instance of the safety function.

        Args:
            handler: The FSoE master handler to use.
            n_instance: The instance index to use for the safety function.
                Formatted into the UID if provided.
                If not the function is assumed to be single-instance.

        Yields:
            Iterator[SafetyFunction]: An iterator yielding the safety function instance.

        Raises:
            KeyError: If the required input/output items
                or parameters are not found in the handler's dictionary.
        """
        ios: dict[SafetyFieldMetadata, Optional[FSoEDictionaryItem]] = {}
        parameters: dict[SafetyFieldMetadata, Optional[SafetyParameter]] = {}
        for field in dataclasses.fields(cls):
            metadata_dict = field.metadata.copy()
            if "uid" not in metadata_dict:
                continue

            if n_instance is not None:
                metadata_dict["uid"] = metadata_dict["uid"].format(i=n_instance)

            metadata = SafetyFieldMetadata(**metadata_dict, attr_name=field.name)

            optional, field_type = is_optional(field.type)

            if field_type == FSoEDictionaryItemInputOutput:
                ios[metadata] = cls._get_input_output(handler, metadata.uid, optional)
            elif field_type == FSoEDictionaryItemInput:
                ios[metadata] = cls._get_input(handler, metadata.uid, optional)
            elif field_type == SafetyParameter:
                parameters[metadata] = cls._get_parameter(handler, metadata.uid, optional)

        name = cls.name.format(i=n_instance) if n_instance else cls.name

        yield cls(
            n_instance=n_instance,
            name=name,
            ios={metadata: io for metadata, io in ios.items() if io is not None},
            parameters={
                metadata: parameter
                for metadata, parameter in parameters.items()
                if parameter is not None
            },
            handler=handler,
            **{field.attr_name: io for field, io in ios.items()},
            **{field.attr_name: parameter for field, parameter in parameters.items()},
        )

    @classmethod
    def _explore_instances(cls, handler: "FSoEMasterHandler") -> Iterator["SafetyFunction"]:
        """Explore instances of the safety function.

        Tries to create instances of each safety functions according to the availability of
        the input/output items and parameters in the handler's dictionary.

        Yields:
            int: Instances of the safety function available for the handler.
        """
        # Check if the instance is single-instance
        try:
            yield from cls._create_instance(handler)
            return
        except KeyError:
            pass

        # If not single-instance, explore instances until a KeyError is raised.
        i = 1
        try:
            while True:
                yield from cls._create_instance(handler, n_instance=i)
                i += 1
        except KeyError:
            return

    @classmethod
    def _get_input_output(
        cls, handler: "FSoEMasterHandler", uid: str, optional: bool
    ) -> Optional[FSoEDictionaryItemInputOutput]:
        """Get the input/output item from the handler's dictionary.

        Args:
            handler: The FSoE master handler to use.
            uid: The unique identifier of the input/output item.
            optional: Whether the item is optional or required.

        Returns:
            FSoEDictionaryItemInputOutput: The required input/output item.

        Raises:
            KeyError: if the item is not found.
            TypeError: if the item is not of type FSoEDictionaryItemInputOutput.
        """
        item = handler.dictionary.name_map.get(uid)
        if not optional:
            if item is None:
                raise KeyError(f"Dictionary item {uid} not found in the handler's dictionary")
            if not isinstance(item, FSoEDictionaryItemInputOutput):
                raise TypeError(
                    f"Expected DictionaryItemInputOutput {uid} "
                    f"on the safe dictionary, got {type(item)}"
                )
        return item

    @classmethod
    def _get_input(
        cls, handler: "FSoEMasterHandler", uid: str, optional: bool
    ) -> Optional[FSoEDictionaryItemInput]:
        """Get the input item from the handler's dictionary.

        Args:
            handler: The FSoE master handler to use.
            uid: The unique identifier of the input item.
            optional: Whether the item is optional or required.

        Returns:
            FSoEDictionaryItemInput: The required input item.

        Raises:
            KeyError: if the item is not found.
            TypeError: if the item is not of type FSoEDictionaryItemInput.
        """
        item = handler.dictionary.name_map.get(uid)
        if not optional:
            if item is None:
                raise KeyError(f"Dictionary item {uid} not found in the handler's dictionary")
            if not isinstance(item, FSoEDictionaryItemInput):
                raise TypeError(
                    f"Expected DictionaryItemInput {uid} on the safe dictionary, got {type(item)}"
                )
        return item

    @classmethod
    def _get_parameter(
        cls, handler: "FSoEMasterHandler", uid: str, optional: bool
    ) -> Optional[SafetyParameter]:
        """Get the parameter from the handler's safety parameters.

        Args:
            handler: The FSoE master handler to use.
            uid: The unique identifier of the safety parameter.
            optional: Whether the parameter is optional or required.

        Returns:
            SafetyParameter: The required safety parameter.

        Raises:
             KeyError: if the parameter is not found.
        """
        param = handler.safety_parameters.get(uid, None)
        if not optional and uid not in handler.safety_parameters:
            raise KeyError(f"Safety parameter {uid} not found in the handler's safety parameters")

        return param


SFT = TypeVar("SFT", bound="SafetyFunction")


@dataclass()
class STOFunction(SafetyFunction):
    """Safe Torque Off Safety Function."""

    name = "Safe Torque Off"

    COMMAND_UID = "FSOE_STO"
    _HEX_INDEX = 0x6640

    command: FSoEDictionaryItemInputOutput = safety_field(uid=COMMAND_UID, display_name="Command")
    activate_sout: Optional[SafetyParameter] = safety_field(
        uid="FSOE_STO_ACTIVATE_SOUT", display_name="Activate SOUT"
    )

    class ActiveSOUT(IntEnum):
        """Enum for the Activate SOUT parameter in the STO function."""

        DISABLED = 0
        ENABLED = 0x66600001


@dataclass()
class SS1Function(SafetyFunction):
    """Safe Stop 1 Safety Function."""

    name = "Safe Stop 1 instance {i}"

    COMMAND_UID = "FSOE_SS1_{i}"

    command: FSoEDictionaryItemInputOutput = safety_field(uid=COMMAND_UID, display_name="Command")
    time_to_sto: SafetyParameter = safety_field(
        uid="FSOE_SS1_TIME_TO_STO_{i}", display_name="Time to STO"
    )
    velocity_zero_window: Optional[SafetyParameter] = safety_field(
        uid="FSOE_SS1_VEL_ZERO_WINDOW_{i}", display_name="Velocity Zero Window"
    )
    time_for_velocity_zero: Optional[SafetyParameter] = safety_field(
        uid="FSOE_SS1_TIME_FOR_VEL_ZERO_{i}", display_name="Time for Velocity Zero"
    )

    time_delay_for_deceleration: Optional[SafetyParameter] = safety_field(
        "FSOE_SS1_TIME_DELAY_DEC_{i}", display_name="Time Delay for Deceleration"
    )
    deceleration_limit: Optional[SafetyParameter] = safety_field(
        uid="FSOE_SS1_DEC_LIMIT_{i}", display_name="Deceleration Limit"
    )
    activate_sout: Optional[SafetyParameter] = safety_field(
        uid="FSOE_SS1_ACTIVATE_SOUT_{i}", display_name="Activate SOUT"
    )

    class ActiveSOUT(IntEnum):
        """Enum for the Activate SOUT parameter in the STO function."""

        DISABLED = 0
        ENABLED = 0x66600001

    _HEX_INDEX = 0x6650

    @override
    def activated_by(self) -> list[SafetyFunction]:
        sf_list: list[SafetyFunction] = []
        process_image = self.handler.process_image
        si_function: SafeInputsFunction = self.handler.safe_inputs_function()
        if si_function.safe_input_activates(self):
            sf_list.append(si_function)
        sf_list.extend(
            slp_function
            for slp_function in self.handler.get_function_instances(SLPFunction)
            if (
                process_image.is_safety_function_mapped(slp_function, strict=True)
                or slp_function.activated_by() != []
            )
            and self._is_error_reaction_for_this_instance(slp_function.error_reaction.get())
        )
        sf_list.extend(
            ssr_function
            for ssr_function in self.handler.get_function_instances(SSRFunction)
            if (
                process_image.is_safety_function_mapped(ssr_function, strict=True)
                or ssr_function.activated_by() != []
            )
            and self._is_error_reaction_for_this_instance(ssr_function.error_reaction.get())
        )
        sf_list.extend(
            sls_function
            for sls_function in self.handler.get_function_instances(SLSFunction)
            if (
                process_image.is_safety_function_mapped(sls_function, strict=True)
                or sls_function.activated_by() != []
            )
            and self._is_error_reaction_for_this_instance(sls_function.error_reaction.get())
        )
        sf_list.extend(
            sli_function
            for sli_function in self.handler.get_function_instances(SLIFunction)
            if (
                process_image.is_safety_function_mapped(sli_function, strict=True)
                or sli_function.activated_by() != []
            )
            and self._is_error_reaction_for_this_instance(sli_function.error_reaction.get())
        )
        return sf_list

    @override
    def is_motion(self) -> bool:
        # If Function is in Deceleration mode -> it is a motion function,
        # otherwise it is a stop function without motion (SS1 with time to STO but no deceleration)
        if self.deceleration_limit is None:
            return False
        return bool(self.deceleration_limit.get())

    @override
    def follows_custom_motion_rules(self) -> bool:
        # If Function is in Deceleration mode -> it is a motion function,
        # otherwise it is a stop function without motion (SS1 with time to STO but no deceleration)
        return True


@dataclass()
class SafeInputsFunction(SafetyFunction):
    """Safe Inputs Safety Function."""

    name = "Safe Inputs"

    SAFE_INPUTS_UID = "FSOE_SAFE_INPUTS_VALUE"
    value: FSoEDictionaryItemInput = safety_field(uid=SAFE_INPUTS_UID, display_name="Value")
    map: SafetyParameter = safety_field(uid="FSOE_SAFE_INPUTS_MAP", display_name="Map")

    class SafeInputMap(IntEnum):
        """Enum for the Safe Inputs map parameter."""

        NONE = 0
        STO = 1
        SS1 = 2
        SS1_1 = 2
        SS2 = 3
        SS2_1 = 3
        SOUT = 4
        SS1_2 = 5
        SS1_3 = 6
        SS1_4 = 7
        SS2_2 = 8
        SS2_3 = 9
        SS2_4 = 10

    def _custom_activate_rules(self) -> bool:
        return self.map.get() != self.SafeInputMap.NONE

    def safe_input_activates(self, function: SafetyFunction) -> bool:
        """Check if the Safe Input map activates a specific safety function instance.

        Args:
            function: Safety function instance to check, e.g. SS1 instance 2.
                Single-instance functions (STO, SOUT) are considered instance 0.

        Returns:
            True if the map value targets the given function instance, False otherwise.
        """
        maps: dict[tuple[type[SafetyFunction], int], SafeInputsFunction.SafeInputMap] = {
            (STOFunction, 0): self.SafeInputMap.STO,
            (SOutFunction, 0): self.SafeInputMap.SOUT,
            (SS1Function, 1): self.SafeInputMap.SS1_1,
            (SS1Function, 2): self.SafeInputMap.SS1_2,
            (SS1Function, 3): self.SafeInputMap.SS1_3,
            (SS1Function, 4): self.SafeInputMap.SS1_4,
            (SS2Function, 1): self.SafeInputMap.SS2_1,
            (SS2Function, 2): self.SafeInputMap.SS2_2,
            (SS2Function, 3): self.SafeInputMap.SS2_3,
            (SS2Function, 4): self.SafeInputMap.SS2_4,
        }
        target = maps.get((type(function), function.n_instance or 0))
        return target is not None and self.map.get() == target


@dataclass()
class SOSFunction(SafetyFunction):
    """Safe Operation Stop Safety Function."""

    name = "Safe Operation Stop instance {i}"

    command: FSoEDictionaryItemInputOutput = safety_field(
        uid="FSOE_SOS_{i}", display_name="Command"
    )
    position_zero_window: SafetyParameter = safety_field(
        uid="FSOE_SOS_POS_ZERO_WINDOW_{i}", display_name="Position Zero Window"
    )
    velocity_zero_window: SafetyParameter = safety_field(
        uid="FSOE_SOS_VEL_ZERO_WINDOW_{i}", display_name="Velocity Zero Window"
    )

    @override
    def activated_by(self) -> list[SafetyFunction]:
        sf_list: list[SafetyFunction] = []
        process_image = self.handler.process_image
        try:
            ss2_instance = self.handler.get_function_instance(SS2Function, instance=self.n_instance)
        except IndexError as error:
            raise ValueError(
                f"{self.name} has no matching SS2 instance {self.n_instance}. "
                "Each SOS instance must have a corresponding SS2 instance."
            ) from error
        if (
            process_image.is_safety_function_mapped(ss2_instance, strict=True)
            or ss2_instance.activated_by() != []
        ):
            sf_list.append(ss2_instance)
        return sf_list

    @override
    def is_motion(self) -> bool:
        return True


@dataclass()
class SS2Function(SafetyFunction):
    """Safe Stop 2 Safety Function."""

    name = "Safe Stop 2 instance {i}"

    command: FSoEDictionaryItemInputOutput = safety_field(
        uid="FSOE_SS2_{i}", display_name="Command"
    )
    time_for_velocity_zero: SafetyParameter = safety_field(
        uid="FSOE_SS2_TIME_FOR_VEL_ZERO_{i}", display_name="Time for Velocity Zero"
    )
    time_to_sos: SafetyParameter = safety_field(
        uid="FSOE_SS2_TIME_TO_SOS_{i}", display_name="Time to SOS"
    )
    deceleration_limit: SafetyParameter = safety_field(
        uid="FSOE_SS2_DEC_LIMIT_{i}", display_name="Deceleration Limit"
    )
    time_delay_deceleration_limit: SafetyParameter = safety_field(
        uid="FSOE_SS2_TIME_DELAY_DEC_{i}", display_name="Time Delay Deceleration Limit"
    )
    error_reaction: SafetyParameter = safety_field(
        uid="FSOE_SS2_ERROR_REACTION_{i}", display_name="Error Reaction"
    )

    class ErrorReaction(IntEnum):
        """Enum for the Error Reaction parameter in the SS2 function."""

        NONE = 0
        STO = STOFunction._error_reaction_value(0)

    _HEX_INDEX = 0x6670

    @override
    def activated_by(self) -> list[SafetyFunction]:
        sf_list: list[SafetyFunction] = []
        process_image = self.handler.process_image
        si_function: SafeInputsFunction = self.handler.safe_inputs_function()
        if si_function.safe_input_activates(self):
            sf_list.append(si_function)
        sf_list.extend(
            slp_function
            for slp_function in self.handler.get_function_instances(SLPFunction)
            if (
                process_image.is_safety_function_mapped(slp_function, strict=True)
                or slp_function.activated_by() != []
            )
            and self._is_error_reaction_for_this_instance(slp_function.error_reaction.get())
        )
        return sf_list

    @override
    def is_motion(self) -> bool:
        return True


@dataclass()
class SOutFunction(SafetyFunction):
    """Safe Output Safety Function."""

    name = "Safe Output"

    command: FSoEDictionaryItemInputOutput = safety_field(uid="FSOE_SOUT", display_name="Command")
    brake_time_delay: SafetyParameter = safety_field(
        uid="FSOE_SOUT_BRAKE_TIME_DELAY", display_name="Electromechanical delay for a brake"
    )
    sout_disable: SafetyParameter = safety_field(
        uid="FSOE_SOUT_DISABLE", display_name="Disables the SOUT functionality"
    )

    @override
    def activated_by(self) -> list[SafetyFunction]:
        sf_list: list[SafetyFunction] = []
        process_image = self.handler.process_image
        sto_function: STOFunction = self.handler.sto_function()
        if (
            sto_function.activate_sout is not None
            and sto_function.activate_sout.get() == STOFunction.ActiveSOUT.ENABLED
        ):
            sf_list.append(sto_function)
        si_function: SafeInputsFunction = self.handler.safe_inputs_function()
        if si_function.safe_input_activates(self):
            sf_list.append(si_function)
        ss1_functions: list[SS1Function] = self.handler.get_function_instances(SS1Function)
        sf_list.extend(
            ss1_function
            for ss1_function in ss1_functions
            if (
                process_image.is_safety_function_mapped(ss1_function)
                or ss1_function.activated_by() != []
            )
            and (
                ss1_function.activate_sout is not None
                and ss1_function.activate_sout.get() == SS1Function.ActiveSOUT.ENABLED
            )
        )
        return sf_list


@dataclass()
class SPFunction(SafetyFunction):
    """Safe Position Safety Function."""

    name = "Safe Position"

    value: FSoEDictionaryItemInput = safety_field(uid="FSOE_SAFE_POSITION", display_name="Value")
    tolerance: SafetyParameter = safety_field(
        uid="FSOE_POSITION_TOLERANCE", display_name="Tolerance"
    )

    FEEDBACK_SCENARIO_UID = "FSOE_FEEDBACK_SCENARIO"
    FEEDBACK_SCENARIO_NONE = 0

    def _custom_activate_rules(self) -> bool:
        feedback_scenario = self.handler.safety_parameters[self.FEEDBACK_SCENARIO_UID].get()
        return feedback_scenario != self.FEEDBACK_SCENARIO_NONE

    @override
    def is_motion(self) -> bool:
        return True


@dataclass()
class SVFunction(SafetyFunction):
    """Safe Velocity Safety Function."""

    name = "Safe Velocity"

    value: FSoEDictionaryItemInput = safety_field("FSOE_SAFE_VELOCITY", display_name="Value")

    @override
    def is_motion(self) -> bool:
        return True


@dataclass()
class SafeHomingFunction(SafetyFunction):
    """Safe Homing Safety Function."""

    name = "Safe Homing"

    command: FSoEDictionaryItemInputOutput = safety_field(
        uid="FSOE_SAFE_HOMING", display_name="Command"
    )
    homing_ref: SafetyParameter = safety_field(
        uid="FSOE_SAFE_HOMING_REFERENCE", display_name="Reference"
    )

    @override
    def is_motion(self) -> bool:
        return True


@dataclass()
class SLSFunction(SafetyFunction):
    """Safe Limited Speed Safety Function."""

    name = "Safe Limited Speed instance {i}"

    command: FSoEDictionaryItemInputOutput = safety_field(
        uid="FSOE_SLS_CMD_{i}", display_name="Command"
    )
    velocity_limit: SafetyParameter = safety_field(
        uid="FSOE_SLS_VELOCITY_LIMIT_{i}", display_name="Limit"
    )
    error_reaction: SafetyParameter = safety_field(
        uid="FSOE_SLS_ERROR_REACTION_{i}", display_name="Error Reaction"
    )

    class ErrorReaction(IntEnum):
        """Enum for the Error Reaction parameter in the SLS function."""

        NONE = 0
        STO = STOFunction._error_reaction_value(0)
        SS1 = SS1Function._error_reaction_value(1)
        SS1_1 = SS1Function._error_reaction_value(1)
        SS1_2 = SS1Function._error_reaction_value(2)
        SS1_3 = SS1Function._error_reaction_value(3)
        SS1_4 = SS1Function._error_reaction_value(4)

    @override
    def is_motion(self) -> bool:
        return True


@dataclass()
class SSRFunction(SafetyFunction):
    """Safe Speed Range Safety Function."""

    name = "Safe Speed Range instance {i}"

    command: FSoEDictionaryItemInputOutput = safety_field(
        uid="FSOE_SSR_COMMAND_{i}", display_name="Command"
    )
    upper_limit: SafetyParameter = safety_field(
        uid="FSOE_SSR_UPPER_LIMIT_{i}", display_name="Upper Limit"
    )
    lower_limit: SafetyParameter = safety_field(
        uid="FSOE_SSR_LOWER_LIMIT_{i}", display_name="Lower Limit"
    )
    error_reaction: SafetyParameter = safety_field(
        uid="FSOE_SSR_ERROR_REACTION_{i}", display_name="Error Reaction"
    )

    class ErrorReaction(IntEnum):
        """Enum for the Error Reaction parameter in the SSR function."""

        NONE = 0
        STO = STOFunction._error_reaction_value(0)
        SS1 = SS1Function._error_reaction_value(1)
        SS1_1 = SS1Function._error_reaction_value(1)
        SS1_2 = SS1Function._error_reaction_value(2)
        SS1_3 = SS1Function._error_reaction_value(3)
        SS1_4 = SS1Function._error_reaction_value(4)

    @override
    def is_motion(self) -> bool:
        return True


@dataclass()
class SLPFunction(SafetyFunction):
    """Safe Limited Position Safety Function."""

    name = "Safe Limited Position instance {i}"

    command: FSoEDictionaryItemInputOutput = safety_field(
        uid="FSOE_SLP_COMMAND_{i}", display_name="Command"
    )
    upper_limit: SafetyParameter = safety_field(
        uid="FSOE_SLP_UPPER_LIMIT_{i}", display_name="Upper Limit"
    )
    lower_limit: SafetyParameter = safety_field(
        uid="FSOE_SLP_LOWER_LIMIT_{i}", display_name="Lower Limit"
    )
    error_reaction: SafetyParameter = safety_field(
        uid="FSOE_SLP_ERROR_REACTION_{i}", display_name="Error Reaction"
    )

    class ErrorReaction(IntEnum):
        """Enum for the Error Reaction parameter in the SLI function."""

        NONE = 0
        STO = STOFunction._error_reaction_value(0)
        SS1 = SS1Function._error_reaction_value(1)
        SS1_1 = SS1Function._error_reaction_value(1)
        SS1_2 = SS1Function._error_reaction_value(2)
        SS1_3 = SS1Function._error_reaction_value(3)
        SS1_4 = SS1Function._error_reaction_value(4)
        SS2 = SS2Function._error_reaction_value(1)
        SS2_1 = SS2Function._error_reaction_value(1)
        SS2_2 = SS2Function._error_reaction_value(2)
        SS2_3 = SS2Function._error_reaction_value(3)
        SS2_4 = SS2Function._error_reaction_value(4)

    @override
    def is_motion(self) -> bool:
        return True


@dataclass()
class SDIFunction(SafetyFunction):
    """Safe Direction Safety Function."""

    name = "Safe Direction"

    command_positive: FSoEDictionaryItemInputOutput = safety_field(
        uid="FSOE_SDI_P", display_name="Command Positive"
    )
    command_negative: FSoEDictionaryItemInputOutput = safety_field(
        uid="FSOE_SDI_N", display_name="Command Negative"
    )
    pos_zero_window: SafetyParameter = safety_field(
        uid="FSOE_SDI_POS_ZERO_WINDOW", display_name="Position Zero Window"
    )

    @override
    def is_motion(self) -> bool:
        return True


@dataclass()
class SLIFunction(SafetyFunction):
    """Safe Limited Increment Safety Function."""

    name = "Safe Limited Increment instance {i}"

    command: FSoEDictionaryItemInputOutput = safety_field(
        uid="FSOE_SLI_COMMAND_{i}", display_name="Command"
    )
    upper_limit: SafetyParameter = safety_field(
        uid="FSOE_SLI_UPPER_LIMIT_{i}", display_name="Upper Limit"
    )
    lower_limit: SafetyParameter = safety_field(
        uid="FSOE_SLI_LOWER_LIMIT_{i}", display_name="Lower Limit"
    )
    error_reaction: SafetyParameter = safety_field(
        uid="FSOE_SLI_ERROR_REACTION_{i}", display_name="Error Reaction"
    )

    class ErrorReaction(IntEnum):
        """Enum for the Error Reaction parameter in the SLI function."""

        NONE = 0
        STO = STOFunction._error_reaction_value(0)
        SS1 = SS1Function._error_reaction_value(1)
        SS1_1 = SS1Function._error_reaction_value(1)
        SS1_2 = SS1Function._error_reaction_value(2)
        SS1_3 = SS1Function._error_reaction_value(3)
        SS1_4 = SS1Function._error_reaction_value(4)

    @override
    def is_motion(self) -> bool:
        return True
