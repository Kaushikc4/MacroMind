from django.contrib import admin

from .models import (
    DailyRollup,
    DailyTarget,
    MealEntry,
    MealPlan,
    MealPlanEntry,
    MealTemplate,
    MealTemplateItem,
    TrackerUser,
)


@admin.register(TrackerUser)
class TrackerUserAdmin(admin.ModelAdmin):
    list_display = ('username', 'display_name', 'created_at')
    search_fields = ('username', 'display_name')


@admin.register(MealEntry)
class MealEntryAdmin(admin.ModelAdmin):
    list_display = ('user', 'date', 'meal_slot', 'food', 'quantity_g', 'kcal', 'protein_g')
    list_filter = ('user', 'date', 'meal_slot')
    search_fields = ('food__name', 'notes')
    readonly_fields = ('kcal', 'protein_g', 'carb_g', 'fat_g', 'fiber_g', 'created_at')


@admin.register(DailyTarget)
class DailyTargetAdmin(admin.ModelAdmin):
    list_display = ('user', 'effective_from', 'kcal_target', 'protein_g_target', 'carb_g_target', 'fat_g_target')
    list_filter = ('user',)


@admin.register(DailyRollup)
class DailyRollupAdmin(admin.ModelAdmin):
    list_display = ('user', 'date', 'kcal_total', 'protein_total', 'carb_total', 'fat_total')
    list_filter = ('user',)
    readonly_fields = [f.name for f in DailyRollup._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class MealPlanEntryInline(admin.TabularInline):
    model = MealPlanEntry
    extra = 1


@admin.register(MealPlan)
class MealPlanAdmin(admin.ModelAdmin):
    list_display = ('user', 'name', 'week_start_date')
    list_filter = ('user',)
    inlines = [MealPlanEntryInline]


class MealTemplateItemInline(admin.TabularInline):
    model = MealTemplateItem
    extra = 1


@admin.register(MealTemplate)
class MealTemplateAdmin(admin.ModelAdmin):
    list_display = ('user', 'name', 'created_at')
    list_filter = ('user',)
    inlines = [MealTemplateItemInline]
