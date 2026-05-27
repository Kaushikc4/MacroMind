"""Journal models — meal entries, targets, daily rollups, plans, templates.

Multi-user note (added v2): all journal data is owned by a TrackerUser.
Foods stay global (reference data). The user FK is NOT NULL and on PROTECT
for MealEntry (so deleting a user requires explicit cleanup of history).

Key invariant (banking-grade): MealEntry stores a *snapshot* of macros at
save time. Editing the parent Food's macros later does NOT mutate history.
DailyRollup is maintained by signals — always equals the sum of entries
for (user, date).
"""

import re
from decimal import Decimal, ROUND_HALF_UP

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, MaxValueValidator, RegexValidator
from django.db import models

from foods.models import Food


QUANTITY_MAX_G = Decimal('5000')

USERNAME_RE = re.compile(r'^[a-z0-9_]{2,32}$')
USERNAME_VALIDATOR = RegexValidator(
    regex=r'^[a-z0-9_]{2,32}$',
    message='Username must be 2-32 chars, lowercase letters, digits, and underscores only.',
)


def _two_dp(value):
    if value is None:
        return Decimal('0.00')
    return Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP)


class TrackerUser(models.Model):
    """Soft-auth user — identified by username, no password.

    Anyone who knows a username can claim it from any browser. This is
    *identification*, not authentication. Acceptable for personal/family
    use; do NOT promote this to production access control.
    """
    username = models.CharField(
        max_length=32, unique=True,
        validators=[USERNAME_VALIDATOR],
        help_text='2-32 chars, lowercase letters, digits, underscores.',
    )
    display_name = models.CharField(max_length=64, blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['username']

    def clean(self):
        super().clean()
        if self.username:
            # Normalize to lowercase before save so case-insensitive uniqueness
            # is enforced by the simple unique=True constraint.
            self.username = self.username.lower().strip()
            if not USERNAME_RE.match(self.username):
                raise ValidationError({'username': USERNAME_VALIDATOR.message})

    def save(self, *args, **kwargs):
        # Defense-in-depth: also normalize on save, in case caller skipped clean().
        if self.username:
            self.username = self.username.lower().strip()
        super().save(*args, **kwargs)

    def __str__(self):
        return self.username


class MealSlot(models.TextChoices):
    BREAKFAST = 'breakfast', 'Breakfast'
    LUNCH = 'lunch', 'Lunch'
    DINNER = 'dinner', 'Dinner'
    SNACK_1 = 'snack_1', 'Snack 1'
    SNACK_2 = 'snack_2', 'Snack 2'
    SNACK_3 = 'snack_3', 'Snack 3'
    SNACK_4 = 'snack_4', 'Snack 4'


class MealEntry(models.Model):
    """A logged food item, scoped to a user."""
    user = models.ForeignKey(TrackerUser, on_delete=models.PROTECT, related_name='entries')
    date = models.DateField(db_index=True)
    meal_slot = models.CharField(max_length=16, choices=MealSlot.choices)
    food = models.ForeignKey(Food, on_delete=models.PROTECT, related_name='entries')
    quantity_g = models.DecimalField(
        max_digits=8, decimal_places=2,
        validators=[
            MinValueValidator(Decimal('0.01')),
            MaxValueValidator(QUANTITY_MAX_G),
        ],
    )

    kcal = models.DecimalField(max_digits=8, decimal_places=2)
    protein_g = models.DecimalField(max_digits=8, decimal_places=2)
    carb_g = models.DecimalField(max_digits=8, decimal_places=2)
    fat_g = models.DecimalField(max_digits=8, decimal_places=2)
    fiber_g = models.DecimalField(max_digits=8, decimal_places=2)

    notes = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        indexes = [
            models.Index(fields=['user', 'date', 'meal_slot']),
        ]
        ordering = ['date', 'meal_slot', 'created_at']

    def full_clean(self, *args, **kwargs):
        if self._state.adding and self.kcal is None:
            self._compute_snapshot()
        super().full_clean(*args, **kwargs)

    def clean(self):
        super().clean()
        if self.quantity_g is not None and self.quantity_g <= 0:
            raise ValidationError({'quantity_g': 'Quantity must be greater than zero.'})

    def _compute_snapshot(self):
        if self.food_id is None or self.quantity_g is None:
            return
        ratio = Decimal(self.quantity_g) / Decimal('100')
        self.kcal = _two_dp(self.food.kcal_per_100g * ratio)
        self.protein_g = _two_dp(self.food.protein_g_per_100g * ratio)
        self.carb_g = _two_dp(self.food.carb_g_per_100g * ratio)
        self.fat_g = _two_dp(self.food.fat_g_per_100g * ratio)
        self.fiber_g = _two_dp(self.food.fiber_g_per_100g * ratio)

    def save(self, *args, **kwargs):
        if self._state.adding and self.kcal is None:
            self._compute_snapshot()
        super().save(*args, **kwargs)

    def __str__(self):
        return f'{self.user} {self.date} {self.meal_slot}: {self.food} ({self.quantity_g}g)'


class DailyTarget(models.Model):
    """Per-user macro target with effective-from for history correctness."""
    user = models.ForeignKey(TrackerUser, on_delete=models.CASCADE, related_name='targets')
    effective_from = models.DateField()
    kcal_target = models.DecimalField(
        max_digits=7, decimal_places=2,
        validators=[MinValueValidator(Decimal('0'))],
    )
    protein_g_target = models.DecimalField(
        max_digits=6, decimal_places=2,
        validators=[MinValueValidator(Decimal('0'))],
    )
    carb_g_target = models.DecimalField(
        max_digits=6, decimal_places=2,
        validators=[MinValueValidator(Decimal('0'))],
    )
    fat_g_target = models.DecimalField(
        max_digits=6, decimal_places=2,
        validators=[MinValueValidator(Decimal('0'))],
    )

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-effective_from']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'effective_from'],
                name='uniq_target_user_effective_from',
            ),
        ]

    @classmethod
    def effective_on(cls, user, date):
        """Return the target effective on `date` for `user`, or None."""
        if user is None:
            return None
        return (cls.objects
                .filter(user=user, effective_from__lte=date)
                .order_by('-effective_from')
                .first())

    def __str__(self):
        return f'{self.user} target from {self.effective_from}: {self.kcal_target} kcal'


class DailyRollup(models.Model):
    """Per-user denormalized daily totals."""
    user = models.ForeignKey(TrackerUser, on_delete=models.CASCADE, related_name='rollups')
    date = models.DateField()
    kcal_total = models.DecimalField(max_digits=9, decimal_places=2, default=Decimal('0'))
    protein_total = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0'))
    carb_total = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0'))
    fat_total = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0'))
    fiber_total = models.DecimalField(max_digits=8, decimal_places=2, default=Decimal('0'))
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'date'], name='uniq_rollup_user_date'),
        ]

    def __str__(self):
        return f'{self.user} {self.date}: {self.kcal_total} kcal'


class MealPlan(models.Model):
    user = models.ForeignKey(TrackerUser, on_delete=models.CASCADE, related_name='plans')
    name = models.CharField(max_length=100)
    week_start_date = models.DateField(help_text='Monday of the week this plan targets.')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-week_start_date']

    def __str__(self):
        return f'{self.user} {self.name} (week of {self.week_start_date})'


class MealPlanEntry(models.Model):
    plan = models.ForeignKey(MealPlan, on_delete=models.CASCADE, related_name='entries')
    day_of_week = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(0), MaxValueValidator(6)],
        help_text='0=Monday, 6=Sunday',
    )
    meal_slot = models.CharField(max_length=16, choices=MealSlot.choices)
    food = models.ForeignKey(Food, on_delete=models.PROTECT)
    quantity_g = models.DecimalField(
        max_digits=8, decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01')), MaxValueValidator(QUANTITY_MAX_G)],
    )

    class Meta:
        ordering = ['day_of_week', 'meal_slot']

    def __str__(self):
        return f'{self.plan.name} D{self.day_of_week} {self.meal_slot}'


class MealTemplate(models.Model):
    """A reusable group of foods, scoped to a user."""
    user = models.ForeignKey(TrackerUser, on_delete=models.CASCADE, related_name='templates')
    name = models.CharField(max_length=100)
    items = models.ManyToManyField(Food, through='MealTemplateItem', related_name='templates')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['user', 'name'], name='uniq_template_user_name'),
        ]

    def __str__(self):
        return f'{self.user}: {self.name}'


class MealTemplateItem(models.Model):
    template = models.ForeignKey(MealTemplate, on_delete=models.CASCADE, related_name='item_set')
    food = models.ForeignKey(Food, on_delete=models.PROTECT)
    quantity_g = models.DecimalField(
        max_digits=8, decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01')), MaxValueValidator(QUANTITY_MAX_G)],
    )
