from django.db import transaction

from trading.models import TradingAccount


class TradingAccountService:
    @staticmethod
    def get_or_create_for_user(user, account_number, defaults=None):
        account_number = str(account_number or "").strip()
        if not account_number:
            return None, False

        defaults = dict(defaults or {})
        if not defaults.get("nickname"):
            defaults["nickname"] = f"Account {account_number}"

        account, created = TradingAccount.objects.get_or_create(
            user=user,
            account_number=account_number,
            defaults=defaults,
        )

        if not account.nickname:
            account.nickname = defaults.get("nickname") or f"Account {account_number}"
            account.save(update_fields=["nickname"])

        return account, created

    @staticmethod
    @transaction.atomic
    def sync_event_account(user, account_number, payload=None):
        return TradingAccountService.get_or_create_for_user(
            user=user,
            account_number=account_number,
            defaults={
                "broker": (payload or {}).get("broker") or "",
                "server": (payload or {}).get("server") or "",
                "nickname": (payload or {}).get("nickname") or f"Account {account_number}",
                "currency": (payload or {}).get("currency") or "",
                "leverage": (payload or {}).get("leverage") or 1,
                "initial_balance": (payload or {}).get("initial_balance") or 0,
            },
        )
