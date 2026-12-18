from pathlib import PurePosixPath

from django.http import FileResponse
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST

from .models import GalleryPost

IMAGE_CONTENT_TYPES = {
	".bmp": "image/bmp",
	".gif": "image/gif",
	".jpeg": "image/jpeg",
	".jpg": "image/jpeg",
	".png": "image/png",
	".webp": "image/webp",
}


@ensure_csrf_cookie
def gallery_page(request):
	return render(request, 'gallery/gallery.html')


@require_GET
def post_list_api(request):
	posts = GalleryPost.objects.all()

	data = [
		{
			'id': post.id,
			'imgUrl': reverse('gallery_post_image', args=[post.id]),
			'content': post.content,
			'tags': [tag for tag in post.tags.split() if tag],
		}
		for post in posts
	]

	return JsonResponse({'posts': data})


@require_GET
def post_image(request, post_id):
	post = get_object_or_404(GalleryPost, pk=post_id)
	content_type = IMAGE_CONTENT_TYPES.get(PurePosixPath(post.image.name).suffix.lower())
	if content_type is None:
		raise Http404("지원하지 않는 이미지 형식입니다.")

	try:
		image_file = post.image.open('rb')
	except FileNotFoundError as error:
		raise Http404("이미지 파일을 찾을 수 없습니다.") from error

	response = FileResponse(image_file, content_type=content_type)
	response['X-Content-Type-Options'] = 'nosniff'
	return response


@require_POST
def post_create_api(request):
	image = request.FILES.get('image')
	content = request.POST.get('content', '').strip()
	raw_tags = request.POST.get('tags', '').strip().split()

	if image is None:
		return JsonResponse({'error': '사진을 선택해주세요.'}, status=400)

	if PurePosixPath(image.name).suffix.lower() not in IMAGE_CONTENT_TYPES:
		return JsonResponse(
			{'error': 'JPG, PNG, GIF, BMP, WEBP 형식의 사진을 등록해주세요.'},
			status=400,
		)

	processed_tags = []
	for tag in raw_tags:
		if not tag:
			continue
		processed_tags.append(tag if tag.startswith('#') else f'#{tag}')

	post = GalleryPost.objects.create(
		image=image,
		content=content,
		tags=' '.join(processed_tags),
	)

	return JsonResponse(
		{
			'id': post.id,
			'imgUrl': reverse('gallery_post_image', args=[post.id]),
			'content': post.content,
			'tags': processed_tags,
		},
		status=201,
	)
