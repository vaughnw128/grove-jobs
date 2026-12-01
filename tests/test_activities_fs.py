import os

import pytest

from grove_jobs.media.activities import MediaActivities
from grove_jobs.settings import Settings


@pytest.fixture
def layout(tmp_path):
    downloads = tmp_path / "downloads"
    library = tmp_path / "movies"
    (downloads / "radarr" / "Imported.2020").mkdir(parents=True)
    (downloads / "radarr" / "NotImported.2021").mkdir(parents=True)
    library.mkdir()
    imported = downloads / "radarr" / "Imported.2020" / "imported.mkv"
    imported.write_bytes(b"x" * 100)
    os.link(imported, library / "imported.mkv")
    (downloads / "radarr" / "Imported.2020" / "imported.nfo").write_text("nfo")
    (downloads / "radarr" / "NotImported.2021" / "orphan.mkv").write_bytes(b"y" * 50)
    (downloads / "Loose.File.mkv").write_bytes(b"z" * 10)
    (downloads / ".htaccess").write_text("x")
    settings = Settings(downloads_root=str(downloads), category_dirs=["radarr", "sonarr"])
    return MediaActivities(settings), downloads


def test_scan_groups_by_category_and_counts_hardlinks(layout):
    acts, downloads = layout
    entries = {os.path.basename(e.path): e for e in acts.scan_downloads()}
    assert set(entries) == {"Imported.2020", "NotImported.2021", "Loose.File.mkv"}
    assert (entries["Imported.2020"].video_files, entries["Imported.2020"].hardlinked_video_files) == (1, 1)
    assert entries["Imported.2020"].size == 103
    orphan = entries["NotImported.2021"]
    assert (orphan.video_files, orphan.hardlinked_video_files) == (1, 0)


def test_delete_removes_download_but_library_copy_survives(layout, tmp_path):
    acts, downloads = layout
    freed = acts.delete_download(str(downloads / "radarr" / "Imported.2020"))
    assert freed == 103
    assert not (downloads / "radarr" / "Imported.2020").exists()
    assert (tmp_path / "movies" / "imported.mkv").read_bytes() == b"x" * 100


@pytest.mark.parametrize("target", ["", "radarr", "../movies", "../movies/imported.mkv"])
def test_delete_refuses_root_categories_and_outside_paths(layout, target):
    acts, downloads = layout
    with pytest.raises(ValueError):
        acts.delete_download(str(downloads / target) if target else str(downloads))


def test_delete_single_file(layout):
    acts, downloads = layout
    assert acts.delete_download(str(downloads / "Loose.File.mkv")) == 10
