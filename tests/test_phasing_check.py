from typing import TYPE_CHECKING

import pytest
from ingenialink.drive_context_manager import DriveContextManager
from ingenialink.utils._utils import convert_dtype_to_bytes
from pytest_mock import MockerFixture

from ingeniamotion.wizard_tests.phasing_check import PhasingCheck

if TYPE_CHECKING:
    from ingeniamotion import MotionController
    from ingeniamotion.axis import Axis


@pytest.mark.virtual
def test_recovery_keeps_commutation_angle_latched_by_non_forced_phasing(
    mc: "MotionController", alias: str, axis: "Axis", mocker: MockerFixture
) -> None:
    """Angle registers latched by the drive during phasing must survive the context recovery."""
    contexts: list[DriveContextManager] = []

    def build_context(*args: object, **kwargs: object) -> DriveContextManager:
        contexts.append(DriveContextManager(*args, **kwargs))  # type: ignore[arg-type]
        return contexts[-1]

    mocker.patch("ingeniamotion.wizard_tests.base_test.DriveContextManager", build_context)
    phasing_check = PhasingCheck(mc, alias, axis.axis_number)
    servo = mc._get_drive(alias)
    registers = [
        servo.dictionary.get_register(uid, axis.axis_number)
        for uid in PhasingCheck.ACCEPTED_CHANGED_REGISTERS
    ]
    initial = dict.fromkeys(registers, 0.25)
    for register, value in initial.items():
        servo.write(register, value)
    latched = {register: value + 0.5 for register, value in initial.items()}

    def latch_angle() -> None:
        # The drive latches the angle on its own: no write or read reaches the session.
        for register, value in latched.items():
            raw = convert_dtype_to_bytes(value, register.dtype, servo._REGISTER_BYTE_ORDER)
            servo._write_raw(register, raw)

    mocker.patch.object(
        phasing_check, "_PhasingCheck__analyse_phasing_bit_and_force_to_high", latch_angle
    )
    mocker.patch.object(
        phasing_check,
        "_PhasingCheck__check_motor_commutation",
        return_value=PhasingCheck.ResultType.SUCCESS,
    )

    phasing_check.run()

    assert not set(registers) & set(contexts[0].changes)
    assert phasing_check.suggested_registers == latched
    assert {register: servo.read(register) for register in registers} == latched
