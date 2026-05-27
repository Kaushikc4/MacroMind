from django.contrib import admin

from .models import Food, FoodAlias, Portion


class FoodAliasInline(admin.TabularInline):
    model = FoodAlias
    extra = 1


class PortionInline(admin.TabularInline):
    model = Portion
    extra = 1


@admin.register(Food)
class FoodAdmin(admin.ModelAdmin):
    list_display = ('name', 'brand', 'source', 'kcal_per_100g', 'reviewed_by_user', 'usage_count')
    list_filter = ('source', 'reviewed_by_user')
    search_fields = ('name', 'brand', 'aliases__alias')
    inlines = [FoodAliasInline, PortionInline]


@admin.register(FoodAlias)
class FoodAliasAdmin(admin.ModelAdmin):
    list_display = ('alias', 'food')
    search_fields = ('alias',)


@admin.register(Portion)
class PortionAdmin(admin.ModelAdmin):
    list_display = ('food', 'label', 'grams')
    search_fields = ('food__name', 'label')
