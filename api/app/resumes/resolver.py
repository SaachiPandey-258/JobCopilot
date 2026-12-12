"""Role-to-resume resolver."""

from app.resumes.models import RoleResume


def resolve_resume_for_role(
    role: str,
    mappings: list[RoleResume],
) -> str | None:
    """Return the resume_id mapped to `role`, else the user's default resume_id."""
    normalized_role = role.strip().lower()
    default_resume_id: str | None = None
    for m in mappings:
        if m.is_default:
            default_resume_id = m.resume_id
        if m.role.strip().lower() == normalized_role:
            return m.resume_id
    return default_resume_id
