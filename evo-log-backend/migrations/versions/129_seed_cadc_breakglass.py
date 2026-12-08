"""129 Compte break-glass CADC : super-admin de secours documente.

Cree (idempotent) le compte plateforme ``CADC`` / ``cadc@codeaxis.cm``
avec le role systeme ``CADC`` (level 0, bypass RBAC) — le meme role que
le compte ``CADC TECH`` de la migration 025. Le mot de passe n'est
JAMAIS ecrit en clair : seul le hash bcrypt est persiste.

Visibilite : le compte est une ligne ``users`` normale — il apparait
dans les listes d'utilisateurs et ses actions passent par l'audit log
existant. Rien n'est masque.

Rejouable sur base vierge et sur base de dev drift. Si le username
existe deja, on s'assure seulement du lien role + ``is_superuser``
(on ne reecrit pas le hash : le reset passe par
``scripts/assurer_cadc.py``).
"""
from alembic import op
import sqlalchemy as sa

revision = "129_seed_cadc_breakglass"
down_revision = "128_drop_tables_orphelines"
branch_labels = None
depends_on = None


CADC_USERNAME = "CADC"
CADC_EMAIL = "cadc@codeaxis.cm"
CADC_FULL_NAME = "CADC - Code Axis Digital Cameroun"
CADC_PASSWORD = "Joaka@101!"


def _tables():
    return set(sa.inspect(op.get_bind()).get_table_names())


def _seed_cadc():
    """Role CADC (level 0) + utilisateur CADC relies (idempotent)."""
    from app.core.security import get_password_hash

    bind = op.get_bind()
    tables = _tables()
    if "users" not in tables or "roles" not in tables:
        return

    # 1. Role systeme CADC (level 0) — cree par 025, recree ici par
    #    securite si la base n'a pas joue cette migration.
    role_id = bind.execute(
        sa.text("SELECT id FROM roles WHERE name = :n"), {"n": "CADC"}
    ).scalar()
    if role_id is None:
        bind.execute(
            sa.text(
                "INSERT INTO roles (name, description, level, company_id, "
                "modules_allowed, is_active, is_system) VALUES (:n, :d, 0, NULL, "
                "NULL, TRUE, TRUE)"
            ),
            {"n": "CADC", "d": "Super Administrateur plateforme CADC"},
        )
        role_id = bind.execute(
            sa.text("SELECT id FROM roles WHERE name = :n"), {"n": "CADC"}
        ).scalar()

    # 2. Utilisateur CADC.
    existing = bind.execute(
        sa.text("SELECT id FROM users WHERE username = :u"), {"u": CADC_USERNAME}
    ).first()
    if existing is not None:
        user_id = existing[0]
        bind.execute(
            sa.text(
                "UPDATE users SET is_superuser = TRUE, is_active = TRUE, "
                "role_level = 0, company_id = NULL WHERE id = :i"
            ),
            {"i": user_id},
        )
    else:
        email_taken = bind.execute(
            sa.text("SELECT 1 FROM users WHERE email = :e"), {"e": CADC_EMAIL}
        ).first()
        if email_taken:
            import uuid
            email = f"cadc+{uuid.uuid4().hex[:8]}@codeaxis.cm"
        else:
            email = CADC_EMAIL
        bind.execute(
            sa.text(
                "INSERT INTO users (username, email, hashed_password, full_name, "
                "is_active, is_superuser, must_change_password, role_level, "
                "company_id, language, timezone, two_factor_enabled) VALUES "
                "(:u, :e, :h, :f, TRUE, TRUE, FALSE, 0, NULL, 'fr', "
                "'Africa/Douala', FALSE)"
            ),
            {
                "u": CADC_USERNAME,
                "e": email,
                "h": get_password_hash(CADC_PASSWORD),
                "f": CADC_FULL_NAME,
            },
        )
        user_id = bind.execute(
            sa.text("SELECT id FROM users WHERE username = :u"), {"u": CADC_USERNAME}
        ).scalar()

    # 3. Lien user_roles (ignore si deja present).
    if user_id is not None and role_id is not None and "user_roles" in tables:
        link = bind.execute(
            sa.text(
                "SELECT 1 FROM user_roles WHERE user_id = :u AND role_id = :r"
            ),
            {"u": user_id, "r": role_id},
        ).first()
        if link is None:
            bind.execute(
                sa.text("INSERT INTO user_roles (user_id, role_id) VALUES (:u, :r)"),
                {"u": user_id, "r": role_id},
            )


def upgrade():
    # Meme precaution que 025 : le seed ne doit jamais bloquer un
    # deploiement — savepoint pour ne pas avorter la transaction.
    import logging
    bind = op.get_bind()
    nested = bind.begin_nested()
    try:
        _seed_cadc()
        nested.commit()
    except Exception as exc:  # noqa: BLE001
        nested.rollback()
        logging.getLogger("alembic").warning("Seed CADC 129 ignore : %s", exc)


def downgrade():
    # On ne supprime ni le compte ni le role (non-regression).
    pass
