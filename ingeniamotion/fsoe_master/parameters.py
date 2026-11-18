from typing import TYPE_CHECKING, Final, Optional

from ingenialink import RegDtype
from ingenialink.ethercat.register import EthercatRegister
from typing_extensions import override

from ingeniamotion.fsoe_master.fsoe import FSoEApplicationParameter, FSoEDataType

if TYPE_CHECKING:
    from ingenialink.ethercat.servo import EthercatServo

    from ingeniamotion.fsoe_master.handler import FSoEMasterHandler
    from ingeniamotion.fsoe_master.safety_functions import SafetyFunctionWithCommand


__all__ = ["SafetyParameter", "SafetyParameterDirectValidation"]

PARAM_VALUE_TYPE = int | float | str | bytes


class SafetyParameter:
    """Safety Parameter.

    Represents a parameter that modifies how the safety application works.

    Base class is used for modules that use SRA CRC Check mechanism.
    """

    def __init__(self, register: "EthercatRegister", servo: "EthercatServo"):
        self.__register = register
        self.__servo = servo
        self._dictionary = servo.dictionary
        self.__value = servo.read(register)

    @property
    def register(self) -> "EthercatRegister":
        """The register associated with the safety parameter."""
        return self.__register

    def get(self) -> PARAM_VALUE_TYPE:
        """Get the value of the safety parameter.

        Returns:
            The value of the safety parameter.
        """
        return self.__value

    def set(self, value: PARAM_VALUE_TYPE) -> None:
        """Set the value of the safety parameter."""
        self.__servo.write(self.__register, value)
        self.__value = value

    def is_mismatched(self) -> tuple[bool, PARAM_VALUE_TYPE, PARAM_VALUE_TYPE]:
        """Check if the safety parameter value is mismatched.

        Returns:
            A tuple with a boolean indicating if the value is mismatched,
            the master parameter value, and the value on the slave,
        """
        slave_value = self.__servo.read(self.__register)
        return self.__value != slave_value, self.__value, slave_value

    def set_without_updating(self, value: PARAM_VALUE_TYPE) -> None:
        """Set the value of the safety parameter without updating the drive internal value."""
        self.__value = value

    def set_to_slave(self) -> None:
        """Set the value of the safety parameter to the slave."""
        self.__servo.write(self.__register, self.__value)


class ErrorReactionParameter(SafetyParameter):
    """Error Reaction Parameter.

    Represents a parameter that defines the error reaction behavior of the safety application.
    """

    _COMMAND_INDEX_MASK: Final[int] = 0xFFFF0000
    _COMMAND_INDEX_SHIFT: Final[int] = 16
    _INSTANCE_MASK: Final[int] = 0xFF00
    _INSTANCE_SHIFT: Final[int] = 8
    _COMMAND_SIZE_MASK: Final[int] = 0xFF

    def __init__(self, safety_parameter: "SafetyParameter"):
        self._parameter = safety_parameter

    def __eq__(self, other: object) -> bool:
        if isinstance(other, ErrorReactionParameter):
            other = other._parameter
        return self._parameter == other

    def __hash__(self) -> int:
        return hash(self._parameter)

    @property
    def register(self) -> "EthercatRegister":
        return self._parameter.register

    def get(self) -> PARAM_VALUE_TYPE:
        return self._parameter.get()

    def set(self, value: PARAM_VALUE_TYPE) -> None:
        self._parameter.set(value)

    def is_mismatched(self) -> tuple[bool, PARAM_VALUE_TYPE, PARAM_VALUE_TYPE]:
        return self._parameter.is_mismatched()

    def set_without_updating(self, value: PARAM_VALUE_TYPE) -> None:
        self._parameter.set_without_updating(value)

    def set_to_slave(self) -> None:
        self._parameter.set_to_slave()

    def set_safety_instance(self, target: Optional["SafetyFunctionWithCommand"]) -> None:
        """Set the safety instance for the error reaction.

        Args:
            target: The safety function to set as the error reaction target, or None to clear it.

        Raises:
            ValueError: If the target cannot be used as an error reaction.
        """
        if target is None:
            self.set(0)
            return
        register = self._parameter._dictionary.get_register(target.command.name)
        if not isinstance(register, EthercatRegister):
            raise ValueError("Register not found for target command")
        instance = target.n_instance or 0
        command_size = target.command.data_type.bits
        value = (
            (register.idx << self._COMMAND_INDEX_SHIFT)
            | (instance << self._INSTANCE_SHIFT)
            | command_size
        )
        enum_values = self.register.enums.values()
        if value not in enum_values:
            raise ValueError(
                f"{target.name} cannot be used as error reaction: "
                f"value 0x{value:08X} is not a valid option of {self.register.identifier}"
            )
        self.set(value)

    def get_safety_instance(
        self, safety_master: "FSoEMasterHandler"
    ) -> Optional["SafetyFunctionWithCommand"]:
        """Get the safety instance for the error reaction.

        Args:
            safety_master: The FSoE master handler to query for safety functions with command.

        Returns:
            The safety function set as the error reaction target, or None if not set.

        Raises:
            ValueError: If the parameter value is not an integer.
        """
        value = self.get()
        if not isinstance(value, int):
            raise ValueError("Invalid value type for safety instance")
        if value == 0:
            return None

        register, instance, _command_size = (
            (value & self._COMMAND_INDEX_MASK) >> self._COMMAND_INDEX_SHIFT,
            (value & self._INSTANCE_MASK) >> self._INSTANCE_SHIFT,
            value & self._COMMAND_SIZE_MASK,
        )
        for safety_function_with_command in safety_master.safety_functions_with_command:
            command = safety_function_with_command.command
            command_register = self._parameter._dictionary.get_register(command.name)
            if not isinstance(command_register, EthercatRegister):
                continue
            command_idx = command_register.idx
            if (
                command_idx == register
                and (safety_function_with_command.n_instance or 0) == instance
            ):
                return safety_function_with_command
        return None


IL_TO_FSOE_DATATYPES = {
    RegDtype.BOOL: FSoEDataType.BOOL,
    RegDtype.FLOAT: FSoEDataType.FLOAT,
    RegDtype.U8: FSoEDataType.UINT8,
    RegDtype.U16: FSoEDataType.UINT16,
    RegDtype.U32: FSoEDataType.UINT32,
    RegDtype.S8: FSoEDataType.INT8,
    RegDtype.S16: FSoEDataType.INT16,
    RegDtype.S32: FSoEDataType.INT32,
}


class SafetyParameterDirectValidation(SafetyParameter):
    """Safety Parameter with direct validation via FSoE.

    Safety Parameter that is validated directly via FSoE in application
     state instead of SRA CRC Check
    """

    def __init__(self, register: "EthercatRegister", drive: "EthercatServo"):
        super().__init__(register, drive)

        self.fsoe_application_parameter = FSoEApplicationParameter(
            name=register.identifier,
            initial_value=self.get(),
            data_type=IL_TO_FSOE_DATATYPES[register.dtype],
        )

    @override
    def set(self, value: int | float | str | bytes) -> None:
        super().set(value)
        self.fsoe_application_parameter.set(value)

    @override
    def set_without_updating(self, value: int | float | str | bytes) -> None:
        super().set_without_updating(value)
        self.fsoe_application_parameter.set(value)
