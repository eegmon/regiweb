from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("webpage", "0003_program_programtimeslot_reservation_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="reservation",
            name="phone_number",
            field=models.CharField(
                blank=True,
                default="",
                max_length=20,
                verbose_name="전화번호",
            ),
        ),
    ]
