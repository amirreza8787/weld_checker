import pytest

from core.reference_profile import (
    Point, Profile, ProfileError, load_profile, profile_folder, save_profile,
)


def test_ids_and_bounds():
    profile = Profile(100, 50)
    assert profile.add("WELD", 1, 1).id == "WELD-01"
    assert profile.add("WELD", 2, 2).id == "WELD-02"
    assert profile.add("RCS", 3, 3).id == "RCS-01"
    with pytest.raises(ProfileError):
        profile.add("WELD", 100, 1)


def test_remove_nearest():
    profile = Profile(100, 100)
    profile.add("RCS", 10, 10)
    profile.add("RCS", 20, 10)
    assert profile.remove_near(18, 10, 15).id == "RCS-02"
    assert profile.remove_near(90, 90, 15) is None


def test_save_and_load(tmp_path):
    image = tmp_path / "healthy.jpg"
    image.write_bytes(b"fake")
    profile = Profile(100, 100)
    profile.add("WELD", 5, 6, 12)
    save_profile(profile, profile_folder(tmp_path, "part"), image)
    loaded, reference = load_profile(tmp_path / "part")
    assert loaded == profile and reference.name == "reference.jpg"


def test_duplicate_ids_rejected(tmp_path):
    image = tmp_path / "a.png"
    image.write_bytes(b"x")
    point = Point("RCS-01", "RCS", 1, 1)
    save_profile(Profile(10, 10, [point, point]), tmp_path / "p", image)
    with pytest.raises(ProfileError):
        load_profile(tmp_path / "p")


@pytest.mark.parametrize("name", ["", "  ", "..", "a/b", "a:b"])
def test_bad_names_rejected(tmp_path, name):
    with pytest.raises(ProfileError):
        profile_folder(tmp_path, name)
