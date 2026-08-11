# Generated manually for Django 5.2 account management metadata.

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("trading", "0005_alter_tradingaccount_options_and_more"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="tradingaccount",
            options={
                "ordering": ["-is_active", "account_number"],
                "verbose_name": "Trading Account",
                "verbose_name_plural": "Trading Accounts",
            },
        ),
    ]
