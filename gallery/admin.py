from django.contrib import admin
from django.urls import reverse
from django.utils.html import format_html

from .models import GalleryPost


@admin.register(GalleryPost)
class GalleryPostAdmin(admin.ModelAdmin):
	list_display = ('id', 'image_preview', 'tags', 'created_at')
	search_fields = ('content', 'tags')
	readonly_fields = ('image_preview', 'created_at')
	ordering = ('-created_at',)

	@admin.display(description='사진')
	def image_preview(self, obj):
		if not obj.image:
			return "사진 없음"
		image_url = reverse('gallery_post_image', args=[obj.pk])
		return format_html(
			'<a href="{}"><img src="{}" alt="갤러리 사진" style="max-width:100px;max-height:70px;object-fit:cover"></a>',
			image_url,
			image_url,
		)
