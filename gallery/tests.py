from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse

from .models import GalleryPost


class GalleryUploadTests(TestCase):
    def setUp(self):
        self.client = Client(enforce_csrf_checks=True)

    def test_gallery_page_sets_csrf_cookie_for_upload(self):
        response = self.client.get(reverse("gallery_page"))

        self.assertEqual(response.status_code, 200)
        self.assertIn("csrftoken", self.client.cookies)

    def test_photo_upload_succeeds_with_csrf_cookie(self):
        self.client.get(reverse("gallery_page"))
        csrf_token = self.client.cookies["csrftoken"].value
        image = SimpleUploadedFile(
            "club-photo.jpg",
            b"test photo contents",
            content_type="image/jpeg",
        )

        with TemporaryDirectory() as media_root, override_settings(MEDIA_ROOT=media_root):
            response = self.client.post(
                reverse("gallery_post_create_api"),
                {
                    "image": image,
                    "content": "동아리 활동",
                    "tags": "활동 #레지스터",
                },
                HTTP_X_CSRFTOKEN=csrf_token,
            )

            self.assertEqual(response.status_code, 201)
            post = GalleryPost.objects.get(content="동아리 활동")
            self.assertTrue(post.image.storage.exists(post.image.name))
            self.assertEqual(response.json()["tags"], ["#활동", "#레지스터"])
            self.assertEqual(
                response.json()["imgUrl"],
                reverse("gallery_post_image", args=[post.pk]),
            )
            listed_post = self.client.get(reverse("gallery_post_list_api")).json()["posts"][0]
            self.assertEqual(listed_post["imgUrl"], response.json()["imgUrl"])

            with override_settings(DEBUG=False):
                image_response = self.client.get(response.json()["imgUrl"])

            self.assertEqual(image_response.status_code, 200)
            self.assertEqual(image_response["Content-Type"], "image/jpeg")
            self.assertEqual(image_response["X-Content-Type-Options"], "nosniff")
            self.assertEqual(b"".join(image_response.streaming_content), b"test photo contents")

    def test_gallery_photo_returns_not_found_when_file_is_missing(self):
        post = GalleryPost.objects.create(
            image="gallery_posts/missing.jpg",
            content="missing",
        )

        with TemporaryDirectory() as media_root, override_settings(
            DEBUG=False,
            MEDIA_ROOT=media_root,
        ):
            response = self.client.get(reverse("gallery_post_image", args=[post.pk]))

        self.assertEqual(response.status_code, 404)
