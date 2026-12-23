import hashlib
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from soloq.services import updater
from soloq.services.errors import OnlineError
from soloq.services.updater import Updater, unpack

NEW = "2099.01.02"


def wheel(files):
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return data.getvalue()


ENGINE = wheel(
    {
        "yt_dlp/__init__.py": "from .version import __version__",
        "yt_dlp/version.py": f"__version__ = '{NEW}'",
        "yt_dlp-2099.data/data/share/man/yt-dlp.1": "manual",
    }
)
EJS = wheel({"yt_dlp_ejs/__init__.py": "version = '9.9.9'"})


class Answer:
    def __init__(self, content):
        self.content = content

    def json(self):
        return json.loads(self.content)


def release(name, version, data, requires=()):
    file = {
        "url": f"https://files.pythonhosted.org/{name}.whl", "filename": f"{name}-{version}-py3-none-any.whl",
        "packagetype": "bdist_wheel", "size": len(data), "digests": {"sha256": hashlib.sha256(data).hexdigest()},
    }  # fmt: skip
    return Answer(json.dumps({"info": {"version": version, "requires_dist": list(requires)}, "urls": [file]}))


@pytest.fixture
def server(monkeypatch):
    pin = "yt-dlp-ejs==9.9.9; extra == 'default'"
    pages = {
        "https://pypi.org/pypi/yt-dlp/json": release("yt_dlp", NEW, ENGINE, ["mutagen; extra == 'default'", pin]),
        "https://pypi.org/pypi/yt-dlp-ejs/9.9.9/json": release("yt_dlp_ejs", "9.9.9", EJS),
        "https://files.pythonhosted.org/yt_dlp.whl": Answer(ENGINE),
        "https://files.pythonhosted.org/yt_dlp_ejs.whl": Answer(EJS),
    }
    asked = []

    def get(self, url):
        asked.append(url)
        return pages[url]

    monkeypatch.setattr(Updater, "_get", get)
    return pages, asked


def test_status_is_offline(tmp_path, server):
    status = Updater(tmp_path / "engine").status()
    assert status["latest"] is None and status["restartNeeded"] is False and status["current"]
    assert server[1] == []


def test_check_and_update(tmp_path, server):
    engine = tmp_path / "engine"
    subject = Updater(engine)
    assert subject.check()["latest"] == NEW and not engine.exists()
    status = subject.update()
    assert status["latest"] == NEW and status["restartNeeded"] is True
    assert (engine / "current").read_text() == NEW
    assert sorted(p.name for p in engine.iterdir()) == [NEW, "current"]
    assert sorted(p.name for p in (engine / NEW).iterdir()) == ["yt_dlp", "yt_dlp_ejs"]
    asked = len(server[1])
    subject.update()
    assert len(server[1]) == asked + 1, "already installed"

    # A new process uses it, without having imported the bundled version first.
    code = (
        "import sys; from pathlib import Path; from soloq.services import updater;"
        "updater.activate(Path(sys.argv[1])); import yt_dlp, yt_dlp_ejs; print(yt_dlp.__version__, yt_dlp_ejs.version)"
    )
    root = Path(__file__).resolve().parent.parent
    result = subprocess.run([sys.executable, "-c", code, str(engine)], cwd=root, capture_output=True, text=True, timeout=30)
    assert result.stdout.split() == [NEW, "9.9.9"], result.stderr


def test_damaged_download_is_refused(tmp_path, server):
    server[0]["https://files.pythonhosted.org/yt_dlp_ejs.whl"] = Answer(EJS + b"x")
    with pytest.raises(OnlineError):
        Updater(tmp_path / "engine").update()
    assert not (tmp_path / "engine" / "current").exists()


def test_wheel_from_elsewhere_is_refused(tmp_path, server):
    page = json.loads(server[0]["https://pypi.org/pypi/yt-dlp/json"].content)
    page["urls"][0]["url"] = "https://example.org/yt_dlp.whl"
    server[0]["https://pypi.org/pypi/yt-dlp/json"] = Answer(json.dumps(page))
    with pytest.raises(OnlineError):
        Updater(tmp_path / "engine").update()
    assert "https://example.org/yt_dlp.whl" not in server[1]


@pytest.mark.parametrize("name", ["../evil.py", "yt_dlp/../../evil.py", "/evil.py", "C:/evil.py", "yt_dlp\\..\\..\\evil.py", "yt_dlp/a:b"])
def test_unpack_stays_inside(tmp_path, name):
    target = tmp_path / "inner" / "engine"
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        entry = zipfile.ZipInfo("placeholder")
        entry.filename = name  # ZipInfo would tidy the name up
        archive.writestr(entry, "evil")
    with pytest.raises(OnlineError):
        unpack(data.getvalue(), target)
    assert not [p for p in tmp_path.rglob("*") if p.is_file()]


def test_older_or_broken_engines_are_ignored(tmp_path, monkeypatch):
    engine = tmp_path / "engine"
    (engine / "2001.01.01" / "yt_dlp").mkdir(parents=True)
    (engine / "2001.01.01" / "yt_dlp" / "version.py").write_text("__version__ = '2001.01.01'")
    for name in [m for m in sys.modules if m == "yt_dlp" or m.startswith("yt_dlp.")]:
        monkeypatch.delitem(sys.modules, name)
    before = list(sys.path)
    for current in ("2001.01.01", "2099.09.09", "../elsewhere", ""):
        (engine / "current").write_text(current)
        updater.activate(engine)
    assert sys.path == before
