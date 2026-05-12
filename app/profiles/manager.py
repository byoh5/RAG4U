from __future__ import annotations

from app.core.database import Database
from app.core.models import DomainProfile

DEFAULT_PROFILES = [
    DomainProfile(
        name="general",
        description="General document question answering",
        metadata={
            "answer_style": {"format": "concise"},
            "safety_policy": {"require_citation": True, "no_unsupported_advice": True},
        },
    ),
    DomainProfile(
        name="manual",
        description="Equipment and product manual search",
        metadata={
            "metadata_priority": ["product_name", "model_name", "error_code", "page"],
            "answer_style": {"format": "troubleshooting", "include_steps": True},
            "safety_policy": {"require_citation": True, "no_unsupported_advice": True},
            "synonyms": {"error": ["fault", "alarm", "code"]},
        },
    ),
    DomainProfile(
        name="internal-policy",
        description="Internal company policy search",
        metadata={
            "metadata_priority": ["policy_name", "department", "effective_date", "section"],
            "answer_style": {"format": "policy_summary", "include_exceptions": True},
            "safety_policy": {"require_citation": True, "no_unsupported_advice": True},
        },
    ),
]


class ProfileManager:
    def __init__(self, db: Database):
        self.db = db
        self.ensure_defaults()

    def ensure_defaults(self) -> None:
        existing = {profile.name for profile in self.db.list_profiles()}
        for profile in DEFAULT_PROFILES:
            if profile.name not in existing:
                self.db.upsert_profile(profile)

    def list_profiles(self) -> list[DomainProfile]:
        return self.db.list_profiles()

    def get_profile(self, name: str) -> DomainProfile:
        profile = self.db.get_profile(name)
        if profile:
            return profile
        fallback = self.db.get_profile("general")
        if fallback:
            return fallback
        return DEFAULT_PROFILES[0]

    def upsert_profile(self, profile: DomainProfile) -> None:
        self.db.upsert_profile(profile)
