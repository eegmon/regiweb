from django.contrib import admin

from .models import GalleryPost


@admin.register(GalleryPost)
class GalleryPostAdmin(admin.ModelAdmin):
	list_display = ('id', 'image', 'tags', 'created_at')
	search_fields = ('content', 'tags')
	readonly_fields = ('created_at',)
	ordering = ('-created_at',)
