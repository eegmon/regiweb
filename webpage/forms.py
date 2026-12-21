from django import forms

from gallery.models import GalleryPost
from guestbook.models import GuestbookEntry
from .models import Event, PopupNotice, Program, ProgramTimeSlot


class ReservationForm(forms.Form):
    attendee_name = forms.CharField(label="이름", max_length=100)
    student_id = forms.CharField(label="학번", max_length=30)
    phone_number = forms.CharField(
        label="전화번호",
        max_length=20,
        widget=forms.TelInput(attrs={"autocomplete": "tel", "placeholder": "010-1234-5678"}),
    )


class ProgramManagementForm(forms.ModelForm):
    class Meta:
        model = Program
        fields = (
            "title",
            "description",
            "display_order",
            "max_reservations",
            "reservation_open",
            "reservation_deadline",
        )
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "reservation_deadline": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
            ),
        }


class ProgramTimeSlotForm(forms.ModelForm):
    class Meta:
        model = ProgramTimeSlot
        fields = ("starts_at", "ends_at", "max_reservations", "is_active")
        widgets = {
            "starts_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
            ),
            "ends_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
            ),
        }

    def clean(self):
        cleaned_data = super().clean()
        starts_at = cleaned_data.get("starts_at")
        ends_at = cleaned_data.get("ends_at")
        if starts_at and ends_at and ends_at <= starts_at:
            self.add_error("ends_at", "종료 시각은 시작 시각 이후여야 합니다.")
        return cleaned_data


class PopupNoticeManagementForm(forms.ModelForm):
    class Meta:
        model = PopupNotice
        fields = ("title", "image_url", "image", "content", "is_active", "starts_at", "ends_at")
        widgets = {
            "content": forms.Textarea(attrs={"rows": 5}),
            "starts_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
            ),
            "ends_at": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
            ),
        }
        help_texts = {
            "image_url": "파일을 업로드하지 않을 때 사용할 외부 이미지 주소입니다.",
            "image": "팝업에 표시할 이미지 파일을 업로드합니다. 업로드 이미지가 외부 주소보다 우선합니다.",
        }

    def clean(self):
        cleaned_data = super().clean()
        starts_at = cleaned_data.get("starts_at")
        ends_at = cleaned_data.get("ends_at")
        if starts_at and ends_at and ends_at < starts_at:
            self.add_error("ends_at", "종료 시각은 시작 시각 이후여야 합니다.")
        return cleaned_data


class EventManagementForm(forms.ModelForm):
    class Meta:
        model = Event
        fields = ("title", "description", "start", "end", "color")
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "start": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
            ),
            "end": forms.DateTimeInput(
                format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"}
            ),
        }

    def clean(self):
        cleaned_data = super().clean()
        starts_at = cleaned_data.get("start")
        ends_at = cleaned_data.get("end")
        if starts_at and ends_at and ends_at < starts_at:
            self.add_error("end", "종료 시각은 시작 시각 이후여야 합니다.")
        return cleaned_data


class GalleryPostManagementForm(forms.ModelForm):
    class Meta:
        model = GalleryPost
        fields = ("image", "content", "tags")
        widgets = {
            "content": forms.Textarea(attrs={"rows": 4}),
        }


class GuestbookEntryManagementForm(forms.ModelForm):
    class Meta:
        model = GuestbookEntry
        fields = ("nickname", "title", "content")
        widgets = {
            "content": forms.Textarea(attrs={"rows": 5}),
        }
