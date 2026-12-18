from django.contrib import admin
from .models import Event, Program, ProgramTimeSlot, Reservation

from .models import PopupNotice


class ProgramTimeSlotInline(admin.TabularInline):
	model = ProgramTimeSlot
	extra = 1


@admin.register(Program)
class ProgramAdmin(admin.ModelAdmin):
	list_display = ('title', 'max_reservations', 'reservation_open', 'reservation_deadline')
	list_filter = ('reservation_open',)
	search_fields = ('title', 'description')
	inlines = [ProgramTimeSlotInline]


@admin.register(ProgramTimeSlot)
class ProgramTimeSlotAdmin(admin.ModelAdmin):
	list_display = ('program', 'starts_at', 'ends_at', 'max_reservations', 'is_active')
	list_filter = ('is_active', 'program')
	search_fields = ('program__title',)


@admin.register(Event)
class EventAdmin(admin.ModelAdmin):
	list_display = ('title', 'start', 'end', 'color')
	list_filter = ('start',)
	search_fields = ('title', 'description')


@admin.register(Reservation)
class ReservationAdmin(admin.ModelAdmin):
	list_display = ('attendee_name', 'student_id', 'phone_number', 'program_title', 'time_slot', 'status', 'created_at')
	list_filter = ('status', 'time_slot__program', 'time_slot__starts_at')
	search_fields = ('attendee_name', 'student_id', 'phone_number', 'user__username', 'time_slot__program__title')
	readonly_fields = ('qr_token', 'created_at', 'updated_at')

	@admin.display(description='프로그램')
	def program_title(self, obj):
		return obj.time_slot.program.title


@admin.register(PopupNotice)
class PopupNoticeAdmin(admin.ModelAdmin):
	list_display = ('title', 'is_active', 'starts_at', 'ends_at', 'updated_at')
	list_filter = ('is_active',)
	search_fields = ('title', 'content', 'image_url')
	ordering = ('-updated_at',)
