"""Local operator commands. Verify the person's identity before granting access."""
import argparse

from sqlalchemy import delete, select

from .api.accounts import normalize_email
from .core.models import Account, LoginSession, SessionLocal, User


def reviewer(email: str, grant: bool):
    with SessionLocal.begin() as s:
        account = s.scalar(select(Account).filter_by(email=normalize_email(email), disabled=False))
        if not account:
            raise SystemExit("No active account with that email.")
        user = s.get(User, account.user_id)
        roles = [role for role in user.roles if role != "admin"]
        user.roles = roles + (["admin"] if grant else [])
        s.execute(delete(LoginSession).filter_by(user_id=user.id))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("grant-reviewer", "revoke-reviewer"))
    parser.add_argument("email")
    args = parser.parse_args()
    reviewer(args.email, args.action == "grant-reviewer")
    print("Reviewer permissions updated. Sign in again.")
