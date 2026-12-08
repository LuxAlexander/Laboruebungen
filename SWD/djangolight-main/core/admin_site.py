from django.contrib.admin import AdminSite
from django.contrib.admin.apps import AdminConfig
from django.urls import reverse

# start page groups: (key, title, what can be done there, models as "app_label.ModelName" in display order)
GROUPS = [
    ("matchday", "Matches", "Plan matches, open the gates, conduct or cancel them; maintain teams and competitions.",
     ["stadiums.Match", "stadiums.Team", "stadiums.Competition"]),
    ("stadium", "Stadium", "Address, sectors with capacity and price category, and the gates.",
     ["stadiums.Stadium"]),
    ("sales", "Tickets and prices", "Set ticket prices per sector category and competition; look up tickets.",
     ["tickets.PriceRule", "tickets.Ticket"]),
    ("access", "Gate and security", "Who is inside, every scan at the gates and double entry alerts.",
     ["access.SecurityAlert", "access.AccessLog", "access.TicketUsage"]),
    ("statistics", "Statistics counters", "Raw counters behind the statistics page; normally updated automatically.",
     ["stadiums.MatchStatistics", "stadiums.CompetitionStatistics"]),
    ("users", "Users and permissions", "Customer and staff accounts, passwords, permission groups.",
     ["customers.Customer", "auth.Group"]),
    ("log", "Event log", "Record history and detailed gate, match and authorization audits. Read only.",
     ["core.EventLog", "core.AuditEvent"]),
]


class TicketingAdminSite(AdminSite):
    """The Django admin with the start page and sidebar grouped by task instead of by app."""
    site_header = "FC ITS Ticketing administration"
    site_title = "FC ITS Ticketing"
    index_title = "What do you want to manage?"
    index_template = "core/admin/dashboard.html"

    def get_app_list(self, request, app_label=None):
        apps = super().get_app_list(request, app_label)
        if app_label:  # the page of a single app keeps Django's layout
            return apps

        # only what the user may see is in here
        models = {f"{app['app_label']}.{model['object_name']}": model for app in apps for model in app["models"]}
        groups = []
        for key, title, description, names in GROUPS:
            members = [models.pop(name) for name in names if name in models]
            if members:
                groups.append(self._group(key, title, description, members))
        if models:  # models added later without a group stay reachable
            groups.append(self._group("other", "Other", "", list(models.values())))
        return groups

    def _group(self, key, title, description, models):
        return {"app_label": key, "name": title, "description": description, "models": models,
                "app_url": f"{reverse(f'{self.name}:index')}#{key}-group", "has_module_perms": True}


class TicketingAdminConfig(AdminConfig):
    default_site = "core.admin_site.TicketingAdminSite"
