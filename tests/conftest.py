"""The tests always run as a clean installation (GOBLINADDON_TEST) in a temporary folder: own state,
own work folder, empty logins and a made-up WoW folder. Your real addons are never touched.
Run: python3 -m pytest tests/"""
import atexit
import os
import shutil
import subprocess
import sys
import tempfile

# must be set before gcpanel is imported (setup.py reads the environment at import)
TEST_ROOT = tempfile.mkdtemp(prefix="goblinaddon-pytest-")
atexit.register(shutil.rmtree, TEST_ROOT, ignore_errors=True)
open(os.path.join(TEST_ROOT, ".goblinaddon-test"), "w").close()
os.environ["GOBLINADDON_TEST"] = TEST_ROOT
for k in ("LC_ALL", "LC_MESSAGES"):
    os.environ.pop(k, None)
os.environ["LANG"] = "C"   # English texts in the plans
# git without the user's own settings (name, hooks, signing)
os.environ["GIT_CONFIG_GLOBAL"] = os.path.join(TEST_ROOT, "gitconfig")
os.environ["GIT_CONFIG_NOSYSTEM"] = "1"
with open(os.environ["GIT_CONFIG_GLOBAL"], "w") as f:
    f.write("[user]\n\tname = Test\n\temail = test@localhost\n[init]\n\tdefaultBranch = main\n")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest  # noqa: E402

BUILD_INFO = ("Branch!STRING:0|Active!DEC:1|Build Key!HEX:16|Version!STRING:0|Product!STRING:0\n"
              "eu|1|abc|11.2.7.64978|wow\n"
              "eu|1|def|1.15.8.64000|wow_classic_era\n")


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


@pytest.fixture(scope="session")
def wow_root():
    root = os.path.join(TEST_ROOT, "World of Warcraft")
    os.makedirs(os.path.join(root, "_retail_", "Interface", "AddOns"), exist_ok=True)
    with open(os.path.join(root, ".build.info"), "w") as f:
        f.write(BUILD_INFO)
    return root


@pytest.fixture(scope="session")
def workspace(wow_root):
    """Guide finished without GitHub: work folder + empty registry, as for a new user."""
    from gcpanel import registry, setup
    setup.finish(wow_root, setup.default_workspace(), github=False)
    registry.configure()
    return setup.workspace()


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)
