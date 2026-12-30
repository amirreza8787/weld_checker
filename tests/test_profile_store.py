import pytest

from core.profile_store import ProfileStore
from core.reference_profile import Profile, ProfileError, save_profile


@pytest.fixture
def store(tmp_path):
    image = tmp_path / "a.png"
    image.write_bytes(b"x")
    profile = Profile(10, 10)
    profile.add("RCS", 1, 1)
    for name in ("door", "hood"):
        save_profile(profile, tmp_path / "profiles" / name, image)
    return ProfileStore(tmp_path / "profiles")


def test_last_used_comes_first(store):
    assert store.last_used() is None
    store.mark_used("hood")
    assert [i.name for i in store.list()] == ["hood", "door"]
    assert store.last_used().name == "hood"


def test_rename_duplicate_delete(store):
    store.mark_used("door")
    store.rename("door", "left door")
    assert store.last_used().name == "left door"
    store.duplicate("hood", "hood 2")
    trashed = store.delete("hood")
    assert trashed.is_dir()
    assert sorted(i.name for i in store.list()) == ["hood 2", "left door"]


@pytest.mark.parametrize("new", ["hood", "_trash", "a/b"])
def test_rename_never_overwrites(store, new):
    with pytest.raises(ProfileError):
        store.rename("door", new)
