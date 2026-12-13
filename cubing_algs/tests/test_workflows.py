"""Tests for the GitHub workflows guarding the repository."""
import re
import unittest
from pathlib import Path

GITHUB = Path(__file__).parents[2] / '.github'

WORKFLOWS = GITHUB / 'workflows'

CALL = 'uses: ./.github/workflows/checks.yml'

USES = re.compile(r'^\s*(?:- )?uses: (\S+)(.*)$', re.MULTILINE)

PINNED = re.compile(r'^[\w.-]+/[\w./-]+@[0-9a-f]{40}$')

JOB = re.compile(r'^  ([\w-]+):$', re.MULTILINE)


def read_workflow(name: str) -> str:
    """
    Read a workflow of the repository.

    Args:
        name: The file name of the workflow.

    Returns:
        The content of the workflow.

    """
    return (WORKFLOWS / name).read_text(encoding='utf-8')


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
        """Test that the checks run both tools, with the GL extra typed."""
        checks = read_workflow('checks.yml')

        self.assertIn('workflow_call:', checks)
        self.assertIn('pip install -e .[dev,opengl]', checks)
        self.assertIn('mypy cubing_algs --strict', checks)
        self.assertIn('ruff check $(git ls-files', checks)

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
