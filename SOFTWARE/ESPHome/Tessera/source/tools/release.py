"""A release (docs/RELEASING.md): what is on dev goes to main in one go, when the maintainer asks for it.

Work goes to dev and reaches nobody; main is what every Home Assistant installs and every screen builds. A release
names the app version and the firmware numbers once, for everything since the last one, tests that exact commit as an
upgrade from main, and then moves main to it.

    tools/release.py status                what the next release holds: the commits since main, the notes under
                                           "## Unreleased" in the CHANGELOG, the firmware it is, and whether main has a
                                           hotfix dev lacks
    tools/release.py prepare [--version X.Y.Z]
                                           the release's edits in the working tree, for you to commit: the app version
                                           in screen_manager/config.yaml and its name without " (dev)", the CHANGELOG
                                           heading in place of
                                           "## Unreleased", the firmware numbers tools/affected_boards.py works out
                                           (packages/core.yaml and core.FIRMWARE_VERSION, or the board files), and
                                           screen_manager/app/boards.json
    tools/release.py ci                    starts CI by hand on the pushed release commit: tools/check.sh and every
                                           board on both ESPHome versions (about four hours), the heavy checks that run
                                           once a release and never on a push to dev
    tools/release.py candidate             pushes the branch release-candidate: HEAD with the published packages
                                           pointed at that branch, so a test Home Assistant builds the release through
                                           its own Update button before main has it (docs/TESTING.md, "6. The upgrade")
    tools/release.py candidate --delete    removes that branch again
    tools/release.py publish --notes FILE [--yes]
                                           main fast-forwards to HEAD, the tag screens-vX.Y.Z, the GitHub release with
                                           FILE as its notes, and the candidate branch goes (an app and editor
                                           release: after tools/check.sh --app passed, which it runs itself); from dev, dev then names
                                           the app "(dev)" again in a commit of its own, and the plugins repository's
                                           dev goes to its main with its index built and checked against this release
                                           and the editor's modules of its plugins there for this release's preview
                                           (tools/release_plugins.py). Only for a commit that is pushed, green in CI
                                           and the one the candidate was made of (both only when a firmware source
                                           changed), and plugins that fit it; without
                                           --yes it says what it would do and does nothing
    tools/release.py plugins [--yes]       the plugins repository's part alone, again after a step of it failed: what
                                           it brings, what stops it, and with --yes it does it

A release that changes only the app and the editor takes a short route of its own (docs/RELEASING.md, "An app and
editor release"), chosen by what changed and never by a flag: when nothing a screen's firmware is built from differs
from main (affected_boards.firmware_sources), status and prepare say "app and editor only", prepare leaves every
firmware number alone, and publish runs tools/check.sh --app in place of CI on every board and the upgrade test.

Any refusal exits 1 with the reason. Standard library and PyYAML only; publish also needs gh.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import affected_boards  # noqa: E402
import firmware_count  # noqa: E402
import profiles  # noqa: E402
import release_plugins  # noqa: E402

ROOT = profiles.ROOT
CHANGELOG = 'screen_manager/CHANGELOG.md'
CONFIG = 'screen_manager/config.yaml'
CORE_PY = 'screen_manager/app/core.py'
WORK = 'dev'
RELEASES = 'main'
CANDIDATE = 'release-candidate'
REPOSITORY = 'MaxGramser/homeassistant_espscreen'
# The CI jobs a release waits for (.github/workflows/ci.yml).
CI_JOBS = ('checks', 'firmware (add-on)', 'firmware (min_version)')

UNRELEASED = re.compile(r'^## Unreleased[ \t]*$', re.M)
SECTION = re.compile(r'^#{1,2} ', re.M)
FIRST_HEADING = re.compile(r'^## (.+)$', re.M)
APP_VERSION = re.compile(r'^(version:[ \t]*)["\']?(\d+\.\d+\.\d+)["\']?[ \t]*$', re.M)
# The app's name in the App store (docs/RELEASING.md, "Testing dev"): on dev it says so, since the store shows the app
# added from the #dev URL beside the stable one; a release takes the mark off, and main never has it.
APP_NAME = re.compile(r'^(name:[ \t]*)(.+?)[ \t]*$', re.M)
DEV_MARK = ' (dev)'
CORE_NUMBER = re.compile(r'^(  SCREEN_FIRMWARE_VERSION:[ \t]*)"[^"\n]*"[ \t]*$', re.M)
CORE_PY_NUMBER = re.compile(r"^(FIRMWARE_VERSION = )'[^'\n]*'[ \t]*$", re.M)
BOARD_ID = re.compile(r'^  BOARD_ID:.*\n', re.M)
# What a published entry (packages/<board>.yaml, packages/bridge.yaml) fetches from main: its components and fonts.
REF_MAIN = re.compile(r'^(\s+ref:[ \t]*)main[ \t]*$', re.M)
FONTS_MAIN = re.compile(r'(raw\.githubusercontent\.com/' + re.escape(REPOSITORY) + r'/)main/')
# The branch a published entry fetches its components and fonts from (packages/<key>.yaml, GITHUB_REF): main unless the
# screen's own YAML says otherwise, as the dev channel's does.
GITHUB_REF_MAIN = re.compile(r'^(\s+GITHUB_REF:[ \t]*)"main"[ \t]*$', re.M)


class Refusal(Exception):
    pass


# ----- the text of the files a release changes ---------------------------------------------------------------------

def unreleased(text):
    """The notes under "## Unreleased", stripped, or None when the CHANGELOG has no such heading."""
    match = UNRELEASED.search(text)
    if not match:
        return None
    end = SECTION.search(text, match.end())
    return text[match.end():end.start() if end else len(text)].strip()


def heading(app, release):
    """The CHANGELOG heading of a release, in the form tests/test_release_lint.py and What's new read."""
    boards = f' for {", ".join(release["boards"])}' if release['kind'] == 'boards' else ''
    return f'## {app} (firmware {release["firmware"]}{boards})'


def named(text, line):
    """The CHANGELOG with "## Unreleased" turned into the release's heading `line`."""
    notes = unreleased(text)
    if notes is None:
        raise Refusal('The CHANGELOG has no "## Unreleased" section: nothing says what this release brings. Write the '
                      'notes under "## Unreleased" at the top of screen_manager/CHANGELOG.md first.')
    if not notes:
        raise Refusal('"## Unreleased" in the CHANGELOG has no notes yet.')
    if UNRELEASED.search(text, UNRELEASED.search(text).end()):
        raise Refusal('The CHANGELOG has "## Unreleased" twice: merge them into one section first.')
    return UNRELEASED.sub(line, text, count=1)


def version_of(config):
    match = APP_VERSION.search(config)
    if not match:
        raise Refusal(f'{CONFIG} has no version: "X.Y.Z" line')
    return match.group(2)


def next_version(version):
    x, y, z = firmware_count.parse(version)
    return f'{x}.{y}.{z + 1}'


def with_version(config, version):
    return APP_VERSION.sub(lambda m: f'{m.group(1)}"{version}"', config, count=1)


def name_of(config):
    found = APP_NAME.search(config)
    if not found:
        raise Refusal(f'{CONFIG} has no name: line')
    return found.group(2)


def with_name(config, dev):
    """The config with the app's name as the store shows it: with " (dev)" on dev, without it in a release."""
    found = APP_NAME.search(config)
    if not found:
        raise Refusal(f'{CONFIG} has no name: line')
    name = found.group(2).removesuffix(DEV_MARK) + (DEV_MARK if dev else '')
    return config[:found.start()] + found.group(1) + name + config[found.end():]


def one(pattern, text, replacement, where):
    text, count = pattern.subn(replacement, text, count=1)
    if count != 1:
        raise Refusal(f'{where}: the line to change was not found')
    return text


def with_core_number(core_yaml, number):
    return one(CORE_NUMBER, core_yaml, lambda m: f'{m.group(1)}"{number}"', 'packages/core.yaml SCREEN_FIRMWARE_VERSION')


def with_core_py_number(core_py, number):
    return one(CORE_PY_NUMBER, core_py, lambda m: f"{m.group(1)}'{number}'", f'{CORE_PY} FIRMWARE_VERSION')


def with_board_number(board_yaml, number, app):
    """A board file that builds `number` of its own (docs/BOARD_RELEASES.md): its line changed, or added under
    BOARD_ID with the comment such a line carries."""
    if CORE_NUMBER.search(board_yaml):
        return with_core_number(board_yaml, number)
    found = BOARD_ID.search(board_yaml)
    if not found:
        raise Refusal('a board file without BOARD_ID: its own number has no place')
    added = (f"  # This board's own firmware revision (docs/BOARD_RELEASES.md), app {app} in the CHANGELOG.\n"
             '  # The next shared release takes this line out again.\n'
             f'  SCREEN_FIRMWARE_VERSION: "{number}"\n')
    return board_yaml[:found.end()] + added + board_yaml[found.end():]


def without_board_number(board_yaml):
    """A board file without its own SCREEN_FIRMWARE_VERSION and the comment lines right above it: a shared release
    overtakes the board's revision."""
    lines = board_yaml.splitlines(keepends=True)
    for index, line in enumerate(lines):
        if CORE_NUMBER.fullmatch(line.rstrip('\n')):
            start = index
            while start > 0 and lines[start - 1].lstrip().startswith('#') and lines[start - 1].startswith('  '):
                start -= 1
            return ''.join(lines[:start] + lines[index + 1:])
    return board_yaml


def pointed_at(entry, branch):
    """(a published entry that fetches its components and fonts from `branch` instead of main, how many places
    changed)."""
    entry, default = GITHUB_REF_MAIN.subn(lambda m: m.group(1) + f'"{branch}"', entry)
    entry, refs = REF_MAIN.subn(lambda m: m.group(1) + branch, entry)
    entry, fonts = FONTS_MAIN.subn(lambda m: m.group(1) + branch + '/', entry)
    return entry, default + refs + fonts


def section(changelog, version):
    """The heading line and the notes of `version` in the CHANGELOG, or None."""
    match = re.search(rf'^## {re.escape(version)}\b.*$', changelog, re.M)
    if not match:
        return None
    end = SECTION.search(changelog, match.end())
    return match.group(0), changelog[match.end():end.start() if end else len(changelog)].strip()


ISSUE = re.compile(r'github\.com/' + re.escape(REPOSITORY) + r'/(?:issues|pull)/(\d+)|(?<![\w/&])#(\d+)\b')


NOT_OURS = re.compile(r'(?:\bwish|/\S+)\s*$', re.IGNORECASE)


def issues_in(notes):
    """The issue and pull request numbers a CHANGELOG section names, as links or as #123, in order, once each.
    A bare #123 after "wish" (the website's wishlist) or after another repository ("espressif/esp-idf #123") is not
    an issue of ours."""
    found = []
    for match in ISSUE.finditer(notes):
        if match.group(2) and NOT_OURS.search(notes[max(0, match.start() - 40):match.start()]):
            continue
        number = int(match.group(1) or match.group(2))
        if number not in found:
            found.append(number)
    return found


def title(changelog_heading):
    """The GitHub release's title from its CHANGELOG heading: "Tessera 0.4.84 · firmware 0.52.0"."""
    match = re.fullmatch(r'## (\d+\.\d+\.\d+) \(firmware (\d+\.\d+\.\d+)((?: for [a-z0-9, ]+)?)\)', changelog_heading)
    if not match:
        raise Refusal(f'The CHANGELOG heading "{changelog_heading}" names no firmware')
    return f'Tessera {match.group(1)} · firmware {match.group(2)}{match.group(3)}'


# ----- git and GitHub ----------------------------------------------------------------------------------------------

def git(*args, env=None, input=None, check=True, cwd=None):
    done = subprocess.run(['git', *args], cwd=cwd or ROOT, capture_output=True, text=True, env=env, input=input)
    if check and done.returncode:
        raise Refusal(f'git {" ".join(args)}: {done.stderr.strip() or done.stdout.strip()}')
    return done.stdout.strip()


def has(ref):
    return bool(git('rev-parse', '--verify', '--quiet', f'{ref}^{{commit}}', check=False))


def ancestor(older, newer):
    return subprocess.run(['git', 'merge-base', '--is-ancestor', older, newer], cwd=ROOT).returncode == 0


def fetch():
    git('fetch', '--quiet', '--tags', 'origin')


def branch():
    """The branch a release is made on. A branch that follows origin/dev counts as dev: Git lets one checkout hold a
    branch, so a second working tree of the repository (a worktree) can never be on `dev` itself while the first one
    is, and everything this tool pushes names its target (`HEAD:refs/heads/dev`), never the local branch."""
    here = git('rev-parse', '--abbrev-ref', 'HEAD')
    if here != WORK and git('rev-parse', '--abbrev-ref', '--symbolic-full-name', '@{u}', check=False) == f'origin/{WORK}':
        return WORK
    return here


def clean():
    """Whether nothing tracked is changed (new untracked files don't go into a release either way)."""
    return not git('status', '--porcelain', '--untracked-files=no')


def read(path):
    return (ROOT / path).read_text(encoding='utf-8')


def write(path, text):
    (ROOT / path).write_text(text, encoding='utf-8')


def gh(*args):
    done = subprocess.run(['gh', *args], cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        raise Refusal(f'gh {" ".join(args[:2])}: {done.stderr.strip() or done.stdout.strip()}')
    return done.stdout.strip()


def ci_state(sha):
    """{job: conclusion or status} of the CI jobs a release waits for, on commit `sha`."""
    rows = gh('api', f'repos/{REPOSITORY}/commits/{sha}/check-runs?per_page=100', '--jq',
              '.check_runs[] | [.name, (.conclusion // .status)] | @tsv')
    found = {}
    for row in rows.splitlines():
        name, _, state = row.partition('\t')
        # A job run again: one success of it is enough.
        if found.get(name) != 'success':
            found[name] = state
    return {job: found.get(job, 'missing') for job in CI_JOBS}


def the_release():
    """What the working tree is as a release, counted from where it left origin/main."""
    base = affected_boards.default_base()
    reach = affected_boards.sort(affected_boards.changed_paths(base), base)
    new = affected_boards.new_boards(base)
    return base, reach, new, affected_boards.release_of(reach, new, affected_boards.read_at(base))


def app_only(reach):
    """Whether the release is one of the app and the editor alone: no changed path is one a screen's firmware or the
    editor's preview of it is built from. What changed decides the route, so nobody has to remember a flag."""
    return not affected_boards.firmware_sources(reach)


def app_checks():
    """tools/check.sh --app on this tree, its output on the terminal as it runs: True when every check passed. It
    asks once more whether a firmware source changed, and stops there when one did."""
    return subprocess.run(['bash', 'tools/check.sh', '--app'], cwd=ROOT, env={**os.environ, 'PYTHON': sys.executable}).returncode == 0


def lint_problem():
    """What tests/test_release_lint.py says against this tree, or None."""
    lint = subprocess.run([sys.executable, '-m', 'unittest', '-q', 'tests.test_release_lint'], cwd=ROOT,
                          capture_output=True, text=True)
    return 'tests/test_release_lint.py fails:\n' + lint.stderr.strip()[-1500:] if lint.returncode else None


def plugins_clone():
    """A clone of the plugins repository of its own (release_plugins.Clone), beside this one's origin."""
    return release_plugins.Clone(release_plugins.remote_of(git('remote', 'get-url', 'origin')))


def plugins_report():
    """What the plugins repository's dev brings with this release, as lines; a line that says why when it cannot tell."""
    api, fits = release_plugins.core_api(ROOT)
    try:
        with plugins_clone() as plugins:
            return release_plugins.report(plugins, api, fits, release_plugins.preview_number(ROOT))
    except release_plugins.Problem as problem:
        return [f'tessera-plugins: could not look ({problem})']


# ----- the commands ------------------------------------------------------------------------------------------------

def status(_args):
    fetch()
    here = branch()
    print(f'On {here} at {git("rev-parse", "--short", "HEAD")}.')
    ahead = git('log', '--oneline', f'origin/{RELEASES}..HEAD')
    missing = git('log', '--oneline', f'HEAD..origin/{RELEASES}')
    print(f'\nSince the last release ({git("describe", "--tags", "--abbrev=0", f"origin/{RELEASES}", check=False) or RELEASES}): '
          f'{len(ahead.splitlines())} commit(s).')
    for line in ahead.splitlines()[:40]:
        print(f'  {line}')
    if missing:
        print(f'\nmain has {len(missing.splitlines())} commit(s) this branch lacks (a hotfix or a docs push): merge '
              f'origin/main into {WORK} before the release.')
    notes = unreleased(read(CHANGELOG))
    print('\nCHANGELOG, "## Unreleased":', 'missing' if notes is None else ('empty' if not notes else ''))
    for line in (notes or '').splitlines()[:30]:
        print(f'  {line}')
    base, reach, new, _release = the_release()
    print(f'\nApp and editor only, against {base[:12]}:\n' if app_only(reach) else f'\nThe firmware, against {base[:12]}:\n')
    print(affected_boards.plan(reach, new, affected_boards.read_at(base)))
    print('\nThe plugins, which go to their main with the release (publish):')
    for line in plugins_report():
        print(f'  {line}')
    return 0


def prepare(args):
    fetch()
    here = branch()
    if here != WORK and not here.startswith('hotfix') and not args.any_branch:
        raise Refusal(f'A release is prepared on {WORK} (or a hotfix branch made from main), not on {here}.')
    if not clean():
        raise Refusal('The working tree has changes: commit or stash them first, the release commit holds only the release.')
    if has(f'origin/{here}') and git('rev-parse', 'HEAD') != git('rev-parse', f'origin/{here}'):
        raise Refusal(f'HEAD is not origin/{here}: pull or push first, so the release is what everyone sees on {here}.')
    if not ancestor(f'origin/{RELEASES}', 'HEAD'):
        raise Refusal(f'origin/{RELEASES} has commits this branch lacks (a hotfix or a docs push): '
                      f'git merge origin/{RELEASES} first, so main can move here without losing them.')
    changelog, config = read(CHANGELOG), read(CONFIG)
    current = version_of(config)
    version = args.version or next_version(current)
    if not firmware_count.parse(version) or firmware_count.parse(version) <= firmware_count.parse(current):
        raise Refusal(f'The app version has to go up from {current}, not to {version}.')
    _base, reach, new, release = the_release()
    if not release['firmware']:
        raise Refusal('packages/core.yaml names no SCREEN_FIRMWARE_VERSION')
    line = heading(version, release)
    write(CHANGELOG, named(changelog, line))
    write(CONFIG, with_name(with_version(config, version), dev=False))
    touched = [CHANGELOG, CONFIG]
    if release['kind'] == 'shared':
        write('packages/core.yaml', with_core_number(read('packages/core.yaml'), release['firmware']))
        write(CORE_PY, with_core_py_number(read(CORE_PY), release['firmware']))
        touched += ['packages/core.yaml', CORE_PY]
        for key, path in profiles.BOARDS.items():
            text = path.read_text(encoding='utf-8')
            if CORE_NUMBER.search(text):
                path.write_text(without_board_number(text), encoding='utf-8')
                touched.append(str(path.relative_to(ROOT)))
    elif release['kind'] == 'boards':
        for key in release['boards']:
            path = profiles.BOARDS[key]
            path.write_text(with_board_number(path.read_text(encoding='utf-8'), release['firmware'], version), encoding='utf-8')
            touched.append(str(path.relative_to(ROOT)))
    if release['kind'] != 'app':
        subprocess.run([sys.executable, 'tools/generate_board_shapes.py'], cwd=ROOT, check=True, capture_output=True)
        touched.append('screen_manager/app/boards.json')
    print(f'Release {line[3:]}')
    print('Changed: ' + ', '.join(dict.fromkeys(touched)))
    firmware = release['kind'] != 'app'
    if app_only(reach):
        # Nothing a screen builds changed: the short route, with the checks that can say something about it.
        print('\nApp and editor only: no firmware number moved, and no screen is offered an update.')
        print('\nNext (docs/RELEASING.md, "An app and editor release"):')
        for number, step in enumerate([
                'Read the CHANGELOG section once more: it is what Home Assistant shows under the update.',
                'tools/check.sh --app: the Python tests, the generated files, the texts, the editor and its bundle. No '
                'firmware builds, no preview rebuild, no renders.',
                f'Commit as "Release {version} (firmware {release["firmware"]}): <what it brings>" and push to {here}.',
                'Write the GitHub release notes in English in a file, then tools/release.py publish --notes <file> --yes. '
                'It runs tools/check.sh --app on the pushed commit itself, in place of CI on every board and the upgrade '
                'test, and takes the plugins repository along as in every release.'], 1):
            print(f'{number}. {step}')
        if here == WORK:
            print('\nThe plugins:')
            for line in plugins_report():
                print(f'  {line}')
        return 0
    steps = [
        'Read the CHANGELOG section once more: it is what Home Assistant shows under the update.',
        *(['The firmware number changed, so the editor\'s preview is stale: sh web/wasm/build.sh, then cd web && '
           'npm run build (docs/RELEASING.md, "Firmware preview").'] if firmware else []),
        'tools/check.sh (the firmware of every board is built by CI on the release commit, step 5).',
        f'Commit as "Release {version} (firmware {release["firmware"]}): <what it brings>" and push to {here}.',
        'tools/release.py ci: every board on both ESPHome versions with the flash budget, in CI, about four hours; '
        'start it first, the upgrade test can run meanwhile.',
        'tools/release.py candidate, then the upgrade test (docs/TESTING.md, "6. The upgrade").',
        'Write the GitHub release notes in English in a file, then tools/release.py publish --notes <file> --yes. '
        'It also takes the plugins repository\'s dev to its main, checks its index against this release and sees '
        'that the editor has the plugins\' modules for it (below).',
    ]
    print('\nNext:')
    for number, step in enumerate(steps, 1):
        print(f'{number}. {step}')
    print('\nThe firmware plan (CI builds it in step 5; locally only a board you want to look at):\n')
    print(affected_boards.plan(reach, new, affected_boards.read_at(_base)))
    if here == WORK:
        print('\nThe plugins:')
        for line in plugins_report():
            print(f'  {line}')
    return 0


def ci(_args):
    fetch()
    here, head = branch(), git('rev-parse', 'HEAD')
    if not has(f'origin/{here}') or git('rev-parse', f'origin/{here}') != head:
        raise Refusal(f'HEAD is not origin/{here}: push the release commit first; CI builds what the branch has.')
    state = ci_state(head)
    if all(value == 'success' for value in state.values()):
        print(f'CI is green on {head[:12]} already.')
        return 0
    gh('workflow', 'run', 'ci.yml', '--repo', REPOSITORY, '--ref', here)
    print(f'CI started on {here} at {head[:12]}: tools/check.sh and every board on both ESPHome versions.')
    print(f'Follow it with: gh run list --repo {REPOSITORY} --workflow ci.yml --branch {here} --limit 1, then gh run watch <id>')
    return 0


def candidate_commit(head, cwd=None):
    """(a commit on top of `head` whose published entries fetch from the candidate branch, how many entries changed),
    made without touching the working tree or the index."""
    entries = [path for path in git('ls-tree', '--name-only', head, 'packages/', cwd=cwd).splitlines()
               if path.endswith('.yaml')]
    with tempfile.TemporaryDirectory() as folder:
        env = {**os.environ, 'GIT_INDEX_FILE': str(Path(folder) / 'index')}
        git('read-tree', head, env=env, cwd=cwd)
        pointed = 0
        for path in entries:
            text, changed = pointed_at(git('show', f'{head}:{path}', cwd=cwd), CANDIDATE)
            if REF_MAIN.search(text) or FONTS_MAIN.search(text) or GITHUB_REF_MAIN.search(text):
                raise Refusal(f'{path} still fetches from main after the change')
            if changed:
                blob = git('hash-object', '-w', '--stdin', input=text + '\n', cwd=cwd)
                git('update-index', '--cacheinfo', f'100644,{blob},{path}', env=env, cwd=cwd)
                pointed += 1
        if not pointed:
            raise Refusal('No published entry under packages/ fetches from main: nothing to point at the candidate')
        tree = git('write-tree', env=env, cwd=cwd)
    message = (f'Release candidate of {head[:12]}: the packages fetch from {CANDIDATE}\n\n'
               f'tools/release.py candidate. The same tree as {head[:12]} but for the refs of the published entries, so a\n'
               f'test Home Assistant builds this commit through its own Update button. Never merged anywhere.\n')
    return git('commit-tree', tree, '-p', head, input=message, cwd=cwd), pointed


def candidate(args):
    fetch()
    if args.delete:
        if git('ls-remote', '--heads', 'origin', CANDIDATE):
            git('push', '--quiet', 'origin', '--delete', CANDIDATE)
            print(f'Removed {CANDIDATE}.')
        else:
            print(f'There is no {CANDIDATE}.')
        return 0
    head = git('rev-parse', 'HEAD')
    if not clean():
        print('Note: the working tree has changes; the candidate is HEAD as committed, without them.')
    commit, pointed = candidate_commit(head)
    git('push', '--quiet', '--force', 'origin', f'{commit}:refs/heads/{CANDIDATE}')
    print(f'{CANDIDATE} is {head[:12]} with {pointed} published entries pointed at it ({commit[:12]}).')
    print(f'Point a test screen at it: `ref: {CANDIDATE}` under packages: display: in its YAML, then Update or Install.')
    return 0


def tag_of(version):
    """The tag a release of this app version gets, the ref a stable app builds its screens from (core.release_ref)."""
    return f'screens-v{version}'


def publish(args):
    fetch()
    head = git('rev-parse', 'HEAD')
    here = branch()
    problems = []
    if not clean():
        problems.append('the working tree has changes')
    if here == WORK:
        if git('rev-parse', f'origin/{WORK}') != head:
            problems.append(f'HEAD is not origin/{WORK}: push it, then let CI run')
    elif not git('branch', '-r', '--contains', head):
        problems.append('HEAD is on no branch of origin: push it, then let CI run')
    if not ancestor(f'origin/{RELEASES}', head):
        problems.append(f'origin/{RELEASES} has commits HEAD lacks: merge them first, main only moves forward')
    changelog = read(CHANGELOG)
    version = version_of(read(CONFIG))
    if name_of(read(CONFIG)).endswith(DEV_MARK):
        problems.append(f'{CONFIG} names the app "{name_of(read(CONFIG))}": tools/release.py prepare takes the dev mark off')
    if unreleased(changelog) is not None:
        problems.append('the CHANGELOG still has "## Unreleased": tools/release.py prepare names it')
    first = FIRST_HEADING.search(changelog)
    found = section(changelog, version)
    if not first or not found or first.group(0) != found[0]:
        problems.append(f'the newest CHANGELOG heading is not {version}, the version in {CONFIG}')
    tag = tag_of(version)
    if has(f'refs/tags/{tag}') or git('ls-remote', '--tags', 'origin', f'refs/tags/{tag}'):
        problems.append(f'the tag {tag} exists already')
    lint = lint_problem()
    if lint:
        problems.append(lint)
    # What changed since main picks the route (docs/RELEASING.md, "An app and editor release"): with no firmware source
    # among it, CI on every board and the upgrade test prove nothing, and tools/check.sh --app runs below instead.
    sources = affected_boards.firmware_sources(the_release()[1])
    short = not sources
    proven = len(problems)
    if not short and not args.without_ci:
        state = ci_state(head)
        if any(value != 'success' for value in state.values()):
            problems.append('CI is not green on HEAD (tools/release.py ci starts it): '
                            + ', '.join(f'{job} {value}' for job, value in state.items()))
    if not short and not args.without_upgrade_test:
        tested = git('ls-remote', '--heads', 'origin', CANDIDATE).split('\t')[0]
        if not tested:
            problems.append(f'there is no {CANDIDATE}: make it from this commit and run the upgrade test '
                            '(docs/TESTING.md, "6. The upgrade"), or say why not with --without-upgrade-test')
        else:
            git('fetch', '--quiet', 'origin', CANDIDATE)
            if git('rev-parse', f'{tested}^') != head:
                problems.append(f'{CANDIDATE} was made of another commit than HEAD: the upgrade test ran on something '
                                'else; make it again and test this one')
    if len(problems) > proven:
        problems.insert(proven, f'this is no app and editor release, a firmware source changed since main '
                                f'({affected_boards.named(sources)}): it takes CI on every board and the upgrade test')
    notes = Path(args.notes)
    if not notes.is_file() or not notes.read_text(encoding='utf-8').strip():
        problems.append(f'no release notes in {notes}')
    # The plugins go along from dev (a hotfix brings no newer plugin API): checked before anything moves.
    with_plugins = here == WORK and not args.without_plugins
    if with_plugins:
        api, fits = release_plugins.core_api(ROOT)
        try:
            with plugins_clone() as plugins:
                problems += [f'plugins: {problem}' for problem in release_plugins.preflight(plugins, api, fits)]
        except release_plugins.Problem as problem:
            problems.append(f'plugins: {problem} (or say why not with --without-plugins)')
    if problems:
        raise Refusal('Not published:\n- ' + '\n- '.join(problems))
    name = title(found[0])
    plan = [f'tag {tag} on {head[:12]} and push it with main (a fast-forward from {git("rev-parse", "--short", f"origin/{RELEASES}")}) in one atomic push',
            f'GitHub release "{name}" with the notes in {notes}',
            f'remove {CANDIDATE}']
    if here == WORK:
        plan.append(f'name the app "{name_of(with_name(read(CONFIG), dev=True))}" on {WORK} again, in a commit pushed to {WORK}')
    if with_plugins:
        plan.append('merge the plugins repository\'s dev into its main, build its index against this release and check '
                    'it (every plugin fits, every one dev offered is there, its check green), move its dev up to main, '
                    'and see that the editor has every plugin\'s module for this release\'s preview (built when missing)')
    if short:
        plan.insert(0, 'run tools/check.sh --app first (app and editor only: nothing a screen\'s firmware is built from '
                       'changed since main, so no CI on every board and no upgrade test), and stop when a check fails')
    if not args.yes:
        print('Would:\n- ' + '\n- '.join(plan) + '\nNothing done: run again with --yes.')
        return 0
    if short and not app_checks():
        raise Refusal('Not published: tools/check.sh --app failed (above). Nothing moved.')
    # main and the tag together or neither (app 0.4.85): a stable app builds its screens from the tag of its own version
    # (core.ref), so main with a newer app but without its tag would leave every build of that app without firmware.
    git('tag', tag, head)
    try:
        git('push', '--quiet', '--atomic', 'origin', f'{head}:refs/heads/{RELEASES}', f'refs/tags/{tag}')
    except BaseException:
        git('tag', '-d', tag)  # so the next try is not refused for a tag that only exists here
        raise
    gh('release', 'create', tag, '--repo', REPOSITORY, '--title', name, '--notes-file', str(notes), '--verify-tag')
    if git('ls-remote', '--heads', 'origin', CANDIDATE):
        git('push', '--quiet', 'origin', '--delete', CANDIDATE)
    print(f'Published {name}: main is {head[:12]}, tag {tag}.')
    if here == WORK:
        # The store shows the dev app beside the stable one: dev says it is dev again, now that main has the release.
        write(CONFIG, with_name(read(CONFIG), dev=True))
        git('commit', '--quiet', '-m', f'Dev app: the App store names it "{name_of(read(CONFIG))}" again after the release of {version}', CONFIG)
        git('push', '--quiet', 'origin', f'HEAD:refs/heads/{WORK}')
        print(f'{WORK} names the app "{name_of(read(CONFIG))}" again.')
    plugins_done = True
    if with_plugins:
        plugins_done = plugins_step(version)
    named = issues_in(found[1])
    if named:
        print('Reply on each with the version that has it and how to get it, then close it: '
              + ', '.join(f'https://github.com/{REPOSITORY}/issues/{number}' for number in named))
    if here != WORK:
        print(f'This came from {here}: merge origin/main into {WORK} now, so the next release has it too.')
    print('Point the test screens back at main (ref: main), and keep an eye on new issues today.')
    return 0 if plugins_done else 1


def plugins_step(version):
    """The plugins repository's part after Tessera's main moved: True when it is done and checked."""
    api, fits = release_plugins.core_api(ROOT)
    try:
        with plugins_clone() as plugins:
            release_plugins.release(plugins, api, fits, version, release_plugins.preview_number(ROOT))
        return True
    except release_plugins.Problem as problem:
        print(f'\nThe release is out, but the plugins are not done: {problem}\n'
              'Fix it, then finish with tools/release.py plugins --yes.', file=sys.stderr)
        return False


def plugins(args):
    """The plugins repository's part alone (after a step of it failed, or to see what it would do)."""
    fetch()
    api, fits = release_plugins.core_api(ROOT)
    version = version_of(read(CONFIG))
    with plugins_clone() as clone:
        for line in release_plugins.report(clone, api, fits, release_plugins.preview_number(ROOT)):
            print(line)
        problems = release_plugins.preflight(clone, api, fits)
    if problems:
        raise Refusal('The plugins cannot go along:\n- ' + '\n- '.join(problems))
    if not args.yes:
        print(f'Would merge the plugins\' dev into their main for Tessera {version} (plugin API '
              f'{release_plugins.api_text(api)}), build and check the index, move their dev up, and see that the '
              'editor has every plugin\'s module. Run again with --yes.')
        return 0
    return 0 if plugins_step(version) else 1


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('status', help='what the next release holds')
    commands.add_parser('ci', help='CI on the pushed release commit, every board')
    ready = commands.add_parser('prepare', help="the release's edits in the working tree")
    ready.add_argument('--version', help='the app version (default: the last one, its last number up)')
    ready.add_argument('--any-branch', action='store_true', help='prepare on another branch than dev or hotfix*')
    test = commands.add_parser('candidate', help=f'push {CANDIDATE} for the upgrade test')
    test.add_argument('--delete', action='store_true', help=f'remove {CANDIDATE}')
    out = commands.add_parser('publish', help='main, the tag and the GitHub release')
    out.add_argument('--notes', required=True, help='a file with the GitHub release notes, in English')
    out.add_argument('--yes', action='store_true', help='do it (without: say what it would do)')
    out.add_argument('--without-ci', action='store_true', help='publish while CI is not green on HEAD (a firmware release; an app and editor release asks no CI)')
    out.add_argument('--without-upgrade-test', action='store_true', help=f'publish without a {CANDIDATE} of HEAD')
    out.add_argument('--without-plugins', action='store_true', help='publish without taking the plugins repository along')
    plug = commands.add_parser('plugins', help="the plugins repository's part of the release alone")
    plug.add_argument('--yes', action='store_true', help='do it (without: say what it would do)')
    args = parser.parse_args(argv)
    try:
        return {'status': status, 'prepare': prepare, 'ci': ci, 'candidate': candidate, 'publish': publish,
                'plugins': plugins}[args.command](args)
    except Refusal as refusal:
        print(f'release: {refusal}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
