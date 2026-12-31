"""Tests for the GitHub workflows guarding the repository."""
import os
import re
import shlex
import shutil
import subprocess  # ruff: ignore[suspicious-subprocess-import]
import sys
import tempfile
import textwrap
import tomllib
import unittest
from pathlib import Path
from typing import Any

GITHUB = Path(__file__).parents[2] / '.github'

WORKFLOWS = GITHUB / 'workflows'

CALL = 'uses: ./.github/workflows/checks.yml'

USES = re.compile(r'^\s*(?:- )?uses: (\S+)(.*)$', re.MULTILINE)

PINNED = re.compile(r'^[\w.-]+/[\w./-]+@[0-9a-f]{40}$')

JOB = re.compile(r'^  ([\w-]+):$', re.MULTILINE)

CLASSIFIER = re.compile(r'^Programming Language :: Python :: (3\.\d+)$')

MATRIX = re.compile(r'^\s*python-version: \[(.*)\]$', re.MULTILINE)

SUITE = re.compile(r'^\s*(pytest cubing_algs.*)$', re.MULTILINE)

WHEEL_TRIAL = re.compile(
    r'^( +)CIBW_TEST_COMMAND: >-\n((?:\1  \S.*\n)+)', re.MULTILINE,
)

GL_TESTS = re.compile(r'cubing_algs/tests/test_display_gl_\w+\.py')

VERSION_STEP = 'Checking the version against the tags'

GIT = shutil.which('git')

BASH = shutil.which('bash')

# Author and committer of the commits of the throwaway repository
GIT_IDENTITY = {
    'GIT_AUTHOR_NAME': 'CI',
    'GIT_AUTHOR_EMAIL': 'ci@example.invalid',
    'GIT_COMMITTER_NAME': 'CI',
    'GIT_COMMITTER_EMAIL': 'ci@example.invalid',
}

EXTENSION_CALLS = {
    'cubing_algs.extensions.partial': '.to_partial_algorithm(',
    'cubing_algs.extensions.rotate': '.rotate(',
    'cubing_algs.extensions.twophase': '.to_algorithm(',
}


def read_workflow(name: str) -> str:
    """
    Read a workflow of the repository.

    Args:
        name: The file name of the workflow.

    Returns:
        The content of the workflow.

    """
    return (WORKFLOWS / name).read_text(encoding='utf-8')


def read_pyproject() -> dict[str, Any]:
    """
    Read the configuration of the project.

    Returns:
        The content of pyproject.toml.

    """
    return tomllib.loads(
        (GITHUB.parent / 'pyproject.toml').read_text(encoding='utf-8'),
    )


def read_pip_updates() -> list[str]:
    """
    Read the entries of Dependabot watching the Python packages.

    Returns:
        The text of each entry of the pip ecosystem.

    """
    dependabot = (GITHUB / 'dependabot.yml').read_text(encoding='utf-8')

    return [
        update
        for update in dependabot.split('\n  - ')[1:]
        if update.startswith('package-ecosystem: "pip"')
    ]


def read_latest_classified_python() -> str:
    """
    Read the latest Python version named by the classifiers.

    Returns:
        The latest version, as written in its classifier.

    """
    versions = [
        match.group(1)
        for classifier in read_pyproject()['project']['classifiers']
        if (match := CLASSIFIER.match(classifier))
    ]

    return max(
        versions,
        key=lambda version: tuple(int(part) for part in version.split('.')),
    )


def read_wheel_trial() -> str:
    """
    Read the command that tries each wheel before its publication.

    Returns:
        The command on one line, as YAML folds its block.

    """
    trials = WHEEL_TRIAL.findall(read_workflow('release.yml'))

    return ' '.join(trials[0][1].split())


def read_step_run(workflow: str, name: str) -> str:
    """
    Read the shell script of a step of a workflow.

    Args:
        workflow: The content of the workflow.
        name: The name of the step.

    Returns:
        The script of its `run: |` block, dedented.

    Raises:
        ValueError: When the step has other keys before its run block,
            where another step's script could be read in its place.

    """
    lines = workflow.split(f'\n    - name: {name}\n', 1)[1].splitlines()
    if lines[0] != '      run: |':
        message = f'The step {name!r} does not start with its run block'
        raise ValueError(message)
    script = []
    for line in lines[1:]:
        if line.strip() and not line.startswith(' ' * 8):
            break
        script.append(line)

    return textwrap.dedent('\n'.join(script))


def split_jobs(workflow: str) -> dict[str, str]:
    """
    Split the jobs of a workflow into their own texts.

    Args:
        workflow: The content of the workflow.

    Returns:
        The text of each job, by its name.

    """
    jobs = workflow[workflow.index('\njobs:\n'):]
    names = list(JOB.finditer(jobs))
    ends = [match.start() for match in names[1:]] + [len(jobs)]

    return {
        match.group(1): jobs[match.end():end]
        for match, end in zip(names, ends, strict=True)
    }


@unittest.skipUnless(
    WORKFLOWS.is_dir(), 'The workflows are only in the repository',
)
class TestWorkflows(unittest.TestCase):
    """The static checks have to block the CI and the release."""

    def test_no_step_continues_on_error(self) -> None:
        """Test that no step of a workflow is allowed to fail."""
        for path in WORKFLOWS.glob('*.yml'):
            with self.subTest(workflow=path.name):
                self.assertNotIn(
                    'continue-on-error', read_workflow(path.name),
                )

    def test_checks_run_mypy_and_ruff(self) -> None:
        """
        Test that the checks run both tools, with the GL extra typed.

        Ruff runs over the whole tree, as the documented `ruff check`
        (QUA-006): a narrower scope let the notebooks drift.
        """
        checks = read_workflow('checks.yml')
        lines = [line.strip() for line in checks.splitlines()]

        self.assertIn('workflow_call:', checks)
        self.assertIn('pip install -e .[dev,opengl]', checks)
        self.assertIn('mypy cubing_algs --strict', checks)
        self.assertIn('ruff check', lines)

    def test_kwalitee_calls_checks(self) -> None:
        """Test that the CI runs the checks."""
        self.assertIn(CALL, read_workflow('kwalitee.yml'))

    def test_kwalitee_runs_on_schedule(self) -> None:
        """Test that the CI also runs without a push, to catch outer breaks."""
        kwalitee = read_workflow('kwalitee.yml')

        self.assertIn('schedule:', kwalitee)
        self.assertIn('- cron: ', kwalitee)

    def test_dependabot_watches_actions(self) -> None:
        """Test that Dependabot keeps the actions of the workflows current."""
        dependabot = (GITHUB / 'dependabot.yml').read_text(encoding='utf-8')

        self.assertIn('package-ecosystem: "github-actions"', dependabot)
        self.assertIn('target-branch: "develop"', dependabot)

    def test_dependabot_watches_pip(self) -> None:
        """Test that Dependabot proposes the updates of the pinned packages."""
        updates = read_pip_updates()

        self.assertEqual(len(updates), 1)
        self.assertIn('directory: "/"', updates[0])
        self.assertIn('target-branch: "develop"', updates[0])
        self.assertIn('interval: "weekly"', updates[0])

    def test_dependabot_keeps_the_floors(self) -> None:
        """
        Test that Dependabot leaves a range that admits the new version.

        Its default strategy raises the floors of pyproject.toml at each
        release, past the versions the code needs (OPS-013).
        """
        self.assertIn(
            '\n    versioning-strategy: increase-if-necessary\n',
            read_pip_updates()[0],
        )

    def test_dependabot_leaves_the_setuptools_ceiling(self) -> None:
        """Test that a major version of setuptools is never proposed."""
        self.assertIn(
            '\n    ignore:\n'
            '      - dependency-name: "setuptools"\n'
            '        update-types: ["version-update:semver-major"]\n',
            read_pip_updates()[0],
        )

    def test_kwalitee_tries_latest_classified_python(self) -> None:
        """Test that the matrix runs the latest Python of the classifiers."""
        matrices = MATRIX.findall(read_workflow('kwalitee.yml'))

        self.assertEqual(len(matrices), 1)
        self.assertIn(
            f'"{read_latest_classified_python()}"', matrices[0].split(', '),
        )

    def test_release_needs_checks(self) -> None:
        """Test that nothing is published before the checks pass."""
        release = read_workflow('release.yml')

        self.assertIn(CALL, release)
        self.assertIn('needs: Checks', release)

    def test_actions_pinned_by_sha(self) -> None:
        """Test that each outer action is pinned by a commit, tag noted."""
        for path in WORKFLOWS.glob('*.yml'):
            for ref, comment in USES.findall(read_workflow(path.name)):
                if ref.startswith('./'):
                    continue
                with self.subTest(workflow=path.name, action=ref):
                    self.assertRegex(ref, PINNED)
                    self.assertRegex(comment, r'^ # v\d')

    def test_only_publish_holds_id_token(self) -> None:
        """Test that the job holding the PyPI token runs no installed code."""
        release = read_workflow('release.yml')
        jobs = split_jobs(release)

        self.assertEqual(release.count('id-token'), 1)
        self.assertIn('id-token: write', jobs['Publish'])
        self.assertNotIn('run:', jobs['Publish'])
        self.assertEqual(
            [ref.split('@')[0] for ref, _ in USES.findall(jobs['Publish'])],
            ['actions/download-artifact', 'pypa/gh-action-pypi-publish'],
        )

    def test_wheel_trial_calls_each_extension(self) -> None:
        """
        Test that no C extension is left out of the trial of a wheel.

        The suite runs them for one CPython and glibc alone: an extension
        that only loads would be published broken elsewhere (OPS-017).
        """
        modules = read_pyproject()['tool']['setuptools']['ext-modules']
        trial = read_wheel_trial()

        self.assertEqual(
            {module['name'] for module in modules}, set(EXTENSION_CALLS),
        )
        for name, call in EXTENSION_CALLS.items():
            with self.subTest(extension=name):
                self.assertIn(call, trial)

    def test_wheel_trial_refuses_the_fallback(self) -> None:
        """Test that the two phases cannot answer for the partial search."""
        self.assertIn('assert not cross.is_fallback;', read_wheel_trial())

    def test_wheel_trial_passes(self) -> None:
        """Test that the trial of a wheel passes on the current code."""
        program, *arguments = shlex.split(read_wheel_trial())

        self.assertEqual(program, 'python')
        result = subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
            [sys.executable, *arguments],
            cwd=GITHUB.parent,
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        self.assertEqual(result.returncode, 0, result.stderr)


@unittest.skipUnless(
    WORKFLOWS.is_dir(), 'The workflows are only in the repository',
)
class TestRenderingJob(unittest.TestCase):
    """
    The CI has to draw, without a GPU, on the software driver of Mesa.

    Every other job lacks the opengl extra, and skips what draws: a
    shader refused by the compiler left the CI green (OPS-022).
    """

    def setUp(self) -> None:
        """Read the job that draws."""
        jobs = split_jobs(read_workflow('kwalitee.yml'))
        self.assertIn('Rendering', jobs)
        self.job = jobs['Rendering']

    def test_the_extra_and_the_driver_are_installed(self) -> None:
        """Test that nothing a headless context needs is missing."""
        self.assertIn('pip install -e .[dev,opengl]', self.job)
        self.assertIn('LIBGL_ALWAYS_SOFTWARE: "1"', self.job)
        for package in ('libegl1', 'libgl1', 'libgl1-mesa-dri'):
            with self.subTest(package=package):
                self.assertIn(package, self.job.split())

    def test_a_missing_context_fails_before_the_tests(self) -> None:
        """
        Test that the doctor runs first.

        Without a context the tests are skipped, and pytest is content:
        only the exit code of the doctor tells that nothing was drawn.
        """
        doctor = self.job.index('python -m cubing_algs.display.gl.doctor')

        self.assertLess(doctor, self.job.index('pytest '))

    def test_the_tests_played_exist_and_compile_the_shaders(self) -> None:
        """Test that the files named are there, the shaders' included."""
        names = GL_TESTS.findall(self.job)

        self.assertIn('cubing_algs/tests/test_display_gl_glsl.py', names)
        self.assertIn('cubing_algs/tests/test_display_gl_renderer.py', names)
        for name in names:
            with self.subTest(name=name):
                self.assertTrue((GITHUB.parent / name).is_file())

    def test_the_other_jobs_keep_doing_without_the_extra(self) -> None:
        """Test that the library is still tried without it (OPS-001)."""
        jobs = split_jobs(read_workflow('kwalitee.yml'))

        self.assertIn('pip install -e .[dev]\n', jobs['Kwalitee'])


@unittest.skipUnless(
    WORKFLOWS.is_dir(), 'The workflows are only in the repository',
)
class TestCoverageThreshold(unittest.TestCase):
    """
    The coverage has to stay at 100 %, wherever it can be reached.

    The GL backend is covered only with the opengl extra and a GL
    context, and the one job of the CI having both plays a part of its
    tests: the whole package is held to the threshold on a development
    machine, the rest of it in the CI.
    """

    def test_local_run_needs_full_coverage(self) -> None:
        """Test that a local run fails under 100 %."""
        report = read_pyproject()['tool']['coverage']['report']

        self.assertEqual(report['fail_under'], 100)

    def test_workflows_lift_the_local_threshold(self) -> None:
        """Test that no job is held to a coverage it cannot reach."""
        for name in ('kwalitee.yml', 'release.yml'):
            with self.subTest(workflow=name):
                self.assertEqual(
                    SUITE.findall(read_workflow(name)),
                    ['pytest cubing_algs --cov-fail-under=0'],
                )

    def test_kwalitee_needs_full_coverage_outside_gl(self) -> None:
        """Test that Linux fails under 100 %, the GL backend left out."""
        steps = read_workflow('kwalitee.yml').split('\n    - ')
        checks = [step for step in steps if 'coverage report' in step]

        self.assertEqual(len(checks), 1)
        self.assertIn("if: runner.os == 'Linux'", checks[0])
        self.assertIn(
            'coverage report --fail-under=100 '
            "--omit='cubing_algs/display/gl/*'",
            checks[0],
        )


@unittest.skipUnless(
    WORKFLOWS.is_dir(), 'The workflows are only in the repository',
)
@unittest.skipUnless(
    os.name == 'posix' and GIT and BASH, 'The check runs on bash and git',
)
class TestVersionTag(unittest.TestCase):
    """
    The CI has to refuse a number already given to other code (OPS-003).

    The check of the workflow runs on a throwaway repository, tagged
    `v1.0.21` as the release was: the step is read from kwalitee.yml
    and run as the runner does, by bash with `-eo pipefail`.
    """

    def setUp(self) -> None:
        """Create an empty repository, cut off from the user's config."""
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.repository = Path(directory.name)
        self.environment = {
            'PATH': os.environ.get('PATH', ''),
            'HOME': directory.name,
            'GIT_CONFIG_GLOBAL': os.devnull,
            'GIT_CONFIG_NOSYSTEM': '1',
            **GIT_IDENTITY,
        }
        self.git('init', '--quiet')

    def git(self, *arguments: str) -> None:
        """
        Run git in the throwaway repository.

        Args:
            *arguments: The arguments of git.

        """
        subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
            [str(GIT), *arguments],
            cwd=self.repository,
            env=self.environment,
            capture_output=True,
            timeout=30,
            check=True,
        )

    def commit(self, version: str, body: str = '') -> None:
        """
        Commit a package of that version.

        Args:
            version: The number written in `__version__`.
            body: The code following it, to change the tree.

        """
        package = self.repository / 'cubing_algs'
        package.mkdir(exist_ok=True)
        (package / '__init__.py').write_text(
            f"__version__ = '{version}'\n{body}", encoding='utf-8',
        )
        self.git('add', '.')
        self.git('commit', '--quiet', '--message', f'Version {version}')

    def check(self) -> subprocess.CompletedProcess[str]:
        """
        Run the step of the CI in the throwaway repository.

        Returns:
            The finished process of the step.

        """
        script = read_step_run(read_workflow('kwalitee.yml'), VERSION_STEP)
        self.assertIn('refs/tags/', script)

        return subprocess.run(  # ruff: ignore[subprocess-without-shell-equals-true]
            [str(BASH), '--noprofile', '--norc', '-eo', 'pipefail',
             '-c', script],
            cwd=self.repository,
            env=self.environment,
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )

    def release(self) -> None:
        """Commit and tag the version 1.0.21, as its release did."""
        self.commit('1.0.21')
        self.git('tag', '--annotate', 'v1.0.21', '--message', '1.0.21')

    def test_checkout_fetches_the_tags(self) -> None:
        """Test that the job of the check sees the tags of the history."""
        jobs = split_jobs(read_workflow('kwalitee.yml'))
        job = next(text for text in jobs.values() if VERSION_STEP in text)

        self.assertIn('fetch-depth: 0', job)

    def test_tagged_tree_passes(self) -> None:
        """Test that the code of the tag itself may carry its number."""
        self.release()

        result = self.check()

        self.assertEqual(result.returncode, 0, result.stdout)

    def test_changed_tree_under_tagged_number_fails(self) -> None:
        """Test that other code under the number of a tag is refused."""
        self.release()
        self.commit('1.0.21', 'CHANGED = True\n')

        result = self.check()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn('v1.0.21', result.stdout)

    def test_development_number_passes(self) -> None:
        """Test that the next .dev0 number frees develop from the tag."""
        self.release()
        self.commit('1.0.22.dev0', 'CHANGED = True\n')

        result = self.check()

        self.assertEqual(result.returncode, 0, result.stdout)

    def test_untagged_number_passes(self) -> None:
        """Test that a number no tag holds yet passes, before its release."""
        self.commit('1.0.22')

        result = self.check()

        self.assertEqual(result.returncode, 0, result.stdout)

    def test_unreadable_version_fails(self) -> None:
        """Test that a version the step cannot read is refused."""
        package = self.repository / 'cubing_algs'
        package.mkdir()
        (package / '__init__.py').write_text(
            '__version__ = "1.0.21"\n', encoding='utf-8',
        )

        result = self.check()

        self.assertNotEqual(result.returncode, 0)
        self.assertIn('__version__', result.stdout)
