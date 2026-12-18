from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("webpage", "0004_reservation_phone_number"),
    ]

    operations = [
        migrations.AddField(
            model_name="popupnotice",
            name="image",
            field=models.ImageField(blank=True, upload_to="popup_notices/"),
        ),
    ]
