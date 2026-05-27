"""Multi-user migration.

Single-shot migration that:
  1. Creates TrackerUser.
  2. Adds nullable user FK to each ownable journal model.
  3. Creates the default user 'kaush' and backfills existing rows.
  4. Tightens user FK to NOT NULL.
  5. Swaps the global-uniqueness constraints (effective_from, date, name)
     for per-user uniqueness.
  6. Updates indexes on MealEntry to include user.

Reverse migration is a no-op for the data step (we don't try to restore
the prior single-user state — that's a one-way door).
"""

from django.core.validators import RegexValidator
from django.db import migrations, models


DEFAULT_USERNAME = 'kaush'


def create_default_user_and_backfill(apps, schema_editor):
    TrackerUser = apps.get_model('journal', 'TrackerUser')
    MealEntry = apps.get_model('journal', 'MealEntry')
    DailyTarget = apps.get_model('journal', 'DailyTarget')
    DailyRollup = apps.get_model('journal', 'DailyRollup')
    MealPlan = apps.get_model('journal', 'MealPlan')
    MealTemplate = apps.get_model('journal', 'MealTemplate')

    default_user, _ = TrackerUser.objects.get_or_create(
        username=DEFAULT_USERNAME,
        defaults={'display_name': 'Kaushik'},
    )

    MealEntry.objects.filter(user__isnull=True).update(user=default_user)
    DailyTarget.objects.filter(user__isnull=True).update(user=default_user)
    DailyRollup.objects.filter(user__isnull=True).update(user=default_user)
    MealPlan.objects.filter(user__isnull=True).update(user=default_user)
    MealTemplate.objects.filter(user__isnull=True).update(user=default_user)


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):

    dependencies = [
        ('journal', '0001_initial'),
    ]

    operations = [
        # --- 1. Create TrackerUser ----------------------------------------
        migrations.CreateModel(
            name='TrackerUser',
            fields=[
                ('id', models.BigAutoField(auto_created=True, primary_key=True, serialize=False)),
                ('username', models.CharField(
                    max_length=32, unique=True,
                    help_text='2-32 chars, lowercase letters, digits, underscores.',
                    validators=[RegexValidator(
                        regex=r'^[a-z0-9_]{2,32}$',
                        message='Username must be 2-32 chars, lowercase letters, digits, and underscores only.',
                    )],
                )),
                ('display_name', models.CharField(blank=True, default='', max_length=64)),
                ('created_at', models.DateTimeField(auto_now_add=True)),
            ],
            options={'ordering': ['username']},
        ),

        # --- 2. Add nullable user FK to each model ------------------------
        migrations.AddField(
            model_name='mealentry',
            name='user',
            field=models.ForeignKey(null=True, on_delete=models.deletion.PROTECT,
                                    related_name='entries', to='journal.trackeruser'),
        ),
        migrations.AddField(
            model_name='dailytarget',
            name='user',
            field=models.ForeignKey(null=True, on_delete=models.deletion.CASCADE,
                                    related_name='targets', to='journal.trackeruser'),
        ),
        migrations.AddField(
            model_name='dailyrollup',
            name='user',
            field=models.ForeignKey(null=True, on_delete=models.deletion.CASCADE,
                                    related_name='rollups', to='journal.trackeruser'),
        ),
        migrations.AddField(
            model_name='mealplan',
            name='user',
            field=models.ForeignKey(null=True, on_delete=models.deletion.CASCADE,
                                    related_name='plans', to='journal.trackeruser'),
        ),
        migrations.AddField(
            model_name='mealtemplate',
            name='user',
            field=models.ForeignKey(null=True, on_delete=models.deletion.CASCADE,
                                    related_name='templates', to='journal.trackeruser'),
        ),

        # --- 3. Backfill existing rows to default user --------------------
        migrations.RunPython(create_default_user_and_backfill, noop_reverse),

        # --- 4. Tighten user FK to NOT NULL -------------------------------
        migrations.AlterField(
            model_name='mealentry',
            name='user',
            field=models.ForeignKey(on_delete=models.deletion.PROTECT,
                                    related_name='entries', to='journal.trackeruser'),
        ),
        migrations.AlterField(
            model_name='dailytarget',
            name='user',
            field=models.ForeignKey(on_delete=models.deletion.CASCADE,
                                    related_name='targets', to='journal.trackeruser'),
        ),
        migrations.AlterField(
            model_name='dailyrollup',
            name='user',
            field=models.ForeignKey(on_delete=models.deletion.CASCADE,
                                    related_name='rollups', to='journal.trackeruser'),
        ),
        migrations.AlterField(
            model_name='mealplan',
            name='user',
            field=models.ForeignKey(on_delete=models.deletion.CASCADE,
                                    related_name='plans', to='journal.trackeruser'),
        ),
        migrations.AlterField(
            model_name='mealtemplate',
            name='user',
            field=models.ForeignKey(on_delete=models.deletion.CASCADE,
                                    related_name='templates', to='journal.trackeruser'),
        ),

        # --- 5. Swap global unique constraints for per-user ones ----------
        migrations.AlterField(
            model_name='dailytarget',
            name='effective_from',
            field=models.DateField(),
        ),
        migrations.AddConstraint(
            model_name='dailytarget',
            constraint=models.UniqueConstraint(
                fields=('user', 'effective_from'),
                name='uniq_target_user_effective_from',
            ),
        ),
        migrations.AlterField(
            model_name='dailyrollup',
            name='date',
            field=models.DateField(),
        ),
        migrations.AddConstraint(
            model_name='dailyrollup',
            constraint=models.UniqueConstraint(
                fields=('user', 'date'),
                name='uniq_rollup_user_date',
            ),
        ),
        migrations.AlterField(
            model_name='mealtemplate',
            name='name',
            field=models.CharField(max_length=100),
        ),
        migrations.AddConstraint(
            model_name='mealtemplate',
            constraint=models.UniqueConstraint(
                fields=('user', 'name'),
                name='uniq_template_user_name',
            ),
        ),

        # --- 6. Update MealEntry index to include user --------------------
        migrations.RemoveIndex(
            model_name='mealentry',
            name='journal_mea_date_e3898d_idx',
        ),
        migrations.AddIndex(
            model_name='mealentry',
            index=models.Index(fields=['user', 'date', 'meal_slot'],
                               name='journal_mea_user_id_date_idx'),
        ),
    ]
