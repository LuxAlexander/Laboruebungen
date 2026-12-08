from django import template
from django.utils import timezone

from access.models import SecurityAlert
from core.enums import MatchStatus
from stadiums.models import Match

register = template.Library()


@register.simple_tag(takes_context=True)
def matchday_dashboard(context):
    user = context['user']
    if not user.is_active or not user.is_staff:
        return {}
    result = {'unacknowledged': SecurityAlert.objects.filter(acknowledged=False).count()}
    if user.has_perm('stadiums.view_match') or user.has_perm('stadiums.change_match'):
        matches = Match.objects.with_details().order_by('kickoff', 'pk')
        result['active'] = list(matches.filter(status=MatchStatus.ACTIVE))
        result['upcoming'] = list(matches.filter(status=MatchStatus.PLANNED, kickoff__gte=timezone.now())[:5])
    return result
