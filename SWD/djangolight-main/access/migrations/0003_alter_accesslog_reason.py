from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('access', '0002_initial')]

    operations = [
        migrations.AlterField(
            model_name='accesslog',
            name='reason',
            field=models.CharField(blank=True, max_length=30, choices=[
                ('unknown_ticket', 'Unknown ticket number'),
                ('no_active_match', 'No active match'),
                ('not_valid_for_match', 'Ticket not valid for this match'),
                ('already_inside', 'Ticket already used for entry'),
                ('not_inside', 'Leave without entry'),
                ('ticket_cancelled', 'Ticket cancelled'),
                ('reservation_unpaid', 'Reservation not paid'),
            ]),
        ),
    ]
