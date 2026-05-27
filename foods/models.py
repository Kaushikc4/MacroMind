"""Food database models.

Macros are stored per-100g as Decimal to avoid float drift. All inputs flow
through validators that enforce physical sanity bounds at the model layer
(defense-in-depth alongside form-level validation).
"""

from decimal import Decimal

from django.core.validators import MinValueValidator, MaxValueValidator
from django.db import models


KCAL_MAX_PER_100G = Decimal('900')   # pure fat ≈ 9 kcal/g
GRAMS_MAX_PER_100G = Decimal('100')  # macro grams cannot exceed mass


class FoodSource(models.TextChoices):
    USDA = 'usda', 'USDA FDC'
    IFCT = 'ifct', 'IFCT (India)'
    LLM_CLAUDE = 'llm_claude', 'LLM (Claude)'
    MANUAL = 'manual', 'Manual entry'


class Food(models.Model):
    name = models.CharField(max_length=200, db_index=True)
    brand = models.CharField(max_length=100, blank=True, default='')
    source = models.CharField(max_length=16, choices=FoodSource.choices)
    source_ref = models.CharField(max_length=64, blank=True, default='')

    kcal_per_100g = models.DecimalField(
        max_digits=6, decimal_places=2,
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(KCAL_MAX_PER_100G)],
    )
    protein_g_per_100g = models.DecimalField(
        max_digits=6, decimal_places=2,
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(GRAMS_MAX_PER_100G)],
    )
    carb_g_per_100g = models.DecimalField(
        max_digits=6, decimal_places=2,
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(GRAMS_MAX_PER_100G)],
    )
    fat_g_per_100g = models.DecimalField(
        max_digits=6, decimal_places=2,
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(GRAMS_MAX_PER_100G)],
    )
    fiber_g_per_100g = models.DecimalField(
        max_digits=6, decimal_places=2, default=Decimal('0'),
        validators=[MinValueValidator(Decimal('0')), MaxValueValidator(GRAMS_MAX_PER_100G)],
    )

    reviewed_by_user = models.BooleanField(default=False)
    usage_count = models.PositiveIntegerField(default=0)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['source', 'source_ref'],
                condition=~models.Q(source_ref=''),
                name='uniq_food_source_ref_when_present',
            ),
        ]
        indexes = [
            models.Index(fields=['name']),
            models.Index(fields=['source']),
        ]

    def __str__(self):
        if self.brand:
            return f'{self.name} ({self.brand})'
        return self.name


class FoodAlias(models.Model):
    """Alternate names that should match the same Food in search.

    Example: 'rajma' → 'Kidney beans, red, raw'.
    """
    food = models.ForeignKey(Food, on_delete=models.CASCADE, related_name='aliases')
    alias = models.CharField(max_length=200, db_index=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['food', 'alias'], name='uniq_food_alias'),
        ]

    def __str__(self):
        return self.alias


class Portion(models.Model):
    """Common serving size for a food, in grams.

    Example: Food='Roti, wheat' Portion(label='1 roti', grams=40).
    """
    food = models.ForeignKey(Food, on_delete=models.CASCADE, related_name='portions')
    label = models.CharField(max_length=64)
    grams = models.DecimalField(
        max_digits=7, decimal_places=2,
        validators=[MinValueValidator(Decimal('0.01'))],
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['food', 'label'], name='uniq_food_portion_label'),
        ]

    def __str__(self):
        return f'{self.label} ({self.grams}g)'
