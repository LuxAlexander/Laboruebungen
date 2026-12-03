from django.test import SimpleTestCase

import swd_django_demo
from access.services import AccessService, SecurityAlertService
from customers.services import CustomerService
from orders.payments import SimulatedPaymentService
from orders.services import OrderService
from stadiums.services import MatchCatalogService
from stadiums.statistics import StatisticsService
from tickets.services import TicketService


class TestDependencyContainer(SimpleTestCase):
    """The container builds every service and wires it with the shared adapters. No database needed."""

    def setUp(self):
        self.container = swd_django_demo.get_container()

    def test_adapters(self):
        expected = {
            "match_catalog": MatchCatalogService,
            "statistics_service": StatisticsService,
            "customer_service": CustomerService,
            "payment_service": SimulatedPaymentService,
            "alert_service": SecurityAlertService,
            "ticket_service": TicketService,
        }
        for name, service_class in expected.items():
            with self.subTest(name):
                self.assertIsInstance(getattr(self.container, name)(), service_class)

    def test_ticket_service(self):
        self.assertIs(self.container.ticket_service().catalog, self.container.match_catalog())

    def test_order_service(self):
        order_service = self.container.order_service()

        self.assertIsInstance(order_service, OrderService)
        self.assertIs(order_service.catalog, self.container.match_catalog())
        self.assertIs(order_service.tickets, self.container.ticket_service())
        self.assertIs(order_service.customers, self.container.customer_service())
        self.assertIs(order_service.payments, self.container.payment_service())
        self.assertIs(order_service.statistics, self.container.statistics_service())

    def test_access_service(self):
        access_service = self.container.access_service()

        self.assertIsInstance(access_service, AccessService)
        self.assertIs(access_service.catalog, self.container.match_catalog())
        self.assertIs(access_service.tickets, self.container.ticket_service())
        self.assertIs(access_service.statistics, self.container.statistics_service())
        self.assertIs(access_service.alerts, self.container.alert_service())
