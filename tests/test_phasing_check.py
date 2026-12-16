from unittest.mock import MagicMock

from pytest_mock import MockerFixture

from ingeniamotion.wizard_tests.phasing_check import PhasingCheck

COMMUTATION_ANGLE_REGISTERS = ("COMMU_ANGLE_OFFSET", "COMMU_ANGLE_REF_OFFSET")


def test_recovery_keeps_commutation_angle_latched_by_non_forced_phasing(
    mocker: MockerFixture,
) -> None:
    """Test recovery must not revert the commutation angle the drive sets while phasing."""
    context_manager = mocker.patch("ingeniamotion.wizard_tests.base_test.DriveContextManager")
    phasing_check = PhasingCheck(MagicMock(), "alias", 1)
    mocker.patch.object(phasing_check, "setup")
    mocker.patch.object(phasing_check, "loop")
    mocker.patch.object(phasing_check, "teardown")
    mocker.patch.object(phasing_check, "generate_report")

    phasing_check.run()

    do_not_restore = context_manager.call_args.kwargs["do_not_restore_registers"]
    assert set(COMMUTATION_ANGLE_REGISTERS) <= set(do_not_restore)
