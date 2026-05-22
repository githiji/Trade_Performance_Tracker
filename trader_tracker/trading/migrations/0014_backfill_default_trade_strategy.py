# Generated manually on 2026-05-03

from django.db import migrations


def backfill_default_trade_strategy(apps, schema_editor):
    Trade = apps.get_model('trading', 'Trade')
    Strategy = apps.get_model('trading', 'Strategy')

    user_ids = Trade.objects.filter(
        strategy__isnull=True
    ).values_list('user_id', flat=True).distinct()

    for user_id in user_ids:
        default_strategy = Strategy.objects.filter(
            user_id=user_id
        ).order_by('created_at', 'id').first()

        if default_strategy:
            Trade.objects.filter(
                user_id=user_id,
                strategy__isnull=True,
            ).update(strategy_id=default_strategy.id)


class Migration(migrations.Migration):

    dependencies = [
        ('trading', '0013_journalentry_counted'),
    ]

    operations = [
        migrations.RunPython(
            backfill_default_trade_strategy,
            migrations.RunPython.noop,
        ),
    ]
