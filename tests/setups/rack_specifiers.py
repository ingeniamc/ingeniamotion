import summit_drives_ci_configs.config_files as config_files
from ingenialink.dictionary import Interface
from summit_testing_framework.configuration.encoder_configurator import (
    EncoderConfiguration,
    EncoderProtocol,
)
from summit_testing_framework.configuration.feedback_configuration import FeedbackConfiguration
from summit_testing_framework.configuration.feedback_constants import (
    FeedbackSelectorRegisters,
    FeedbackSensorType,
)
from summit_testing_framework.configuration.layered_config import LayeredConfig
from summit_testing_framework.jenkins.pytest_config import PyTestConfig
from summit_testing_framework.setups.specifier_container import SpecifierContainer
from summit_testing_framework.setups.specifiers import (
    DictionaryType,
    MultiRackServiceConfigSpecifier,
    PartNumber,
    RackServiceConfigSpecifier,
    VersionConfig,
)

from tests.conftest import (
    RANDOM_COMBINATIONS_SLICE_KEY,
    SAMPLING_MULTIPLIER,
    SAMPLING_MULTIPLIER_KEY,
)

__EXECUTION_POLICY_KEY: str = "execution_policy"
__TEST_CONFIGS_KEY: str = "test_configs"

ETH_SETUP = SpecifierContainer({
    PartNumber.EVE_XCR_C: RackServiceConfigSpecifier.from_version_configs(
        part_number=PartNumber.EVE_XCR_C,
        interface=Interface.ETH,
        version_configs={
            "2.4.0": VersionConfig.from_version(
                version="2.4.0",
                config_file=LayeredConfig.from_xcf(
                    config_files.EVE_XCR_C_2_1_0_CONFIG
                ).assert_feedbacks({
                    FeedbackSelectorRegisters.COMMUTATION: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.REFERENCE: FeedbackSensorType.HALLS,
                    FeedbackSelectorRegisters.VELOCITY: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.POSITION: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.AUXILIARY: FeedbackSensorType.QEI,
                }),
                dictionary_type=DictionaryType.XDF_V2,
                extra_data={
                    __EXECUTION_POLICY_KEY: "never",  # https://novantamotion.atlassian.net/browse/INGM-815
                    SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                    __TEST_CONFIGS_KEY: {
                        "ETH_TEST_SESSIONS": PyTestConfig(
                            markers="ethernet",
                            run_test_stage_uid="ethernet_everest_2.4.0",
                            stage_name="Ethernet Everest - FW. 2.4.0",
                        )
                    },
                },
            ),
            "2.8.1": VersionConfig.from_version(
                version="2.8.1",
                config_file=LayeredConfig.from_xcf(
                    config_files.EVE_XCR_C_2_8_1_CONFIG
                ).assert_feedbacks({
                    FeedbackSelectorRegisters.COMMUTATION: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.REFERENCE: FeedbackSensorType.HALLS,
                    FeedbackSelectorRegisters.VELOCITY: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.POSITION: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.AUXILIARY: FeedbackSensorType.QEI,
                }),
                dictionary_type=DictionaryType.XDF_V2,
                extra_data={
                    __EXECUTION_POLICY_KEY: "never",  # https://novantamotion.atlassian.net/browse/INGM-815
                    SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                    __TEST_CONFIGS_KEY: {
                        "ETH_TEST_SESSIONS": PyTestConfig(
                            markers="ethernet",
                            run_test_stage_uid="ethernet_everest_2.8.1",
                            stage_name="Ethernet Everest - FW. 2.8.1",
                        )
                    },
                },
            ),
        },
    ),
    PartNumber.CAP_XCR_C: RackServiceConfigSpecifier.from_version_configs(
        part_number=PartNumber.CAP_XCR_C,
        interface=Interface.ETH,
        version_configs={
            "2.4.0": VersionConfig.from_version(
                version="2.4.0",
                config_file=LayeredConfig.from_xcf(
                    config_files.CAP_XCR_C_2_2_0_CONFIG
                ).assert_feedbacks({
                    FeedbackSelectorRegisters.COMMUTATION: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.REFERENCE: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.VELOCITY: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.POSITION: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.AUXILIARY: FeedbackSensorType.ABS1,
                }),
                dictionary_type=DictionaryType.XDF_V2,
                extra_data={
                    # Disabled pending INGK-982
                    __EXECUTION_POLICY_KEY: "never",
                    SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                    __TEST_CONFIGS_KEY: {
                        "ETH_TEST_SESSIONS": PyTestConfig(
                            markers="ethernet",
                            run_test_stage_uid="ethernet_capitan_2.4.0",
                            stage_name="Ethernet Capitan - FW. 2.4.0",
                        )
                    },
                },
            ),
            "2.10.0": VersionConfig.from_version(
                version="2.10.0",
                config_file=LayeredConfig.from_xcf(
                    config_files.CAP_XCR_C_2_2_0_CONFIG
                ).assert_feedbacks({
                    FeedbackSelectorRegisters.COMMUTATION: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.REFERENCE: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.VELOCITY: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.POSITION: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.AUXILIARY: FeedbackSensorType.ABS1,
                }),
                dictionary_type=DictionaryType.XDF_V2,
                extra_data={
                    # Disabled pending INGK-982
                    __EXECUTION_POLICY_KEY: "never",
                    SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                    __TEST_CONFIGS_KEY: {
                        "ETH_TEST_SESSIONS": PyTestConfig(
                            markers="ethernet",
                            run_test_stage_uid="ethernet_capitan_2.10.0",
                            stage_name="Ethernet Capitan - FW. 2.10.0",
                        )
                    },
                },
            ),
        },
    ),
})

ECAT_SETUP = SpecifierContainer({
    PartNumber.EVE_XCR_E: RackServiceConfigSpecifier.from_version_configs(
        part_number=PartNumber.EVE_XCR_E,
        interface=Interface.ECAT,
        version_configs={
            "2.6.0": VersionConfig.from_version(
                version="2.6.0",
                config_file=LayeredConfig.from_xcf(
                    config_files.EVE_XCR_E_2_1_0_CONFIG
                ).assert_feedbacks({
                    FeedbackSelectorRegisters.COMMUTATION: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.REFERENCE: FeedbackSensorType.HALLS,
                    FeedbackSelectorRegisters.VELOCITY: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.POSITION: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.AUXILIARY: FeedbackSensorType.QEI,
                }),
                dictionary_type=DictionaryType.XDF_V2,
                extra_data={
                    __EXECUTION_POLICY_KEY: "weekends",
                    SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                    __TEST_CONFIGS_KEY: {
                        "ECAT_TEST_SESSIONS": PyTestConfig(
                            markers="soem",
                            run_test_stage_uid="ethercat_everest_2.6.0",
                            stage_name="EtherCAT Everest - FW. 2.6.0",
                        )
                    },
                },
            ),
            "2.8.1": VersionConfig.from_version(
                version="2.8.1",
                config_file=LayeredConfig.from_xcf(
                    config_files.EVE_XCR_E_2_1_0_CONFIG
                ).assert_feedbacks({
                    FeedbackSelectorRegisters.COMMUTATION: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.REFERENCE: FeedbackSensorType.HALLS,
                    FeedbackSelectorRegisters.VELOCITY: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.POSITION: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.AUXILIARY: FeedbackSensorType.QEI,
                }),
                dictionary_type=DictionaryType.XDF_V2,
                extra_data={
                    __EXECUTION_POLICY_KEY: "always",
                    SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                    __TEST_CONFIGS_KEY: {
                        "ECAT_TEST_SESSIONS": PyTestConfig(
                            markers="soem",
                            run_test_stage_uid="ethercat_everest_2.8.1",
                            stage_name="EtherCAT Everest - FW. 2.8.1",
                        )
                    },
                },
            ),
        },
    ),
    PartNumber.CAP_XCR_E: RackServiceConfigSpecifier.from_version_configs(
        part_number=PartNumber.CAP_XCR_E,
        interface=Interface.ECAT,
        version_configs={
            "2.6.0": VersionConfig.from_version(
                version="2.6.0",
                config_file=LayeredConfig.from_xcf(
                    config_files.CAP_XCR_E_2_2_0_CONFIG
                ).assert_feedbacks({
                    FeedbackSelectorRegisters.COMMUTATION: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.REFERENCE: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.VELOCITY: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.POSITION: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.AUXILIARY: FeedbackSensorType.ABS1,
                }),
                dictionary_type=DictionaryType.XDF_V2,
                extra_data={
                    __EXECUTION_POLICY_KEY: "weekends",
                    SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                    __TEST_CONFIGS_KEY: {
                        "ECAT_TEST_SESSIONS": PyTestConfig(
                            markers="soem",
                            run_test_stage_uid="ethercat_capitan_2.6.0",
                            stage_name="EtherCAT Capitan - FW. 2.6.0",
                        )
                    },
                },
            ),
            "2.11.0": VersionConfig.from_version(
                version="2.11.0",
                config_file=LayeredConfig.from_xcf(
                    config_files.CAP_XCR_E_2_9_0_CONFIG
                ).assert_feedbacks({
                    FeedbackSelectorRegisters.COMMUTATION: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.REFERENCE: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.VELOCITY: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.POSITION: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.AUXILIARY: FeedbackSensorType.ABS1,
                }),
                dictionary_type=DictionaryType.XDF_V3,
                extra_data={
                    __EXECUTION_POLICY_KEY: "always",
                    RANDOM_COMBINATIONS_SLICE_KEY: 0.1,
                    SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                    __TEST_CONFIGS_KEY: {
                        "ECAT_TEST_SESSIONS": PyTestConfig(
                            markers="soem",
                            run_test_stage_uid="ethercat_capitan_2.11.0",
                            stage_name="EtherCAT Capitan - FW. 2.11.0",
                        )
                    },
                },
            ),
        },
    ),
})

ECAT_DEN_S_NET_E_SETUP = RackServiceConfigSpecifier.from_version_configs(
    part_number=PartNumber.DEN_S_NET_E,
    interface=Interface.ECAT,
    version_configs={
        "PHASE1": VersionConfig.from_version(
            version="2.7.4",
            config_file=None,
            dictionary_type=DictionaryType.XDF_V2,
            extra_data={
                __EXECUTION_POLICY_KEY: "nightly",
                SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                __TEST_CONFIGS_KEY: {
                    "ECAT_TEST_SESSIONS": PyTestConfig(
                        markers="fsoe",
                        run_test_stage_uid="fsoe_phase1_2.7.4",
                        stage_name="Safety Denali Phase I - FW. 2.7.4",
                    )
                },
            },
        ),
        "PHASE2": VersionConfig.from_version(
            version="2.10.0",
            config_file=None,
            dictionary_type=DictionaryType.XDF_V3,
            extra_data={
                __EXECUTION_POLICY_KEY: "always",
                RANDOM_COMBINATIONS_SLICE_KEY: 0.1,
                SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                __TEST_CONFIGS_KEY: {
                    "ECAT_TEST_SESSIONS": PyTestConfig(
                        markers="fsoe or fsoe_phase2",
                        run_test_stage_uid="fsoe_phase2_2.10.0",
                        stage_name="Safety Denali Phase II - FW. 2.10.0",
                    )
                },
            },
        ),
    },
)


CAN_SETUP = SpecifierContainer({
    PartNumber.EVE_XCR_C: RackServiceConfigSpecifier.from_version_configs(
        part_number=PartNumber.EVE_XCR_C,
        interface=Interface.CAN,
        version_configs={
            "2.4.0": VersionConfig.from_version(
                version="2.4.0",
                config_file=LayeredConfig.from_xcf(
                    config_files.EVE_XCR_C_2_1_0_CONFIG
                ).assert_feedbacks({
                    FeedbackSelectorRegisters.COMMUTATION: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.REFERENCE: FeedbackSensorType.HALLS,
                    FeedbackSelectorRegisters.VELOCITY: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.POSITION: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.AUXILIARY: FeedbackSensorType.QEI,
                }),
                dictionary_type=DictionaryType.XDF_V2,
                extra_data={
                    __EXECUTION_POLICY_KEY: "never",  # https://novantamotion.atlassian.net/browse/INGM-815
                    SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                    __TEST_CONFIGS_KEY: {
                        "CAN_TEST_SESSIONS": PyTestConfig(
                            markers="canopen",
                            run_test_stage_uid="canopen_everest_2.4.0",
                            stage_name="CANopen Everest - FW. 2.4.0",
                        )
                    },
                },
            ),
            "2.8.1": VersionConfig.from_version(
                version="2.8.1",
                config_file=LayeredConfig.from_xcf(
                    config_files.EVE_XCR_C_2_8_1_CONFIG
                ).assert_feedbacks({
                    FeedbackSelectorRegisters.COMMUTATION: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.REFERENCE: FeedbackSensorType.HALLS,
                    FeedbackSelectorRegisters.VELOCITY: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.POSITION: FeedbackSensorType.QEI,
                    FeedbackSelectorRegisters.AUXILIARY: FeedbackSensorType.QEI,
                }),
                dictionary_type=DictionaryType.XDF_V2,
                extra_data={
                    __EXECUTION_POLICY_KEY: "never",  # https://novantamotion.atlassian.net/browse/INGM-815
                    RANDOM_COMBINATIONS_SLICE_KEY: 0.1,
                    SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                    __TEST_CONFIGS_KEY: {
                        "CAN_TEST_SESSIONS": PyTestConfig(
                            markers="canopen",
                            run_test_stage_uid="canopen_everest_2.8.1",
                            stage_name="CANopen Everest - FW. 2.8.1",
                        )
                    },
                },
            ),
        },
    ),
    PartNumber.CAP_XCR_C: RackServiceConfigSpecifier.from_version_configs(
        part_number=PartNumber.CAP_XCR_C,
        interface=Interface.CAN,
        version_configs={
            "2.4.0": VersionConfig.from_version(
                version="2.4.0",
                config_file=LayeredConfig.from_xcf(
                    config_files.CAP_XCR_C_2_2_0_CONFIG
                ).assert_feedbacks({
                    FeedbackSelectorRegisters.COMMUTATION: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.REFERENCE: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.VELOCITY: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.POSITION: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.AUXILIARY: FeedbackSensorType.ABS1,
                }),
                dictionary_type=DictionaryType.XDF_V2,
                extra_data={
                    __EXECUTION_POLICY_KEY: "always",
                    RANDOM_COMBINATIONS_SLICE_KEY: 0.1,
                    SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                    __TEST_CONFIGS_KEY: {
                        "CAN_TEST_SESSIONS": PyTestConfig(
                            markers="canopen",
                            run_test_stage_uid="canopen_capitan_2.4.0",
                            stage_name="CANopen Capitan - FW. 2.4.0",
                        )
                    },
                },
            ),
            "2.10.0": VersionConfig.from_version(
                version="2.10.0",
                config_file=LayeredConfig.from_xcf(
                    config_files.CAP_XCR_C_2_2_0_CONFIG
                ).assert_feedbacks({
                    FeedbackSelectorRegisters.COMMUTATION: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.REFERENCE: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.VELOCITY: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.POSITION: FeedbackSensorType.ABS1,
                    FeedbackSelectorRegisters.AUXILIARY: FeedbackSensorType.ABS1,
                }),
                dictionary_type=DictionaryType.XDF_V2,
                extra_data={
                    __EXECUTION_POLICY_KEY: "never",
                    SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                    __TEST_CONFIGS_KEY: {
                        "CAN_TEST_SESSIONS": PyTestConfig(
                            markers="canopen",
                            run_test_stage_uid="canopen_capitan_2.10.0",
                            stage_name="CANopen Capitan - FW. 2.10.0",
                        )
                    },
                },
            ),
        },
    ),
})


ECAT_MULTISLAVE_SETUP = MultiRackServiceConfigSpecifier.create(
    identifier="ECAT_MULTISLAVE",
    specifiers=[
        ECAT_SETUP.get_specifier_by_identifier_with_version(
            identifier=PartNumber.EVE_XCR_E, version="2.8.1"
        ),
        ECAT_SETUP.get_specifier_by_identifier_with_version(
            identifier=PartNumber.CAP_XCR_E, version="2.11.0"
        ),
    ],
    extra_data={
        __EXECUTION_POLICY_KEY: "always",
        RANDOM_COMBINATIONS_SLICE_KEY: 0.1,
        SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
        __TEST_CONFIGS_KEY: {
            "ECAT_TEST_SESSIONS": PyTestConfig(
                markers="soem_multislave",
                run_test_stage_uid="ethercat_multislave",
                stage_name="EtherCAT Multislave",
            )
        },
    },
)

SIRIUS_SETUP = RackServiceConfigSpecifier.from_version_configs(
    part_number=PartNumber.EVS_NET_E,
    interface=Interface.ECAT,
    version_configs={
        # BiSS-C tests are flaky on 2.10.0 should pass on 2.11.0
        "2.11.0": VersionConfig.from_version(
            version="2.11.0",
            dictionary_type=DictionaryType.XDF_V3,
            config_file=LayeredConfig
            .from_xcf(config_files.SIRIUS_EVS_NET_E_2_11_0_CONFIG)
            .assert_feedbacks({
                FeedbackSelectorRegisters.COMMUTATION: FeedbackSensorType.ABS1,
                FeedbackSelectorRegisters.REFERENCE: FeedbackSensorType.ABS1,
                FeedbackSelectorRegisters.VELOCITY: FeedbackSensorType.ABS1,
                FeedbackSelectorRegisters.POSITION: FeedbackSensorType.ABS1,
                FeedbackSelectorRegisters.AUXILIARY: FeedbackSensorType.ABS1,
            })
            # Match the BiSS-C protocol applied to ABS_ENCODER_2 via feedback_configuration below.
            .override_reg("FBK_SSI2_PROTOCOL", 0),
            extra_data={
                __EXECUTION_POLICY_KEY: "always",
                SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                __TEST_CONFIGS_KEY: {
                    "SIRIUS_TEST_SESSIONS": PyTestConfig(
                        markers="soem",
                        run_test_stage_uid="ethercat_everest_s_2.11.0",
                        stage_name="SIRIUS EVS-NET-E (BiSS-C) Tests - FW. 2.11.0",
                    )
                },
            },
            feedback_configuration=FeedbackConfiguration.from_configurable(
                abs_encoder_1_configuration=EncoderConfiguration(
                    protocol=EncoderProtocol.BIS3, resolution_bits=17
                ),
                abs_encoder_2_configuration=EncoderConfiguration(
                    protocol=EncoderProtocol.BIS3, resolution_bits=17
                ),
            ),
        ),
        "2.10.0": VersionConfig.from_version(
            version="2.10.0",
            dictionary_type=DictionaryType.XDF_V3,
            config_file=LayeredConfig
            .from_xcf(config_files.SIRIUS_EVS_NET_E_2_10_0_CONFIG)
            .assert_feedbacks({
                FeedbackSelectorRegisters.COMMUTATION: FeedbackSensorType.ABS1,
                FeedbackSelectorRegisters.REFERENCE: FeedbackSensorType.ABS1,
                FeedbackSelectorRegisters.VELOCITY: FeedbackSensorType.ABS1,
                FeedbackSelectorRegisters.POSITION: FeedbackSensorType.ABS1,
                FeedbackSelectorRegisters.AUXILIARY: FeedbackSensorType.ABS1,
            })
            # Match the SSI1 protocol applied to ABS_ENCODER_2 via feedback_configuration below.
            .override_reg("FBK_SSI2_PROTOCOL", 1),
            extra_data={
                __EXECUTION_POLICY_KEY: "always",
                RANDOM_COMBINATIONS_SLICE_KEY: 0.1,
                SAMPLING_MULTIPLIER_KEY: SAMPLING_MULTIPLIER,
                __TEST_CONFIGS_KEY: {
                    "SIRIUS_TEST_SESSIONS": PyTestConfig(
                        markers="soem",
                        run_test_stage_uid="ethercat_everest_s_2.10.0",
                        stage_name="SIRIUS EVS-NET-E (SSI) Tests - FW. 2.10.0",
                    )
                },
            },
            feedback_configuration=FeedbackConfiguration.from_configurable(
                abs_encoder_1_configuration=EncoderConfiguration(
                    protocol=EncoderProtocol.SSI1, resolution_bits=17
                ),
                abs_encoder_2_configuration=EncoderConfiguration(
                    protocol=EncoderProtocol.SSI1, resolution_bits=10
                ),
            ),
        ),
    },
)
