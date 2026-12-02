from django import template
from django.templatetags.static import static

register = template.Library()

_CRESTS = {
    "FC Red Bull Salzburg": "salzburg", "SK Rapid Wien": "rapid", "SK Sturm Graz": "sturm",
    "FK Austria Wien": "austria", "LASK": "lask", "Wolfsberger AC": "wolfsberger",
    "Real Madrid": "madrid", "FC Bayern München": "bayern", "Paris Saint-Germain": "psg",
}


@register.filter
def club_crest(name: str) -> str:
    slug = _CRESTS.get(name)
    return static(f"img/clubs/{slug}.png") if slug else ""


@register.filter
def club_initials(name: str) -> str:
    return "".join(word[0] for word in name.split()[:3]).upper()
