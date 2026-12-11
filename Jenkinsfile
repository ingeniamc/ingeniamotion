@Library('cicd-lib@f25b875801211defa3047830bdb6da93ec08814a') _

import python.VirtualEnvironment
import python.VEnvManager
import pytest.TestSession
import pytest.TestGroup
import pytest.PyTestManager
import pytest.PyTestParams
import pytest.TestSessionScheduler
import utils.BuildParamUtils

def SW_NODE = "windows-slave"
def ECAT_NODE = "ecat-test"
def ECAT_NODE_LOCK = "test_execution_lock_ecat"
def CAN_NODE = "canopen-test"
def CAN_NODE_LOCK = "test_execution_lock_can"
def SIRIUS_NODE = "RA-RD-CT-SIRIUS"

def LIN_DOCKER_IMAGE = "ingeniacontainers.azurecr.io/docker-python:1.8"
def WIN_DOCKER_IMAGE = "ingeniacontainers.azurecr.io/win-python-builder:1.9"
def PUBLISHER_DOCKER_IMAGE = "ingeniacontainers.azurecr.io/publisher:1.8"

def WIN_DOCKER_TMP_PATH = "C:\\Users\\ContainerAdministrator\\ingeniamotion"
def LIN_DOCKER_TMP_PATH = "/tmp/ingeniamotion"

def DEFAULT_PYTHON_VERSION = "3.11"
def ALL_PYTHON_VERSIONS = ["3.11", "3.12", "3.13", "3.14"] as Set
def PYTHON_VERSION_MIN = "3.11"
def PYTHON_VERSION_MAX = "3.14"
def BRANCH_NAME_MASTER = "master"
def DEFAULT_LOGGING_LEVEL = 'INFO'
def DISTEXT_PROJECT_DIR = "doc/ingeniamotion"

/* List of markers that require hardware */
def HARDWARE_MARKERS = ["ethernet", "soem", "soem_multislave", "canopen", "fsoe", "fsoe_phase2"]

/* GitHub credentials for SSH and HTTPS access */
def GITHUB_SSH_CREDENTIALS_ID = 'GithubSSH'
def GITHUB_HTTPS_CREDENTIALS_ID = 'IngeniaJenkinsGitHub'

def withGithubCredentials = { Closure body ->
    withCredentials([
        sshUserPrivateKey(
            credentialsId: GITHUB_SSH_CREDENTIALS_ID,
            keyFileVariable: 'GITHUB_SSH_KEY'
        )
    ]) {
        def sshKeyPath = env.GITHUB_SSH_KEY.replace('\\', '/')
        withEnv([
            // Use Jenkins' SSH key for GitHub and avoid prompts during clone.
            "GIT_SSH_COMMAND=ssh -i \"${sshKeyPath}\" -o IdentitiesOnly=yes -o StrictHostKeyChecking=no",
            // Rewrite GitHub HTTPS dependency URLs to SSH so the key is used.
            'GIT_CONFIG_COUNT=1',
            'GIT_CONFIG_KEY_0=url.git@github.com:.insteadOf',
            'GIT_CONFIG_VALUE_0=https://github.com/',
            // Make Poetry use system Git, which honors the settings above.
            'POETRY_SYSTEM_GIT_CLIENT=true',
        ]) {
            body()
        }
    }
}

VEnvManager venvManager = new VEnvManager(
    pipeline: this,
    default_python_version: DEFAULT_PYTHON_VERSION,
    poetry_default_install_command: "poetry sync --all-groups"
)

PyTestManager testManager = new PyTestManager(pipeline: this, venvManager: venvManager)

/* Define default base test sessions to be used/overridden in stages */
TestSession TEST_SESSIONS = new TestSession(
    covPackageName: "ingeniamotion",
    covFromSitePackages: false,
    useTimeline: false,
    useProfilers: false,
    startWiresharkTimeoutS: 10.0,
    importMode: "importlib",
    enableSetupCompatibilityCheck: true,
    setAttApiToken: true
)
TestSession HW_TEST_SESSIONS = TEST_SESSIONS.override()
TestGroup CAN_TESTS = testManager.createGroup("CAN_TEST_SESSIONS", HW_TEST_SESSIONS.override())
TestGroup ETH_TESTS = testManager.createGroup("ETH_TEST_SESSIONS", HW_TEST_SESSIONS.override())
TestSessionScheduler CAN_MACHINE_SCHEDULER = new TestSessionScheduler([CAN_TESTS, ETH_TESTS])
TestGroup ECAT_TESTS = testManager.createGroup("ECAT_TEST_SESSIONS", HW_TEST_SESSIONS.override())
TestGroup LINUX_DOCKER_TESTS = testManager.createGroup("LINUX_DOCKER_TEST_SESSIONS", TEST_SESSIONS.override())
TestGroup WIN_DOCKER_TESTS = testManager.createGroup("WIN_DOCKER_TEST_SESSIONS", TEST_SESSIONS.override())
TestGroup SIRIUS_TESTS = testManager.createGroup("SIRIUS_TEST_SESSIONS", HW_TEST_SESSIONS.override())

/* Build develop every day at 19:00 UTC (21:00 Barcelona Time), running MIN and MAX python versions */
/*
 * Cron schedules for the develop branch:
 *
 * Nightly builds (every day):
 *   19:00 UTC (21:00 Barcelona Time)
 *   → Sets RUN_POLICY_NIGHTLY=true so that tests gated on the 'nightly' policy will run.
 *
 * Weekend extra builds (Saturday & Sunday only):
 *   08:00, 14:00 UTC (10:00, 16:00 Barcelona Time)
 *   → Sets RUN_POLICY_NIGHTLY=true and RUN_POLICY_WEEKEND=true so that tests gated on
 *     either 'nightly' or 'weekends' policy will run.
 */
def NIGHTLY_CRON = '0 19 * * * % PYTHON_VERSIONS=MIN_MAX;WIRESHARK_LOGGING=true;RUN_POLICY_NIGHTLY=true'
def WEEKEND_CRON   = '0 8,14 * * 6-7 % PYTHON_VERSIONS=All;RUN_POLICY_NIGHTLY=true;RUN_POLICY_WEEKEND=true'
def CRON_SETTINGS = BRANCH_NAME == "develop" ? "${NIGHTLY_CRON}\n${WEEKEND_CRON}" : ""

def pipelineParams = PyTestParams.pytestParams(this, currentBuild, [
    branchName: env.BRANCH_NAME,
    branchNameMaster: BRANCH_NAME_MASTER,
    runWithParametersConfig: [
        default: 'Set to last build',
    ],
    testSessionFilterConfig: [
        choices: [
            '.*',
            'virtual_.*',
            'unit_.*',
            'canopen.*',
            'ethernet.*',
            'canopen_everest.*',
            'canopen_capitan.*',
            'ethernet_everest.*',
            'ethernet_capitan.*',
            'ethercat.*',
            'ethercat_everest.*',
            'ethercat_capitan.*',
            'ethercat_everest_s.*',
            'ethercat_multislave.*',
            'fsoe.*',
            'fsoe_phase1.*',
            'fsoe_phase2.*'
        ],
    ],
    pytestLoggingLevelConfig: [
        default: DEFAULT_LOGGING_LEVEL,
    ],
    wiresharkLoggingConfig: [
        default: PyTestParams.BooleanParameterDefault.TRUE_ONLY_ON_DEVELOP_BRANCH,
    ],
    timelineConfig: [
        default: PyTestParams.BooleanParameterDefault.TRUE_ONLY_ON_DEVELOP_BRANCH,
    ],
    profilersConfig: [
        default: PyTestParams.BooleanParameterDefault.TRUE_ONLY_ON_DEVELOP_BRANCH,
    ],
    flakyFailuresNonBlockingConfig: [
        default: PyTestParams.BooleanParameterDefault.TRUE_ONLY_ON_NON_DEVELOP_MASTER_BRANCH,
    ],
    checkStateScopeConfig: [
        default: 'session',
    ],
])

properties([
    buildDiscarder(
        logRotator(
            daysToKeepStr: env.BRANCH_NAME == 'develop' ? '180' : '90',
            numToKeepStr: env.BRANCH_NAME == 'develop' ? '50' : '10',
            artifactDaysToKeepStr: env.BRANCH_NAME == 'develop' ? '60' : '30',
            artifactNumToKeepStr: env.BRANCH_NAME == 'develop' ? '20' : '5',
        )
    ),
    pipelineTriggers([parameterizedCron(CRON_SETTINGS)]),
    parameters(pipelineParams + [
        string(
            name: 'SAMPLING_MULTIPLIER',
            defaultValue: '1',
            description: 'Multiplier applied to randomized sample sizes in tests that support it'
        )
    ])
])

pipeline {
    agent none
    options {
        timestamps()
    }
    environment {
        SAMPLING_MULTIPLIER = "${params.SAMPLING_MULTIPLIER}"
    }
    stages {
        stage('Inspect pipeline parameters') {
            steps {
                echo("${PyTestParams.configSummary(params, env, currentBuild)}")
            }
        }
        stage('Prepare test sessions') {
            agent {
                docker {
                    label 'lin-worker'
                    image LIN_DOCKER_IMAGE
                }
            }
            environment {
                VENV_WORKING_FOLDER = "${LIN_DOCKER_TMP_PATH}"
            }
            steps {
                script {
                    // Determine which Python versions to run tests against based on branch and parameters
                    Set pythonVersions
                    if (env.BRANCH_NAME == 'master') {
                        pythonVersions = ALL_PYTHON_VERSIONS
                    } else if (env.BRANCH_NAME.startsWith('release/')) {
                        pythonVersions = ALL_PYTHON_VERSIONS
                    } else {
                        def selectedPythonVersions = PyTestParams.readValue(params, 'pythonVersions', env)
                        if (selectedPythonVersions == "MIN_MAX") {
                            pythonVersions = [PYTHON_VERSION_MIN, PYTHON_VERSION_MAX] as Set
                        } else if (selectedPythonVersions == "MIN") {
                            pythonVersions = [PYTHON_VERSION_MIN] as Set
                        } else if (selectedPythonVersions == "MAX") {
                            pythonVersions = [PYTHON_VERSION_MAX] as Set
                        } else if (selectedPythonVersions == "All") {
                            pythonVersions = ALL_PYTHON_VERSIONS
                        } else { // Branch-indexing
                            pythonVersions = [PYTHON_VERSION_MIN] as Set
                        }
                    }

                    // Set dynamic properties according to job and parameters
                    TEST_SESSIONS.setAttributeInCascade(
                        runInVirtualEnvs: venvManager.pythonVersionsToDefaultVenvNames(pythonVersions),
                        jobName: "${env.JOB_NAME}-#${env.BUILD_NUMBER}",
                        checkStateScope: PyTestParams.readValue(params, 'checkStateScope'),
                        archiveData: "*",
                        testSelectionRepeatCount: PyTestParams.readValue(params, 'pytestRepeatCounts'),
                        logLevel: PyTestParams.readValue(params, 'pytestLoggingLevel'),
                        useTimeline: PyTestParams.readValue(params, 'timeline', env, currentBuild),
                        useProfilers: PyTestParams.readValue(params, 'profilers', env, currentBuild),
                        flakyFailuresNonBlocking: PyTestParams.readValue(
                            params, 'flakyFailuresNonBlocking', env, currentBuild
                        )
                    )
                    def wiresharkLogging = PyTestParams.readValue(params, 'wiresharkLogging', env, currentBuild)


                    // Configure if ECAT and ETH sessions use Wireshark logging based on parameter
                    ECAT_TESTS.baseTestSession.setAttributeInCascade(useWiresharkLogging: wiresharkLogging)
                    ETH_TESTS.baseTestSession.setAttributeInCascade(useWiresharkLogging: wiresharkLogging)
                    // Sirius tests should only run on python 3.12
                    SIRIUS_TESTS.baseTestSession.setAttributeInCascade(
                        runInVirtualEnvs: venvManager.pythonVersionsToDefaultVenvNames(["3.12"] as Set),
                        useWiresharkLogging: wiresharkLogging
                    )

                    testManager.testSessionFilter = PyTestParams.readValue(params, 'testSessionFilter')
                    testManager.testSessionSelection = PyTestParams.readValue(params, 'pytestSelection')

                    // Parse run policy tags from boolean parameters
                    def runPolicyTags = [] as Set
                    if (PyTestParams.readValue(params, 'runPolicyNightly', env, currentBuild)) { runPolicyTags.add("nightly") }
                    if (PyTestParams.readValue(params, 'runPolicyWeekend', env, currentBuild)) { runPolicyTags.add("weekends") }
                    testManager.runPolicyTags = runPolicyTags

                    echo("Test sessions have been configured to run with the following base configuration:\n${TEST_SESSIONS.configSummary()}")

                    // Create a minimal virtual environment for specifier export and test collection
                    venvManager.copyToWorkingFolder()

                    withGithubCredentials {
                        venvManager.createPoetryEnvironment()
                    }

                    // Export specifiers and populate TestGroup sessions (policy + uid-regex evaluated here).
                    testManager.buildTestSessions("tests.setups.rack_specifiers")
                    testManager.buildTestSessions("tests.setups.virtual_drive")

                    if ((env.BRANCH_NAME == 'develop' || env.BRANCH_NAME.startsWith('release/')) && BuildParamUtils.isBranchEventBuild(currentBuild)) {
                        HW_TEST_SESSIONS.setAttributeInCascade(
                            shouldRun: false,
                            skipReason: 'Develop/release webhook/indexing builds do not run hardware tests',
                        )
                    }

                    // Register manual test sessions
                    WIN_DOCKER_TESTS.addSession(
                        uid: "unit_tests",
                        markers: PyTestManager.markersExcludeString(HARDWARE_MARKERS + ["virtual"]),
                        stageName: "Unit Tests (Windows)")

                    testManager.echoTestGroupsSummary()
                    testManager.collectTestsForDashboard()
                    testManager.resolveSessions()
                    testManager.calculateSelectionCoverage()
                    testManager.generateTestDashboard()
                }
            }
        }

        stage('Build and Tests') {
            parallel {
                stage('Build and Publish') {
                    stages {
                        stage('Build Windows') {
                            agent {
                                docker {
                                    label SW_NODE
                                    image WIN_DOCKER_IMAGE
                                }
                            }
                            environment {
                                VENV_WORKING_FOLDER = "${WIN_DOCKER_TMP_PATH}"
                            }
                            stages {
                                stage('Check Dependencies') {
                                    steps {
                                        script {
                                            def excludeManagers = ['poetry:tests', 'git_submodules']
                                            if (env.BRANCH_NAME != 'master' && !env.BRANCH_NAME.startsWith('release/')) {
                                                excludeManagers.add('jenkins_shared_library')
                                            }
                                            checkDependencies(excludeManagers: excludeManagers)
                                        }
                                    }
                                }
                                stage('Move workspace') {
                                    steps {
                                        script {
                                            cleanUntracked(excludePatterns: ['.venv*'])
                                            venvManager.copyToWorkingFolder()
                                        }
                                    }
                                }
                                stage('Create virtual environments') {
                                    steps {
                                        script {
                                            withGithubCredentials {
                                                venvManager.createPoetryEnvironments(
                                                    pythonVersions: venvManager.defaultVenvNamesToVersion(WIN_DOCKER_TESTS.baseTestSession.runInVirtualEnvs) + [DEFAULT_PYTHON_VERSION] as Set,
                                                    installCommand: "poetry sync --all-groups --extras fsoe"
                                                )
                                            }
                                        }
                                    }
                                }
                                stage('Run Docker tests (Windows)') {
                                    when {
                                        expression {
                                            WIN_DOCKER_TESTS.anyShouldRun()
                                        }
                                    }
                                    steps {
                                        script {
                                            WIN_DOCKER_TESTS.runTestStages()
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                stage('Linux Docker Tests and Documentation') {
                    agent {
                        docker {
                            label 'lin-worker'
                            image LIN_DOCKER_IMAGE
                            args '--memory=1500m --memory-swap=1500m --cpus=0.75 --pids-limit=1024'
                        }
                    }
                    environment {
                        VENV_WORKING_FOLDER = "${LIN_DOCKER_TMP_PATH}"
                    }
                    stages {
                        stage('Move workspace') {
                            steps {
                                script {
                                    cleanUntracked(excludePatterns: ['.venv*'])
                                    venvManager.copyToWorkingFolder()
                                }
                            }
                        }
                        stage('Create virtual environments') {
                            steps {
                                script {
                                    withGithubCredentials {
                                        venvManager.createPoetryEnvironments(
                                            pythonVersions: venvManager.defaultVenvNamesToVersion(LINUX_DOCKER_TESTS.baseTestSession.runInVirtualEnvs) + [DEFAULT_PYTHON_VERSION] as Set,
                                            installCommand: "poetry sync --all-groups --extras fsoe"
                                        )
                                    }
                                }
                            }
                        }
                        stage('Build wheels') {
                            steps {
                                script {
                                    venvManager.runInWorkingFolder("rm -rf dist")
                                    venvManager.withPython(DEFAULT_PYTHON_VERSION) { venv ->
                                        venv.run("poetry run poe build")
                                    }
                                    venvManager.copyFromWorkingFolder("dist/")
                                }
                                archiveArtifacts artifacts: "dist/*"
                            }
                        }
                        stage('Publish Novanta PyPi') {
                            steps {
                                publishNovantaPyPi('dist/*')
                            }
                        }
                        stage('Publish PyPi') {
                            when {
                                branch 'master'
                            }
                            steps {
                                publishPyPi('dist/*')
                            }
                        }
                        stage('Verification and Documentation') {
                            steps {
                                script {
                                    def checks = [:]
                                    checks['Type analysis'] = {
                                        stage('Make a static type analysis') {
                                            venvManager.withPython(DEFAULT_PYTHON_VERSION) { venv ->
                                                venv.run("poetry run poe type")
                                            }
                                        }
                                    }
                                    checks['Formatting'] = {
                                        stage('Check formatting') {
                                            venvManager.withPython(DEFAULT_PYTHON_VERSION) { venv ->
                                                venv.run("poetry run poe format")
                                            }
                                        }
                                    }
                                    checks['Linux tests'] = {
                                        stage('Run Linux Docker tests') {
                                            if (LINUX_DOCKER_TESTS.anyShouldRun()) {
                                                LINUX_DOCKER_TESTS.runTestStages()
                                            } else {
                                                org.jenkinsci.plugins.pipeline.modeldefinition.Utils
                                                    .markStageSkippedForConditional('Run Linux Docker tests')
                                            }
                                        }
                                    }
                                    checks['Documentation'] = {
                                        stage('Generate documentation') {
                                            venvManager.withPython(DEFAULT_PYTHON_VERSION) { venv ->
                                                venv.run("poetry run poe docs")
                                            }
                                            venvManager.copyFromWorkingFolder("_docs/")
                                            archiveArtifacts artifacts: '_docs/**'
                                        }
                                    }
                                    checks['failFast'] = false
                                    parallel checks
                                }
                            }
                        }
                        stage('Publish documentation') {
                            when {
                                branch BRANCH_NAME_MASTER
                            }
                            steps {
                                publishDistExt('_docs', DISTEXT_PROJECT_DIR, true)
                            }
                        }
                    }
                }
                stage('EtherCAT - Tests') {
                    when {
                        beforeOptions true
                        beforeAgent true
                        expression {
                            ECAT_TESTS.anyShouldRun()
                        }
                    }
                    options {
                        lock(ECAT_NODE_LOCK)
                    }
                    agent {
                        label ECAT_NODE
                    }
                    stages {
                        stage('Clean workspace') {
                            steps {
                                script {
                                    cleanUntracked(excludePatterns: ['.venv*'])
                                }
                            }
                        }
                        stage('Create virtual environments') {
                            steps {
                                script {
                                    withGithubCredentials {
                                        venvManager.createPoetryEnvironments(
                                            pythonVersions: venvManager.defaultVenvNamesToVersion(ECAT_TESTS.baseTestSession.runInVirtualEnvs),
                                            installCommand: "poetry sync --all-groups --extras fsoe"
                                        )
                                    }
                                }
                            }
                        }
                        stage('Run EtherCAT Tests') {
                            steps {
                                script {
                                    ECAT_TESTS.runTestStages()
                                }
                            }
                        }
                    }
                }
                stage('SIRIUS EtherCAT - Tests') {
                    when {
                        beforeOptions true
                        beforeAgent true
                        expression {
                            SIRIUS_TESTS.anyShouldRun()
                        }
                    }
                    agent {
                        label SIRIUS_NODE
                    }
                    stages {
                        stage('Clean workspace') {
                            steps {
                                script {
                                    cleanUntracked(excludePatterns: ['.venv*'])
                                }
                            }
                        }
                        stage('Create virtual environments') {
                            steps {
                                script {
                                    withGithubCredentials {
                                        venvManager.createPoetryEnvironments(
                                            pythonVersions: venvManager.defaultVenvNamesToVersion(SIRIUS_TESTS.baseTestSession.runInVirtualEnvs),
                                            installCommand: "poetry sync --all-groups --extras fsoe"
                                        )
                                    }
                                }
                            }
                        }
                        stage('Run SIRIUS EtherCAT Tests') {
                            steps {
                                script {
                                    SIRIUS_TESTS.runTestStages()
                                }
                            }
                        }
                    }
                }
                stage('CANopen/Ethernet - Tests') {
                    when {
                        beforeOptions true
                        beforeAgent true
                        expression {
                            CAN_MACHINE_SCHEDULER.anyShouldRun()
                        }
                    }
                    options {
                        lock(CAN_NODE_LOCK)
                    }
                    agent {
                        label CAN_NODE
                    }
                    stages {
                        stage('Clean workspace') {
                            steps {
                                script {
                                    cleanUntracked(excludePatterns: ['.venv*'])
                                }
                            }
                        }
                        stage('Create virtual environments') {
                            steps {
                                script {
                                    withGithubCredentials {
                                        venvManager.createPoetryEnvironments(
                                            pythonVersions: venvManager.defaultVenvNamesToVersion(HW_TEST_SESSIONS.runInVirtualEnvs),
                                        )
                                    }
                                }
                            }
                        }
                        stage('Run CANopen/Ethernet Tests') {
                            steps {
                                script {
                                    CAN_MACHINE_SCHEDULER.runTestStages()
                                }
                            }
                        }
                    }
                }
            }
        }

        stage('Publish coverage') {
            agent {
                docker {
                    label 'lin-worker'
                    image LIN_DOCKER_IMAGE
                }
            }
            environment {
                VENV_WORKING_FOLDER = "${LIN_DOCKER_TMP_PATH}"
            }
            steps {
                script {
                    def coverage_files = testManager.getCoverageFiles()
                    venvManager.copyToWorkingFolder()
                    withGithubCredentials {
                        venvManager.createPoetryEnvironment(
                            installCommand: "poetry sync --all-groups --extras fsoe"
                        )
                    }
                    if (coverage_files) {
                        venvManager.withPython(DEFAULT_PYTHON_VERSION) { venv ->
                            venv.run("poetry run poe cov-combine -- ${coverage_files.join(' ')}")
                            venv.run("poetry run poe cov-report")
                        }
                        venvManager.copyFromWorkingFolder("coverage.xml")
                        recordCoverage(tools: [[parser: 'COBERTURA', pattern: 'coverage.xml']])
                        archiveArtifacts artifacts: '*.xml'
                    }
                    testManager.generateTestDashboard()
                }
            }
        }
    }
}
