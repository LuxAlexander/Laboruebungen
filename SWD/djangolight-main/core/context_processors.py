from django.utils import timezone


def christmas_season(request):
    """The Christmas theme can only be chosen in December."""
    return {"christmas_season": timezone.localdate().month == 12}
