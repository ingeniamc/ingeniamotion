import heapq
import itertools
from abc import ABC, abstractmethod
from collections.abc import Iterator, Mapping
from functools import cached_property
from types import MappingProxyType
from typing import TYPE_CHECKING, ClassVar, Final, Optional

import ingenialogger
from ingenialink.register import Register

from ingeniamotion.enums import FeedbackPolarity, SensorCategory, SensorType

if TYPE_CHECKING:
    from ingeniamotion.axis import Axis
    from ingeniamotion.motion_controller import MotionController
from ingeniamotion.metaclass import DEFAULT_AXIS, DEFAULT_SERVO, MCMetaClass

COMMUTATION_FEEDBACK_REGISTER = "COMMU_ANGLE_SENSOR"
REFERENCE_FEEDBACK_REGISTER = "COMMU_ANGLE_REF_SENSOR"
VELOCITY_FEEDBACK_REGISTER = "CL_VEL_FBK_SENSOR"
POSITION_FEEDBACK_REGISTER = "CL_POS_FBK_SENSOR"
AUXILIARY_FEEDBACK_REGISTER = "CL_AUX_FBK_SENSOR"

FEEDBACK_SELECTOR_REGISTERS: Final[tuple[str, ...]] = (
    COMMUTATION_FEEDBACK_REGISTER,
    REFERENCE_FEEDBACK_REGISTER,
    VELOCITY_FEEDBACK_REGISTER,
    POSITION_FEEDBACK_REGISTER,
    AUXILIARY_FEEDBACK_REGISTER,
)
MAX_SIMULTANEOUS_FEEDBACKS = 4


class Encoder(ABC):
    """Physical encoder of an axis.

    An encoder is what a feedback slot uses to sense the axis position. This
    class holds the encoder metadata (sensor type, category and polarity
    register) and computes its resolution from the drive registers.
    """

    SENSOR_TYPE: ClassVar[SensorType]
    CATEGORY: ClassVar[SensorCategory]
    _POLARITY_REGISTER_UID: ClassVar[Optional[str]] = None

    def __init__(self, axis: "Axis") -> None:
        """Constructor.

        Args:
            axis: Axis associated with the encoder.
        """
        self.__axis = axis

    def __eq__(self, other: object) -> bool:
        """Compare encoders by their axis and sensor type.

        Returns:
            Whether both encoders refer to the same axis and sensor type.
        """
        if not isinstance(other, Encoder):
            return NotImplemented
        return self.__axis is other.__axis and self.SENSOR_TYPE == other.SENSOR_TYPE

    def __hash__(self) -> int:
        """Hash the encoder by its axis and sensor type.

        Returns:
            A hash derived from the axis identity and sensor type.
        """
        return hash((id(self.__axis), self.SENSOR_TYPE))

    def _read(self, reg: str | Register) -> int:
        """Read an integer register with type validation.

        Args:
            reg: register UID or register to read.

        Returns:
            The register value as an integer.

        Raises:
            TypeError: If the register value is not an integer.
        """
        value = self.__axis.read(reg)
        if not isinstance(value, int):
            raise TypeError(f"Register {reg} value has to be an integer")
        return value

    def _write(self, reg: str | Register, value: int) -> None:
        """Write a register value.

        Args:
            reg: register UID or register to write.
            value: value to write.
        """
        self.__axis.write(reg, value)

    @cached_property
    def polarity_reg(self) -> Register:
        """Polarity register of the encoder.

        Returns:
            The polarity register.

        Raises:
            NotImplementedError: If the encoder has no polarity register.
        """
        if self._POLARITY_REGISTER_UID is None:
            raise NotImplementedError(f"Sensor {self.SENSOR_TYPE.name} polarity is not implemented")
        return self.__axis.get_register(self._POLARITY_REGISTER_UID)

    def get_polarity(self) -> FeedbackPolarity:
        """Get the polarity of the encoder.

        Returns:
            The polarity of the encoder.

        Raises:
            NotImplementedError: If the encoder polarity is not implemented.
            TypeError: If the read value has a wrong type.
            ValueError: If the polarity value is not a valid :class:`FeedbackPolarity`.
        """
        raw_polarity = self._read(self.polarity_reg)
        return FeedbackPolarity(raw_polarity)

    def set_polarity(self, polarity: FeedbackPolarity) -> None:
        """Set the polarity of the encoder.

        Args:
            polarity: target polarity.

        Raises:
            NotImplementedError: If the encoder polarity is not implemented.
        """
        self._write(self.polarity_reg, polarity)

    @abstractmethod
    def get_resolution(self) -> int:
        """The resolution of the encoder."""


class InternalGeneratorEncoder(Encoder):
    """Placeholder encoder for feedbacks without a physical encoder."""

    SENSOR_TYPE = SensorType.INTGEN
    CATEGORY = SensorCategory.ABSOLUTE

    def get_resolution(self) -> int:
        """The resolution of the encoder.

        Raises:
            ValueError: If the encoder has no resolution.
        """
        raise ValueError("Internal generator encoder has no resolution")


class AbsoluteEncoder(Encoder):
    """Encoder whose resolution is two raised to the single-turn bits."""

    CATEGORY = SensorCategory.ABSOLUTE
    _BITS_REGISTER_UID: ClassVar[str]

    def get_resolution(self) -> int:
        """The resolution of the encoder.

        Returns:
            The resolution of the encoder.

        Raises:
            TypeError: If some read value has a wrong type.
        """
        return int(2 ** self._read(self._BITS_REGISTER_UID))


class Abs1Encoder(AbsoluteEncoder):
    """ABS1 absolute encoder."""

    SENSOR_TYPE = SensorType.ABS1
    _POLARITY_REGISTER_UID = "FBK_BISS1_SSI1_POS_POLARITY"
    _BITS_REGISTER_UID = "FBK_BISS1_SSI1_POS_ST_BITS"


class Ssi2Encoder(AbsoluteEncoder):
    """Secondary SSI absolute encoder."""

    SENSOR_TYPE = SensorType.SSI2
    _POLARITY_REGISTER_UID = "FBK_SSI2_POS_POLARITY"
    _BITS_REGISTER_UID = "FBK_SSI2_POS_ST_BITS"


class Bissc2Encoder(AbsoluteEncoder):
    """BISSC2 absolute encoder."""

    SENSOR_TYPE = SensorType.BISSC2
    _POLARITY_REGISTER_UID = "FBK_BISS2_POS_POLARITY"
    _BITS_REGISTER_UID = "FBK_BISS2_POS_ST_BITS"


class IncrementalEncoder(Encoder):
    """Encoder whose resolution is a register value."""

    CATEGORY = SensorCategory.INCREMENTAL
    _RESOLUTION_REGISTER_UID: ClassVar[str]

    def get_resolution(self) -> int:
        """The resolution of the encoder.

        Returns:
            The resolution of the encoder.

        Raises:
            TypeError: If some read value has a wrong type.
        """
        return self._read(self._RESOLUTION_REGISTER_UID)


class QeiEncoder(IncrementalEncoder):
    """QEI incremental encoder."""

    SENSOR_TYPE = SensorType.QEI
    _POLARITY_REGISTER_UID = "FBK_DIGENC1_POLARITY"
    _RESOLUTION_REGISTER_UID = "FBK_DIGENC1_RESOLUTION"


class Qei2Encoder(IncrementalEncoder):
    """QEI2 incremental encoder."""

    SENSOR_TYPE = SensorType.QEI2
    _POLARITY_REGISTER_UID = "FBK_DIGENC2_POLARITY"
    _RESOLUTION_REGISTER_UID = "FBK_DIGENC2_RESOLUTION"


class HallsEncoder(Encoder):
    """Digital halls encoder."""

    SENSOR_TYPE = SensorType.HALLS
    CATEGORY = SensorCategory.ABSOLUTE
    _POLARITY_REGISTER_UID = "FBK_DIGHALL_POLARITY"
    _PAIR_POLES_REGISTER_UID = "FBK_DIGHALL_PAIRPOLES"

    def get_resolution(self) -> int:
        """The resolution of the encoder.

        Returns:
            The resolution of the encoder.

        Raises:
            TypeError: If some read value has a wrong type.
        """
        return 6 * self._read(self._PAIR_POLES_REGISTER_UID)


_ENCODER_TYPES: Final[dict[SensorType, type[Encoder]]] = {
    SensorType.ABS1: Abs1Encoder,
    SensorType.QEI: QeiEncoder,
    SensorType.HALLS: HallsEncoder,
    SensorType.SSI2: Ssi2Encoder,
    SensorType.BISSC2: Bissc2Encoder,
    SensorType.QEI2: Qei2Encoder,
    SensorType.INTGEN: InternalGeneratorEncoder,
}


class FeedbackSlot:
    """Class to represent a feedback slot of an axis."""

    def __init__(self, register_uid: str, axis: "Axis") -> None:
        """Constructor.

        Args:
            register_uid: Register UID of the feedback selector.
            axis: Axis associated with the feedback slot.
        """
        self.__register_uid = register_uid
        self.__axis = axis

    @property
    def register_uid(self) -> str:
        """Register UID of the feedback selector."""
        return self.__register_uid

    def get_encoder_type(self) -> SensorType:
        """Get the sensor type configured in the slot.

        Returns:
            The sensor type configured in the slot.

        Raises:
            TypeError: If the read value has a wrong type.
        """
        feedback = self.__axis.read(self.__register_uid)
        if not isinstance(feedback, int):
            raise TypeError("Feedback value has to be an integer")
        return SensorType(feedback)

    def get_encoder(self) -> Encoder:
        """Get the encoder configured in the slot.

        Returns:
            The encoder configured in the slot.
        """
        return self.__axis.feedbacks.get_sensor(self.get_encoder_type())

    def set_encoder_type(self, sensor: SensorType) -> None:
        """Configure the sensor type of the slot.

        Args:
            sensor: Feedback sensor to configure.

        Raises:
            ValueError: If the drive does not allow this sensor type in the slot.
        """
        if not self.supports(sensor):
            raise ValueError(f"{sensor.name} is not a valid sensor type for {self.__register_uid}.")
        self.__axis.write(self.__register_uid, sensor)

    def set_encoder(self, encoder: Encoder) -> None:
        """Configure the encoder of the slot.

        Args:
            encoder: Encoder to configure.
        """
        self.set_encoder_type(encoder.SENSOR_TYPE)

    def supports(self, sensor_type: SensorType) -> bool:
        """Return whether the drive allows this sensor type in the slot.

        Not every sensor type is a legal value for every selector register;
        the connected drive's dictionary defines, per register, which values
        it accepts.

        Args:
            sensor_type: Sensor type to check.

        Returns:
            Whether the drive's dictionary lists ``sensor_type`` as a valid
            value for this slot's selector register.
        """
        register = self.__axis.motion_node.servo.dictionary.registers(self.__axis.axis_number)[
            self.__register_uid
        ]
        return sensor_type.value in register.enums.values()


class FeedbacksConfiguration:
    """Encoder assigned to each feedback slot of an axis.

    Instances are immutable; the cached properties depend on this.
    """

    def __init__(self, encoders: Mapping[FeedbackSlot, Encoder]) -> None:
        """Constructor.

        Args:
            encoders: Encoder assigned to each feedback slot.
        """
        self.__encoders = MappingProxyType(dict(encoders))

    def __eq__(self, other: object) -> bool:
        """Compare configurations by the encoder assigned to each slot.

        Returns:
            Whether both configurations assign the same encoders to the same slots.
        """
        if not isinstance(other, FeedbacksConfiguration):
            return NotImplemented
        return self.__encoders == other.__encoders

    def __hash__(self) -> int:
        """Hash the configuration by its slot-to-encoder assignments.

        Returns:
            A hash consistent with :meth:`__eq__`.
        """
        return hash(frozenset(self.__encoders.items()))

    @classmethod
    def from_axis_feedbacks(cls, axis_feedbacks: "AxisFeedbacks") -> "FeedbacksConfiguration":
        """Read the encoder currently assigned to every feedback slot of an axis.

        Args:
            axis_feedbacks: Feedback slots container to read.

        Returns:
            The current feedback configuration.
        """
        return cls({
            slot: axis_feedbacks.get_sensor(slot.get_encoder_type())
            for slot in axis_feedbacks._slots
        })

    @classmethod
    def from_sensor_types(
        cls,
        axis_feedbacks: "AxisFeedbacks",
        *,
        commutation: SensorType,
        reference: SensorType,
        velocity: SensorType,
        position: SensorType,
        auxiliary: SensorType,
    ) -> "FeedbacksConfiguration":
        """Build a configuration assigning sensor types to named feedback slots.

        Args:
            axis_feedbacks: Feedback slots container to build the configuration for.
            commutation: Sensor type to assign to the commutation slot.
            reference: Sensor type to assign to the reference slot.
            velocity: Sensor type to assign to the velocity slot.
            position: Sensor type to assign to the position slot.
            auxiliary: Sensor type to assign to the auxiliary slot.

        Returns:
            A configuration assigning each sensor to the corresponding feedback slot.
        """
        return cls({
            axis_feedbacks.commutation: axis_feedbacks.get_sensor(commutation),
            axis_feedbacks.reference: axis_feedbacks.get_sensor(reference),
            axis_feedbacks.velocity: axis_feedbacks.get_sensor(velocity),
            axis_feedbacks.position: axis_feedbacks.get_sensor(position),
            axis_feedbacks.auxiliary: axis_feedbacks.get_sensor(auxiliary),
        })

    def encoder_at(self, slot: FeedbackSlot) -> Encoder:
        """Return the encoder assigned to the given feedback slot.

        Args:
            slot: Feedback slot to look up.

        Returns:
            The encoder assigned to that slot.
        """
        return self.__encoders[slot]

    def with_encoder_at(self, slot: FeedbackSlot, encoder: Encoder) -> "FeedbacksConfiguration":
        """Return a copy with the encoder at the given slot changed.

        Args:
            slot: Feedback slot to update.
            encoder: Encoder to assign to that slot.

        Returns:
            A new configuration with the slot updated.
        """
        return FeedbacksConfiguration({**self.__encoders, slot: encoder})

    def replace(self, changes: Mapping[FeedbackSlot, Encoder]) -> "FeedbacksConfiguration":
        """Return a copy with the given slots changed.

        Args:
            changes: Encoder to assign per feedback slot to update.

        Returns:
            A new configuration containing the requested changes.
        """
        return FeedbacksConfiguration({**self.__encoders, **changes})

    @cached_property
    def active_sensors(self) -> frozenset[SensorType]:
        """Distinct sensor types assigned across all slots."""
        return frozenset(encoder.SENSOR_TYPE for encoder in self.__encoders.values())

    def describe(self) -> str:
        """Return each slot's register and sensor type, in assignment order."""
        return ", ".join(
            f"{slot.register_uid}={encoder.SENSOR_TYPE.name}"
            for slot, encoder in self.__encoders.items()
        )

    def can_execute_transition(self, slot: FeedbackSlot, encoder: Encoder) -> bool:
        """Return whether the drive accepts assigning an encoder to a slot.

        The drive checks the number of active sensor types before replacing an
        encoder. This is conservative and can reject a write that would leave
        four active types after the replacement, but it reflects the drive's
        actual implementation. The slot is part of the operation because a
        smarter drive could also apply slot-specific rules. This does not check
        whether ``encoder`` is a legal value for the target slot on the
        connected drive; that is enforced when the write is actually issued,
        by :meth:`FeedbackSlot.set_encoder_type`.

        Args:
            slot: Feedback slot that would receive the encoder.
            encoder: Encoder that would be assigned to a slot.

        Returns:
            Whether the drive accepts the individual selector write.
        """
        # Ensure the requested slot belongs to this configuration.
        self.encoder_at(slot)
        active_sensors = self.active_sensors
        return (
            len(active_sensors) < MAX_SIMULTANEOUS_FEEDBACKS
            or encoder.SENSOR_TYPE in active_sensors
        )

    def active_encoders_in_order(self) -> tuple[Encoder, ...]:
        """Return distinct assigned encoders in deterministic first-seen order.

        The transition algorithm uses these encoders as parking candidates. A
        slot can be temporarily assigned an encoder that is already active in
        another slot to free one of the drive's limited sensor entries. Keeping
        the first-seen order makes that search deterministic.
        """
        return tuple(dict.fromkeys(self.__encoders.values()))

    def mismatched_slots(self, target: "FeedbacksConfiguration") -> int:
        """Count the slots whose encoder differs from the target's.

        Args:
            target: Configuration to compare against.

        Returns:
            Number of slots assigned a different encoder than in ``target``.
        """
        return sum(self.encoder_at(slot) != target.encoder_at(slot) for slot in self.__encoders)


# A write that moves one slot to one encoder.
_SlotWrite = tuple[FeedbackSlot, Encoder]


def _find_feedback_order(
    slots: tuple[FeedbackSlot, ...],
    current_config: FeedbacksConfiguration,
    target_config: FeedbacksConfiguration,
) -> Optional[list[_SlotWrite]]:
    """Find a shortest sequence of drive-accepted writes from current to target.

    A* search with the number of mismatched slots as heuristic. Each write
    changes one slot, so the heuristic never overestimates and the first
    target popped uses the fewest writes.

    Args:
        slots: Feedback slots in selector order.
        current_config: Configuration to start from.
        target_config: Configuration to reach.

    Returns:
        Slot and encoder pairs in write order, or ``None`` if the target is unreachable.
    """
    if current_config == target_config:
        return []
    # Only sensors in use now or in the goal are worth moving; others are never needed.
    encoders = tuple(
        dict.fromkeys((
            *current_config.active_encoders_in_order(),
            *target_config.active_encoders_in_order(),
        ))
    )

    # Remembers the list of swaps that leads to each setup, so we can return it at the end.
    write_paths: dict[FeedbacksConfiguration, list[_SlotWrite]] = {current_config: []}
    # Ties are broken by insertion order because configurations are not orderable.
    counter = itertools.count()
    # Heap items are (f, counter, config), where f = path length + heuristic: the estimated
    # total cost of the configuration. The counter breaks ties in insertion order, so
    # configurations with equal f pop deterministically.
    # config is the FeedbacksConfiguration this item represents. The initial heap holds
    # the start configuration with its heuristic cost and the first counter value.
    heap = [(current_config.mismatched_slots(target_config), next(counter), current_config)]
    while heap:
        # Take the setup that looks closest to the goal next.
        _, _, source_config = heapq.heappop(heap)
        if source_config == target_config:
            # If the popped configuration matches the target, the shortest path has been found.
            return write_paths[source_config]
        source_path = write_paths[source_config]
        # Iterate over all slots and candidate encoders to generate possible next configurations.
        for slot in slots:
            for encoder in encoders:
                # The drive decides whether this single write is accepted.
                if not source_config.can_execute_transition(slot, encoder):
                    continue
                # Construct the next configuration by applying the candidate encoder
                # to the current slot. This is a potential next state in the search.
                next_config = source_config.with_encoder_at(slot, encoder)
                next_path = [*source_path, (slot, encoder)]
                known = write_paths.get(next_config)
                # Already reached this setup with as few or fewer swaps; no need to revisit.
                if known is not None and len(known) <= len(next_path):
                    continue
                # If this path is better than any previously recorded path to next_config,
                # record it and push it onto the heap for further exploration.
                write_paths[next_config] = next_path
                priority = len(next_path) + next_config.mismatched_slots(target_config)
                # Queue the new setup so it gets explored later.
                heapq.heappush(heap, (priority, next(counter), next_config))
    # Every reachable setup was tried and the goal was never hit.
    return None


class AxisFeedbacks:
    """Class to manage the feedback slots of an axis."""

    def __init__(self, axis: "Axis") -> None:
        """Constructor.

        Args:
            axis: Axis associated with the feedback slots.
        """
        self.__axis = axis
        self.__sensors: dict[SensorType, Encoder] = {}

    @cached_property
    def commutation(self) -> FeedbackSlot:
        """The commutation feedback slot.

        Returns:
            The commutation feedback slot, built on first access.
        """
        return FeedbackSlot(COMMUTATION_FEEDBACK_REGISTER, self.__axis)

    @cached_property
    def reference(self) -> FeedbackSlot:
        """The reference feedback slot.

        Returns:
            The reference feedback slot, built on first access.
        """
        return FeedbackSlot(REFERENCE_FEEDBACK_REGISTER, self.__axis)

    @cached_property
    def velocity(self) -> FeedbackSlot:
        """The velocity feedback slot.

        Returns:
            The velocity feedback slot, built on first access.
        """
        return FeedbackSlot(VELOCITY_FEEDBACK_REGISTER, self.__axis)

    @cached_property
    def position(self) -> FeedbackSlot:
        """The position feedback slot.

        Returns:
            The position feedback slot, built on first access.
        """
        return FeedbackSlot(POSITION_FEEDBACK_REGISTER, self.__axis)

    @cached_property
    def auxiliary(self) -> FeedbackSlot:
        """The auxiliary feedback slot.

        Returns:
            The auxiliary feedback slot, built on first access.
        """
        return FeedbackSlot(AUXILIARY_FEEDBACK_REGISTER, self.__axis)

    @property
    def _slots(self) -> tuple[FeedbackSlot, ...]:
        """The feedback slots in feedback selector order."""
        return (self.commutation, self.reference, self.velocity, self.position, self.auxiliary)

    def get_sensor(self, sensor: SensorType) -> Encoder:
        """Get the target feedback sensor in the axis.

        Args:
            sensor: target feedback sensor.

        Returns:
            The encoder of the target feedback sensor.
        """
        if sensor not in self.__sensors:
            self.__sensors[sensor] = _ENCODER_TYPES[sensor](self.__axis)
        return self.__sensors[sensor]

    def get_configuration(self) -> FeedbacksConfiguration:
        """Read the sensor configuration of every feedback slot.

        Returns:
            The current feedback selector configuration.
        """
        return FeedbacksConfiguration.from_axis_feedbacks(self)

    def set_configuration(
        self,
        target: FeedbacksConfiguration,
        *,
        current: Optional[FeedbacksConfiguration] = None,
    ) -> None:
        """Safely transition all feedback slots to a target configuration.

        The drive allows at most four distinct feedback sensors across its five
        selector registers. Writes are ordered so that this limit is never
        exceeded: if a target introduces a fifth sensor, an active sensor is
        temporarily parked in another slot before the target is written. The
        temporary parking writes are part of the transition and are applied
        automatically.

        Args:
            target: Desired feedback selector configuration.
            current: Previously read current configuration. Pass this when the
                drive configuration is known to be unchanged since it was read.

        Raises:
            ValueError: If the target cannot be reached without exceeding the drive
                feedback limit.
        """
        if current is None:
            current = self.get_configuration()
        for slot, encoder in self.transition_order(current, target):
            slot.set_encoder(encoder)

    def update_configuration(self, changes: Mapping[FeedbackSlot, Encoder]) -> None:
        """Apply slot changes using one read of the current configuration.

        Args:
            changes: Encoder to assign per feedback slot to update.

        Raises:
            ValueError: If the target cannot be reached without exceeding the drive
                feedback limit.
        """
        current = self.get_configuration()
        self.set_configuration(current.replace(changes), current=current)

    def transition_order(
        self,
        current: FeedbacksConfiguration,
        target: FeedbacksConfiguration,
    ) -> Iterator[tuple[FeedbackSlot, Encoder]]:
        """Order feedback writes without exceeding four active sensors.

        Args:
            current: Current feedback selector configuration.
            target: Target feedback selector configuration.

        Yields:
            Feedback slot and encoder pairs in safe write order.

        Raises:
            ValueError: If the target cannot be reached without exceeding the drive
                feedback limit.
        """
        order = _find_feedback_order(self._slots, current, target)
        if order is None:
            raise ValueError(
                "Feedback configurations cannot be transitioned safely. "
                f"current: {current.describe()}; target: {target.describe()}"
            )
        yield from order


class Feedbacks:
    """Feedbacks Wizard Class description."""

    COMMUTATION_FEEDBACK_REGISTER = COMMUTATION_FEEDBACK_REGISTER
    REFERENCE_FEEDBACK_REGISTER = REFERENCE_FEEDBACK_REGISTER
    VELOCITY_FEEDBACK_REGISTER = VELOCITY_FEEDBACK_REGISTER
    POSITION_FEEDBACK_REGISTER = POSITION_FEEDBACK_REGISTER
    AUXILIAR_FEEDBACK_REGISTER = AUXILIARY_FEEDBACK_REGISTER

    def __init__(self, motion_controller: "MotionController") -> None:
        self.mc = motion_controller
        self.logger = ingenialogger.get_logger(__name__)

    def __axis_feedbacks(self, servo: str, axis: int) -> "AxisFeedbacks":
        """Get the feedback slots of the target servo and axis.

        Args:
            servo: servo alias to reference it.
            axis: axis that will run the test.

        Returns:
            The feedback slots of the target axis.
        """
        return self.mc._get_motion_node(servo).get_axis(axis).feedbacks

    # Commutation feedback
    def get_commutation_feedback(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> SensorType:
        """Reads commutation feedbacks value in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Type of feedback configured.

        Raises:
            TypeError: If some read value has a wrong type.

        """
        return self.__axis_feedbacks(servo, axis).commutation.get_encoder_type()

    @MCMetaClass.check_motor_disabled
    def set_commutation_feedback(
        self, feedback: SensorType, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> None:
        """Writes commutation feedbacks value in the target servo and axis.

        Args:
            feedback : feedback sensor number
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Raises:
            IMStatusWordError: If motor is enabled.
        """
        self.__axis_feedbacks(servo, axis).commutation.set_encoder_type(feedback)

    def get_commutation_feedback_category(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> SensorCategory:
        """Get the commutation feedback category.

        Reads commutation feedbacks type {ABSOLUTE or INCREMENTAL}
        in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Category {ABSOLUTE, INCREMENTAL} of the selected feedback.
        """
        return self.__axis_feedbacks(servo, axis).commutation.get_encoder().CATEGORY

    def get_commutation_feedback_resolution(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> int:
        """Reads commutation feedbacks resolution in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Resolution of the selected feedback.
        """
        return self.__axis_feedbacks(servo, axis).commutation.get_encoder().get_resolution()

    # Reference feedback
    def get_reference_feedback(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> SensorType:
        """Reads reference feedbacks value in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Type of feedback configured

        Raises:
            TypeError: If some read value has a wrong type.

        """
        return self.__axis_feedbacks(servo, axis).reference.get_encoder_type()

    @MCMetaClass.check_motor_disabled
    def set_reference_feedback(
        self, feedback: SensorType, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> None:
        """Writes reference feedbacks value in the target servo and axis.

        Args:
            feedback : feedback sensor number
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Raises:
            IMStatusWordError: If motor is enabled.
        """
        self.__axis_feedbacks(servo, axis).reference.set_encoder_type(feedback)

    def get_reference_feedback_category(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> SensorCategory:
        """Get the reference feedback category.

        Reads reference feedbacks type {ABSOLUTE or INCREMENTAL}
        in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Category {ABSOLUTE, INCREMENTAL} of the selected feedback.
        """
        return self.__axis_feedbacks(servo, axis).reference.get_encoder().CATEGORY

    def get_reference_feedback_resolution(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> int:
        """Reads reference feedbacks resolution in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Resolution of the selected feedback.
        """
        return self.__axis_feedbacks(servo, axis).reference.get_encoder().get_resolution()

    # Velocity feedback
    def get_velocity_feedback(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> SensorType:
        """Reads velocity feedbacks value in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Type of feedback configured

        Raises:
            TypeError: If some read value has a wrong type.

        """
        return self.__axis_feedbacks(servo, axis).velocity.get_encoder_type()

    @MCMetaClass.check_motor_disabled
    def set_velocity_feedback(
        self, feedback: SensorType, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> None:
        """Writes velocity feedbacks value in the target servo and axis.

        Args:
            feedback : feedback sensor number
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Raises:
            IMStatusWordError: If motor is enabled.
        """
        self.__axis_feedbacks(servo, axis).velocity.set_encoder_type(feedback)

    def get_velocity_feedback_category(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> SensorCategory:
        """Get the velocity feedback category.

        Reads velocity feedbacks type {ABSOLUTE or INCREMENTAL}
        in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Category {ABSOLUTE, INCREMENTAL} of the selected feedback.
        """
        return self.__axis_feedbacks(servo, axis).velocity.get_encoder().CATEGORY

    def get_velocity_feedback_resolution(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> int:
        """Reads velocity feedbacks resolution in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Resolution of the selected feedback.
        """
        return self.__axis_feedbacks(servo, axis).velocity.get_encoder().get_resolution()

    # Position feedback
    def get_position_feedback(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> SensorType:
        """Reads position feedbacks value in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Type of feedback configured.

        Raises:
            TypeError: If some read value has a wrong type.

        """
        return self.__axis_feedbacks(servo, axis).position.get_encoder_type()

    @MCMetaClass.check_motor_disabled
    def set_position_feedback(
        self, feedback: SensorType, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> None:
        """Writes position feedbacks value in the target servo and axis.

        Args:
            feedback : feedback sensor number
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Raises:
            IMStatusWordError: If motor is enabled.
        """
        self.__axis_feedbacks(servo, axis).position.set_encoder_type(feedback)

    def get_position_feedback_category(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> SensorCategory:
        """Get the position feedback category.

        Reads position feedbacks type {ABSOLUTE or INCREMENTAL}
        in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Category {ABSOLUTE, INCREMENTAL} of the selected feedback.
        """
        return self.__axis_feedbacks(servo, axis).position.get_encoder().CATEGORY

    def get_position_feedback_resolution(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> int:
        """Reads position feedbacks resolution in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Resolution of the selected feedback.
        """
        return self.__axis_feedbacks(servo, axis).position.get_encoder().get_resolution()

    # Auxiliar feedback
    def get_auxiliar_feedback(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> SensorType:
        """Reads auxiliar feedbacks value in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Type of feedback configured

        Raises:
            TypeError: If some read value has a wrong type.

        """
        return self.__axis_feedbacks(servo, axis).auxiliary.get_encoder_type()

    @MCMetaClass.check_motor_disabled
    def set_auxiliar_feedback(
        self, feedback: SensorType, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> None:
        """Writes auxiliar feedbacks value in the target servo and axis.

        Args:
            feedback : feedback sensor number
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Raises:
            IMStatusWordError: If motor is enabled.
        """
        self.__axis_feedbacks(servo, axis).auxiliary.set_encoder_type(feedback)

    def get_auxiliar_feedback_category(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> SensorCategory:
        """Get the auxiliar feedback category.

        Reads auxiliar feedbacks type {ABSOLUTE or INCREMENTAL}
        in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Category {ABSOLUTE, INCREMENTAL} of the selected feedback.
        """
        return self.__axis_feedbacks(servo, axis).auxiliary.get_encoder().CATEGORY

    def get_auxiliar_feedback_resolution(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> Optional[int]:
        """Reads auxiliar feedbacks resolution in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Resolution of the selected feedback.
        """
        return self.__axis_feedbacks(servo, axis).auxiliary.get_encoder().get_resolution()

    def get_absolute_encoder_1_resolution(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> int:
        """Reads ABS1 encoder resolution in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Number of bits that represent single-turn information.

        Raises:
            TypeError: If some read value has a wrong type.

        """
        return self.__axis_feedbacks(servo, axis).get_sensor(SensorType.ABS1).get_resolution()

    def get_incremental_encoder_1_resolution(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> int:
        """Reads incremental encoder 1 resolution in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Number of counts per mechanical revolution.

        Raises:
            TypeError: If some read value has a wrong type.

        """
        return self.__axis_feedbacks(servo, axis).get_sensor(SensorType.QEI).get_resolution()

    def get_digital_halls_resolution(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> int:
        """Reads digital halls pole pairs in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Number of counts per mechanical revolution.

        Raises:
            TypeError: If some read value has a wrong type.

        """
        return self.__axis_feedbacks(servo, axis).get_sensor(SensorType.HALLS).get_resolution()

    def get_secondary_ssi_resolution(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> int:
        """Reads secondary SSI encoder resolution in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Number of bits that represent single-turn information.

        Raises:
            TypeError: If some read value has a wrong type.

        """
        return self.__axis_feedbacks(servo, axis).get_sensor(SensorType.SSI2).get_resolution()

    def get_absolute_encoder_2_resolution(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> int:
        """Reads ABS2 encoder resolution in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Number of bits that represent single-turn information.

        Raises:
            TypeError: If some read value has a wrong type.

        """
        return self.__axis_feedbacks(servo, axis).get_sensor(SensorType.BISSC2).get_resolution()

    def get_incremental_encoder_2_resolution(
        self, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> int:
        """Reads incremental encoder 2 resolution in the target servo and axis.

        Args:
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Number of counts per mechanical revolution.

        Raises:
            TypeError: If some read value has a wrong type.

        """
        return self.__axis_feedbacks(servo, axis).get_sensor(SensorType.QEI2).get_resolution()

    def get_feedback_resolution(
        self, feedback: SensorType, servo: str = DEFAULT_SERVO, axis: int = DEFAULT_AXIS
    ) -> int:
        """Reads target feedback resolution in the target servo and axis.

        Resolution units per SensorType:
            ABS1: Number of bits that represent single-turn information.
            INTGEN: N/A.
            QEI: Number of counts per mechanical revolution.
            HALLS: Number of counts per mechanical revolution.
            SSI2: Number of bits that represent single-turn information.
            BISSC2: Number of bits that represent single-turn information.
            QEI2: Number of counts per mechanical revolution.

        Args:
            feedback : target feedback.
            servo : servo alias to reference it. ``default`` by default.
            axis : axis that will run the test. ``1`` by default.

        Returns:
            Resolution of target feedback.
        """
        return self.__axis_feedbacks(servo, axis).get_sensor(feedback).get_resolution()

    def set_feedback_polarity(
        self,
        polarity: FeedbackPolarity,
        feedback: SensorType,
        servo: str = DEFAULT_SERVO,
        axis: int = DEFAULT_AXIS,
    ) -> None:
        """Set target feedback polarity in the target servo and axis.

        Args:
            polarity: target polarity.
            feedback: target feedback.
            servo: servo alias to reference it. ``default`` by default.
            axis: axis that will run the test. ``1`` by default.

        Raises:
            NotImplementedError: If the sensor polarity is not implemented.

        """
        self.__axis_feedbacks(servo, axis).get_sensor(feedback).set_polarity(polarity)
        self.logger.debug(
            f"Feedback {feedback.name} polarity set to {polarity.name}",
            axis=axis,
            drive=self.mc.servo_name(servo),
        )

    def get_feedback_polarity(
        self,
        feedback: SensorType,
        servo: str = DEFAULT_SERVO,
        axis: int = DEFAULT_AXIS,
    ) -> FeedbackPolarity:
        """Get target feedback polarity of the target servo and axis.

        Args:
            feedback: target feedback.
            servo: servo alias to reference it. ``default`` by default.
            axis: axis that will run the test. ``1`` by default.

        Returns:
            Feedback polarity

        Raises:
            NotImplementedError: If the sensor polarity is not implemented.
            TypeError: If some read value has a wrong type.
            ValueError: If the polarity value is not a valid :class:`FeedbackPolarity`.

        """
        return self.__axis_feedbacks(servo, axis).get_sensor(feedback).get_polarity()
