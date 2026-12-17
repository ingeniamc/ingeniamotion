import time
from enum import IntEnum
from typing import TYPE_CHECKING, ClassVar, Final, Optional

import ingenialogger
from typing_extensions import override

from ingeniamotion.enums import (
    CommutationMode,
    OperationMode,
    PhasingMode,
    SensorCategory,
    SensorType,
    SeverityLevel,
)
from ingeniamotion.exceptions import IMRegisterNotExistError
from ingeniamotion.wizard_tests.base_test import BaseTest, ReportBase, TestError

if TYPE_CHECKING:
    from ingeniamotion import MotionController


class Phasing(BaseTest[ReportBase]):
    """Phasing test class."""

    INTERNAL_GENERATOR_VALUE = 3
    INITIAL_ANGLE = 180.0
    INITIAL_ANGLE_HALLS = 240.0
    PHASING_CURRENT_PERCENTAGE = 0.4
    PHASING_CURRENT_PERCENTAGE_GEAR = 0.8
    PHASING_TIMEOUT_DEFAULT = 2000
    PHASING_ACCURACY_HALLS_DEFAULT = 60000
    PHASING_ACCURACY_DEFAULT = 3600

    MAX_CURRENT_REGISTER = "CL_CUR_REF_MAX"
    PEAK_CURRENT_REGISTER = "DRV_PROT_I2T_PEAK_VALUE"
    RATED_CURRENT_REGISTER = "MOT_RATED_CURRENT"
    PHASING_ACCURACY_REGISTER = "COMMU_PHASING_ACCURACY"
    PHASING_TIMEOUT_REGISTER = "COMMU_PHASING_TIMEOUT"
    MAX_CURRENT_ON_PHASING_SEQUENCE_REGISTER = "COMMU_PHASING_MAX_CURRENT"
    COMMUTATION_ANGLE_OFFSET_REGISTER = "COMMU_ANGLE_OFFSET"
    COMMUTATION_ANGLE_REF_OFFSET_REGISTER = "COMMU_ANGLE_REF_OFFSET"
    HALL_OFFSET_COMPENSATION_VALUE_REGISTER = "FBK_DIGHALL_OFFSET_COMP_VALUE"

    # Left changed on purpose: drive-computed calibration results (angle offsets) and the
    # phasing config the test applies. They are not rolled back, so restore checks accept them.
    ACCEPTED_CHANGED_REGISTERS: ClassVar[tuple[str, ...]] = (
        COMMUTATION_ANGLE_OFFSET_REGISTER,
        COMMUTATION_ANGLE_REF_OFFSET_REGISTER,
        MAX_CURRENT_ON_PHASING_SEQUENCE_REGISTER,
        PHASING_TIMEOUT_REGISTER,
        HALL_OFFSET_COMPENSATION_VALUE_REGISTER,
    )

    class ResultType(IntEnum):
        """Test result."""

        SUCCESS = 0
        FAIL = -1

    result_description: Final[dict[ResultType, str]] = {
        ResultType.SUCCESS: "Phasing process finished successfully",
        ResultType.FAIL: "Phasing process has failed.  Review your motor configuration.",
    }

    def __init__(
        self,
        mc: "MotionController",
        servo: str,
        axis: int,
        default_current: bool = True,
        default_timeout: bool = True,
        default_accuracy: bool = True,
        logger_drive_name: Optional[str] = None,
    ) -> None:
        super().__init__()
        self.mc = mc
        self.servo = servo
        self.axis = axis
        self.comm: Optional[SensorType] = None
        self.ref: Optional[SensorType] = None
        if logger_drive_name is None:
            self.logger = ingenialogger.get_logger(__name__, axis=axis, drive=mc.servo_name(servo))
        else:
            self.logger = ingenialogger.get_logger(__name__, axis=axis, drive=logger_drive_name)

        self.default_phasing_current = default_current
        self.default_phasing_timeout = default_timeout
        self.default_phasing_accuracy = default_accuracy

        self.pha_current: float = 0.0
        self.pha_timeout: float = 0.0
        self.pha_accuracy: float = 0.0

    def __get_default_phasing_current(self) -> float:
        rated_current = self.mc.communication.get_register(
            self.RATED_CURRENT_REGISTER, servo=self.servo, axis=self.axis
        )
        if not isinstance(rated_current, float):
            raise TypeError("Rated current has to be a float")
        pos_vel_ratio = self.mc.configuration.get_pos_to_vel_ratio(servo=self.servo, axis=self.axis)
        if pos_vel_ratio == 1:
            return self.PHASING_CURRENT_PERCENTAGE * rated_current
        return self.PHASING_CURRENT_PERCENTAGE_GEAR * rated_current

    @BaseTest.stoppable
    def __check_input_data(self) -> None:
        max_current_drive = self.mc.communication.get_register(
            self.MAX_CURRENT_REGISTER, servo=self.servo, axis=self.axis
        )
        if not isinstance(max_current_drive, float):
            raise TypeError("Max. current of the drive has to be a float")
        peak_current = self.mc.communication.get_register(
            self.PEAK_CURRENT_REGISTER, servo=self.servo, axis=self.axis
        )
        if not isinstance(peak_current, float):
            raise TypeError("Peak current has to be a float")
        max_test_current = min(max_current_drive, peak_current)

        if self.default_phasing_current:
            self.pha_current = self.__get_default_phasing_current()
            self.mc.communication.set_register(
                self.MAX_CURRENT_ON_PHASING_SEQUENCE_REGISTER,
                value=self.pha_current,
                servo=self.servo,
                axis=self.axis,
            )
        else:
            pha_current = self.mc.communication.get_register(
                self.MAX_CURRENT_ON_PHASING_SEQUENCE_REGISTER, servo=self.servo, axis=self.axis
            )
            if not isinstance(pha_current, float):
                raise TypeError(
                    f"{self.MAX_CURRENT_ON_PHASING_SEQUENCE_REGISTER} has to be a float"
                )
            self.pha_current = pha_current
            if self.pha_current > max_test_current:
                raise TestError("Defined phasing current is higher than configured maximum current")
        if self.default_phasing_timeout:
            self.mc.communication.set_register(
                self.PHASING_TIMEOUT_REGISTER,
                self.PHASING_TIMEOUT_DEFAULT,
                servo=self.servo,
                axis=self.axis,
            )
        if self.default_phasing_accuracy:
            if SensorType.HALLS in [self.comm, self.ref]:
                self.mc.communication.set_register(
                    self.PHASING_ACCURACY_REGISTER,
                    self.PHASING_ACCURACY_HALLS_DEFAULT,
                    servo=self.servo,
                    axis=self.axis,
                )
            else:
                self.mc.communication.set_register(
                    self.PHASING_ACCURACY_REGISTER,
                    self.PHASING_ACCURACY_DEFAULT,
                    servo=self.servo,
                    axis=self.axis,
                )

    @override
    @BaseTest.stoppable
    def setup(self) -> None:
        # Prerequisites:
        #  - Motor & Feedbacks configured (Pair poles & rated current are used)
        #  - Current control loop tuned
        #  - Feedbacks polarity checked
        # This test should be only executed for the reference sensor
        # Protection to avoid any unwanted movement
        self.mc.motion.motor_disable(servo=self.servo, axis=self.axis)
        self.logger.info("CONFIGURATION OF THE TEST", axis=self.axis)

        configuration = self._axis_feedbacks.get_configuration()
        comm_encoder = configuration.encoder_at(self._axis_feedbacks.commutation)
        ref_encoder = configuration.encoder_at(self._axis_feedbacks.reference)
        self.comm = comm_encoder.SENSOR_TYPE
        self.ref = ref_encoder.SENSOR_TYPE

        if self.ref == self.INTERNAL_GENERATOR_VALUE:
            raise TestError("Reference feedback sensor is set to internal generator")
        if self.comm == self.INTERNAL_GENERATOR_VALUE:
            raise TestError("Commutation feedback sensor is set to internal generator")

        # selection of commutation sensor
        if ref_encoder.CATEGORY == SensorCategory.INCREMENTAL:  # ruff: ignore[if-else-block-instead-of-if-exp]
            # Delete commutation feedback from backup registers list as
            # commutation feedback is kept the same
            fb = self.comm
        else:
            # Need to restore commutation feedback as in commutation feedback
            # is set the one in reference
            fb = self.ref

        # Check phasing registers mode
        self.logger.debug("Checking input data")
        self.__check_input_data()

        # Set sinusoidal commutation modulation
        self.mc.configuration.set_commutation_mode(
            CommutationMode.SINUSOIDAL, servo=self.servo, axis=self.axis
        )
        self.logger.info("Commutation modulation set to Sinusoidal")

        self.mc.motion.set_operation_mode(OperationMode.CURRENT, servo=self.servo, axis=self.axis)
        self.logger.info("Mode of operation set to Current mode")

        self.mc.motion.set_current_quadrature(0, servo=self.servo, axis=self.axis)
        self.mc.motion.set_current_direct(0, servo=self.servo, axis=self.axis)
        self.logger.info("Target quadrature current set to zero", axis=self.axis)
        self.logger.info("Target direct current set to zero", axis=self.axis)

        self._axis_feedbacks.commutation.set_encoder_type(fb)
        self.logger.info("Reset phasing status by setting again commutation sensor")

        self.mc.configuration.set_phasing_mode(PhasingMode.FORCED, servo=self.servo, axis=self.axis)
        self.logger.info("Set phasing mode to Forced")

        self.logger.info("Set phasing current to %.2f A", self.pha_current)

        pha_timeout = self.mc.communication.get_register(
            self.PHASING_TIMEOUT_REGISTER, servo=self.servo, axis=self.axis
        )
        if not isinstance(pha_timeout, int):
            raise TypeError(f"{self.PHASING_TIMEOUT_REGISTER} has to be a integer")
        self.pha_timeout = pha_timeout
        self.logger.info(f"Set phasing timeout to {self.pha_timeout / 1000} s")

        pha_accuracy = self.mc.communication.get_register(
            self.PHASING_ACCURACY_REGISTER, servo=self.servo, axis=self.axis
        )
        if not isinstance(pha_accuracy, int):
            raise TypeError(f"{self.PHASING_ACCURACY_REGISTER} has to be a integer")
        self.pha_accuracy = pha_accuracy
        self.logger.info(f"Set phasing accuracy to {self.pha_accuracy} mº")

        self.__reaction_codes_to_warning()

    @BaseTest.stoppable
    def __reaction_codes_to_warning(self) -> None:
        try:
            self.mc.communication.set_register(
                "COMMU_ANGLE_INTEGRITY1_OPTION", 1, servo=self.servo, axis=self.axis
            )
        except IMRegisterNotExistError:
            self.logger.warning("Could not write COMMU_ANGLE_INTEGRITY1_OPTION")

        try:
            self.mc.communication.set_register(
                "COMMU_ANGLE_INTEGRITY2_OPTION", 1, servo=self.servo, axis=self.axis
            )
        except IMRegisterNotExistError:
            self.logger.warning("Could not write COMMU_ANGLE_INTEGRITY2_OPTION")

    @BaseTest.stoppable
    def __define_phasing_steps(self) -> int:
        # Doc: Last step is defined as the first angle delta smaller than 3 times
        # the phasing accuracy
        delta = 3 * self.pha_accuracy / 1000

        # If the reference or commutation feedback is a Halls sensor
        if SensorType.HALLS in [self.comm, self.ref]:
            actual_angle = self.INITIAL_ANGLE_HALLS
        else:
            actual_angle = self.INITIAL_ANGLE
        num_of_steps = 1
        while actual_angle > delta:
            actual_angle = actual_angle / 2
            num_of_steps += 1
        return num_of_steps

    @BaseTest.stoppable
    def set_phasing_mode(self) -> PhasingMode:
        """Set the phasing mode.

        Returns:
            The phasing mode.

        Raises:
            TestError: If the commutation feedback is set to internal generator.

        """
        ref_category = self._axis_feedbacks.reference.get_encoder().CATEGORY
        comm_category = self._axis_feedbacks.commutation.get_encoder().CATEGORY
        # Check if reference feedback is incremental
        if ref_category == SensorCategory.INCREMENTAL:
            # In that if commutation feedback is incremental also
            if self.comm == SensorType.INTGEN:
                raise TestError("Commutation feedback sensor is set to internal generator")
            elif comm_category == SensorCategory.INCREMENTAL:
                # Set forced mode
                return PhasingMode.FORCED
            else:
                # Set a forced and then a No-Phasing
                return PhasingMode.NO_PHASING
        elif self.comm == self.ref:
            # Set a forced and then a No-Phasing
            return PhasingMode.NO_PHASING
        else:
            # Set a forced and then a Non forced
            return PhasingMode.NON_FORCED

    @override
    @BaseTest.stoppable
    def loop(self) -> ResultType:
        self.logger.info("START OF THE TEST", axis=self.axis)

        num_of_steps = self.__define_phasing_steps()

        self.logger.info("Enabling motor", axis=self.axis)
        self.mc.motion.motor_enable(servo=self.servo, axis=self.axis)

        self.logger.info("Wait until phasing is executed", axis=self.axis)

        phasing_bit_latched = False
        timeout = time.time() + (num_of_steps * self.pha_timeout / 1000)
        while time.time() < timeout:
            self.stoppable_sleep(0.1)
            if self.mc.configuration.is_commutation_feedback_aligned(
                servo=self.servo, axis=self.axis
            ):
                phasing_bit_latched = True
                break

        if not phasing_bit_latched:
            self.logger.info("ERROR: Phasing process has failed. Review your motor configuration.")
            return self.ResultType.FAIL

        self.mc.motion.motor_disable(servo=self.servo, axis=self.axis)
        pha = self.set_phasing_mode()
        ang = self.mc.communication.get_register(
            self.COMMUTATION_ANGLE_OFFSET_REGISTER, servo=self.servo, axis=self.axis
        )

        servo_dictionary = self._get_servo().dictionary
        self.suggest_register(
            servo_dictionary.get_register("COMMU_PHASING_MODE", axis=self.axis), pha
        )
        self.suggest_register(
            servo_dictionary.get_register("COMMU_PHASING_TIMEOUT", axis=self.axis), self.pha_timeout
        )
        self.suggest_register(
            servo_dictionary.get_register("COMMU_PHASING_ACCURACY", axis=self.axis),
            self.pha_accuracy,
        )
        self.suggest_register(
            servo_dictionary.get_register("COMMU_PHASING_MAX_CURRENT", axis=self.axis),
            self.pha_current,
        )
        self.suggest_register(
            servo_dictionary.get_register("COMMU_ANGLE_OFFSET", axis=self.axis), ang
        )
        return self.ResultType.SUCCESS

    @override
    def teardown(self) -> None:
        self.logger.info("Disabling motor")
        self.mc.motion.motor_disable(servo=self.servo, axis=self.axis)

    @override
    def get_result_msg(self, output: ResultType) -> str:
        return self.result_description[output]

    @override
    def get_result_severity(self, output: ResultType) -> SeverityLevel:
        if output < self.ResultType.SUCCESS:
            return SeverityLevel.FAIL
        else:
            return SeverityLevel.SUCCESS
