from django.contrib.auth.hashers import is_password_usable, make_password
from django.db import migrations
from django.db.models.deletion import ProtectedError
from django.utils import timezone


# Literal on purpose. Lookup code must keep this same reserved address.
SYSTEM_FORMATION_ACTOR_EMAIL = "system-formation@prolearn.invalid"


def create_system_formation_actor(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    UserProfile = apps.get_model("profiles", "UserProfile")
    existing = User.objects.filter(email__iexact=SYSTEM_FORMATION_ACTOR_EMAIL).first()
    if existing is None:
        user = User(
            email=SYSTEM_FORMATION_ACTOR_EMAIL,
            password=make_password(None),
            is_staff=True,
            is_active=True,
            is_superuser=False,
            date_joined=timezone.now(),
        )
        user.save()
    else:
        if is_password_usable(existing.password):
            raise RuntimeError(
                "Refusing to claim a login-capable user as the system formation actor."
            )
        update_fields = []
        if not existing.is_staff:
            existing.is_staff = True
            update_fields.append("is_staff")
        if not existing.is_active:
            existing.is_active = True
            update_fields.append("is_active")
        if update_fields:
            existing.save(update_fields=update_fields)
        user = existing

    if UserProfile.objects.filter(user_id=user.id).exists():
        return
    UserProfile.objects.create(
        user=user,
        display_name="",
        github_username=None,
        selected_role=None,
        timezone="",
        language="",
        interests=[],
    )


def remove_system_formation_actor(apps, schema_editor):
    User = apps.get_model("accounts", "User")
    TeamFormation = apps.get_model("formations", "TeamFormation")
    ReadyCheck = apps.get_model("formations", "ReadyCheck")
    user = User.objects.filter(email__iexact=SYSTEM_FORMATION_ACTOR_EMAIL).first()
    if user is None:
        return
    if TeamFormation.objects.filter(created_by_id=user.id).exists():
        return
    if ReadyCheck.objects.filter(proposed_by_id=user.id).exists():
        return
    try:
        user.delete()
    except ProtectedError:
        return


class Migration(migrations.Migration):
    dependencies = [
        ("formations", "0014_review_decision_history"),
        ("profiles", "0004_userprofile_github_username"),
    ]

    operations = [
        migrations.RunPython(
            create_system_formation_actor,
            remove_system_formation_actor,
        ),
    ]
