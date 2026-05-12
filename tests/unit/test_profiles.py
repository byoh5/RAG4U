from __future__ import annotations

from app.core.database import Database
from app.profiles.manager import ProfileManager


def test_profile_manager_loads_defaults(tmp_path):
    db = Database(str(tmp_path / "app.sqlite"))
    manager = ProfileManager(db)

    names = {profile.name for profile in manager.list_profiles()}

    assert {"general", "manual", "internal-policy"}.issubset(names)
    assert manager.get_profile("missing").name == "general"
